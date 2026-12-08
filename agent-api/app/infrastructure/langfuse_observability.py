"""Adaptador de observabilidade com Langfuse v2 (`langfuse<3`, opcional por config, #31).

Decisões:
- Um só cliente, criado no `__init__`: cada `Langfuse()` abre threads e fila próprias, e a
  criação sob demanda perdia eventos concorrentes. Por turno só há um `trace` e seu handler.
- Os eventos de guarda vão também para o log, que existe sem chaves e com o servidor fora
  (system design, 10).
- `flush`/`shutdown` rodam em thread daemon com prazo: os do SDK esperam a fila sem limite.
"""

from __future__ import annotations

import atexit
import logging
import threading
from collections.abc import Callable
from typing import Any

from app.application.ports import Observability
from app.config import Settings
from app.domain.observability import (
    EVENT_GUARD_BLOCKED,
    EVENT_S2_LEAK_SUSPECTED,
    GuardReason,
    S2Reason,
    TraceContext,
    build_trace_tags,
    guard_blocked_fields,
    s2_fields,
    safe_identifier,
)

logger = logging.getLogger("agent_api.observability")

_TURN_TRACE_NAME = "chat-turn"


class _SdkLogHandler(logging.Handler):
    """Troca os logs do SDK por uma linha sem mensagem: eles citam payload e resposta."""

    def emit(self, record: logging.LogRecord) -> None:
        error = record.exc_info[1] if record.exc_info else None
        logger.warning(
            "langfuse sdk warning",
            extra={
                "sdk_logger": record.name,
                "sdk_level": record.levelname,
                "error_type": type(error).__name__ if error else None,
            },
        )


def _contain_sdk_logs() -> None:
    sdk_logger = logging.getLogger("langfuse")
    if not any(isinstance(h, _SdkLogHandler) for h in sdk_logger.handlers):
        sdk_logger.addHandler(_SdkLogHandler(level=logging.WARNING))
    # com LANGFUSE_DEBUG o SDK registra o payload; sem propagar, não chega ao log da aplicação
    sdk_logger.propagate = False


def _log_event(name: str, context: TraceContext, fields: dict[str, str]) -> None:
    logger.warning(
        name,
        extra={
            **fields,
            "thread_id": safe_identifier(context.thread_id),
            "trace_id": safe_identifier(context.trace_id),
        },
    )


def _log_failure(operation: str, error_type: str) -> None:
    # só o tipo: a mensagem da exceção pode trazer chave ou URL com senha (RNF-03)
    logger.warning(
        "langfuse observability degraded",
        extra={"operation": operation, "error_type": error_type},
    )


class NoOpObservability:
    """Sem chaves do Langfuse (RNF-08): nada sai pela rede; os eventos ficam no log."""

    @property
    def enabled(self) -> bool:
        return False

    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]:
        return []

    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: GuardReason,
        question_id: str | None = None,
    ) -> bool:
        try:
            fields = guard_blocked_fields(
                tool_name=tool_name, reason=reason, question_id=question_id
            )
            _log_event(EVENT_GUARD_BLOCKED, context, fields)
        except Exception as exc:  # noqa: BLE001 - registro nunca derruba o chat (RNF-11)
            _log_failure(EVENT_GUARD_BLOCKED, type(exc).__name__)
        return False

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: S2Reason,
        question_id: str | None = None,
    ) -> bool:
        try:
            fields = s2_fields(reason=reason, question_id=question_id)
            _log_event(EVENT_S2_LEAK_SUSPECTED, context, fields)
        except Exception as exc:  # noqa: BLE001 - registro nunca derruba o chat (RNF-11)
            _log_failure(EVENT_S2_LEAK_SUSPECTED, type(exc).__name__)
        return False

    def flush(self) -> bool:
        return True

    def shutdown(self) -> bool:
        return True


def _default_client_factory(settings: Settings) -> Any:
    import httpx
    from langfuse import Langfuse

    from app.infrastructure.langfuse_transport import RedactingTransport, mask_payload

    timeout = settings.langfuse_timeout_seconds
    client = Langfuse(
        public_key=str(settings.langfuse_public_key).strip(),
        secret_key=settings.langfuse_secret_key.get_secret_value().strip(),
        host=str(settings.langfuse_host).strip(),
        timeout=timeout,
        max_retries=1,
        mask=mask_payload,
        httpx_client=httpx.Client(transport=RedactingTransport(), timeout=timeout),
    )
    _contain_sdk_logs()
    # O SDK não expõe o tamanho da fila e registra no atexit um flush sem prazo. Os dois ajustes
    # usam internos da 2.60.10 (versão fixada) e são cobertos por testes com o SDK real.
    client.task_manager._ingestion_queue.maxsize = settings.langfuse_max_queue_size
    atexit.unregister(client.task_manager.shutdown)
    return client


class LangfuseObservability(NoOpObservability):
    """Adaptador Langfuse v2; herda o registro em log e acrescenta o envio ao trace do turno."""

    def __init__(
        self,
        settings: Settings,
        *,
        client_factory: Callable[[Settings], Any] | None = None,
    ) -> None:
        if not settings.langfuse_configured:
            raise ValueError("LangfuseObservability exige public_key, secret_key e host.")
        self._settings = settings
        self._client: Any | None = None
        try:
            self._client = (client_factory or _default_client_factory)(settings)
        except Exception as exc:  # noqa: BLE001 - sem Langfuse o chat segue (RNF-11)
            _log_failure("init", type(exc).__name__)
        else:
            atexit.register(self.shutdown)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _turn_trace(self, client: Any, context: TraceContext, **extra: Any) -> Any:
        """Upsert do trace do turno: quem chegar primeiro cria, com sessão, usuário e tags."""
        tags = build_trace_tags(
            context,
            default_model=self._settings.llm_model,
            default_environment=self._settings.app_environment,
        )
        return client.trace(
            id=context.trace_id,
            session_id=context.thread_id,
            user_id=context.user_id,
            tags=list(tags),
            **extra,
        )

    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]:
        client = self._client
        if client is None:
            return []
        try:
            trace = self._turn_trace(client, context, name=_TURN_TRACE_NAME)
            # update_parent: a entrada e a saída do turno aparecem no próprio trace
            return [trace.get_langchain_handler(update_parent=True)]
        except Exception as exc:  # noqa: BLE001 - nunca derrubar o chat (RNF-11)
            _log_failure("build_langchain_callbacks", type(exc).__name__)
            return []

    def _send_event(self, name: str, context: TraceContext, fields: dict[str, str]) -> bool:
        _log_event(name, context, fields)
        client = self._client
        if client is None:
            return False
        self._turn_trace(client, context).event(name=name, metadata=fields, level="WARNING")
        return True

    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: GuardReason,
        question_id: str | None = None,
    ) -> bool:
        try:
            fields = guard_blocked_fields(
                tool_name=tool_name, reason=reason, question_id=question_id
            )
            return self._send_event(EVENT_GUARD_BLOCKED, context, fields)
        except Exception as exc:  # noqa: BLE001 - nunca derrubar o chat (RNF-11)
            _log_failure(EVENT_GUARD_BLOCKED, type(exc).__name__)
            return False

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: S2Reason,
        question_id: str | None = None,
    ) -> bool:
        try:
            fields = s2_fields(reason=reason, question_id=question_id)
            return self._send_event(EVENT_S2_LEAK_SUSPECTED, context, fields)
        except Exception as exc:  # noqa: BLE001 - nunca derrubar o chat (RNF-11)
            _log_failure(EVENT_S2_LEAK_SUSPECTED, type(exc).__name__)
            return False

    def _run_with_deadline(self, operation: str, action: Callable[[], Any]) -> bool:
        succeeded = threading.Event()
        finished = threading.Event()

        def run() -> None:
            try:
                action()
                succeeded.set()
            except Exception as exc:  # noqa: BLE001 - shutdown nunca quebra pelo Langfuse
                _log_failure(operation, type(exc).__name__)
            finally:
                finished.set()

        try:
            threading.Thread(target=run, name=f"langfuse-{operation}", daemon=True).start()
        except RuntimeError as exc:  # interpretador encerrando não cria thread
            _log_failure(operation, type(exc).__name__)
            return False
        if not finished.wait(self._settings.langfuse_shutdown_timeout_seconds):
            _log_failure(operation, "DeadlineExceeded")
        return succeeded.is_set()

    def flush(self) -> bool:
        """Espera o envio da fila até o prazo; `True` não garante que o servidor aceitou."""
        client = self._client
        return client is None or self._run_with_deadline("flush", client.flush)

    def shutdown(self) -> bool:
        """Esvazia a fila e encerra o cliente, dentro do prazo. Chamadas repetidas são inócuas."""
        client, self._client = self._client, None
        if client is None:
            return True
        atexit.unregister(self.shutdown)

        def drain_and_stop() -> None:
            # o shutdown do SDK para antes o cache de prompts (~1 s) e gastaria o prazo
            client.flush()
            client.shutdown()

        return self._run_with_deadline("shutdown", drain_and_stop)


def create_observability(
    settings: Settings,
    *,
    client_factory: Callable[[Settings], Any] | None = None,
) -> Observability:
    """Fábrica: retorna `NoOpObservability` sem chaves e `LangfuseObservability` com chaves."""
    if not settings.langfuse_configured:
        return NoOpObservability()
    return LangfuseObservability(settings, client_factory=client_factory)
