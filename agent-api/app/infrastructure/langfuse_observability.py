"""Adaptador de observabilidade com Langfuse v2 (`langfuse<3`, opcional por config, #31).

Regras atendidas:
- ADR-0007 / D-32: SDK `langfuse==2.60.10` (`<3`), uso local/demonstração.
- RNF-08: ativa somente se `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` e `LANGFUSE_HOST`
  estiverem presentes; caso contrário, `create_observability()` devolve `NoOpObservability`.
- RNF-18: `session_id = thread_id`, `user_id = user_id` e tags (`model:<...>`, `env:<...>`).
- ADR-0013 / D-40: registra eventos `guard_blocked` (Guarda A2) e `s2_answer_leak_suspected`
  (filtro S2 em modo de registro, sem bloquear).
- RNF-03 / RNF-11: nunca registra `LANGFUSE_SECRET_KEY` em logs nem propaga exceções ao `/chat`;
  `flush()` seguro no shutdown.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from typing import Any

from app.application.ports import Observability
from app.config import Settings
from app.domain.observability import (
    EVENT_GUARD_BLOCKED,
    EVENT_S2_LEAK_SUSPECTED,
    TraceContext,
    build_trace_tags,
    sanitize_trace_metadata,
)

logger = logging.getLogger("agent_api.observability")


class NoOpObservability:
    """Handler nulo usado quando as chaves do Langfuse não estão configuradas (RNF-08)."""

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
        reason: str,
        question_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        return False

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        return False

    def flush(self) -> None:
        return None


def _default_langfuse_client_factory(
    *,
    public_key: str,
    secret_key: str,
    host: str,
) -> Any:
    from langfuse import Langfuse

    return Langfuse(public_key=public_key, secret_key=secret_key, host=host)


def _default_callback_handler_factory(
    *,
    public_key: str,
    secret_key: str,
    host: str,
    session_id: str,
    user_id: str | None,
    tags: list[str],
) -> Any:
    from langfuse.callback import CallbackHandler

    return CallbackHandler(
        public_key=public_key,
        secret_key=secret_key,
        host=host,
        session_id=session_id,
        user_id=user_id,
        tags=tags,
    )


class LangfuseObservability:
    """Adaptador Langfuse v2 com degradação graciosa total e flush seguro no shutdown."""

    def __init__(
        self,
        settings: Settings,
        *,
        langfuse_client: Any | None = None,
        client_factory: Callable[..., Any] | None = None,
        callback_factory: Callable[..., Any] | None = None,
    ) -> None:
        if not settings.langfuse_configured:
            raise ValueError("LangfuseObservability exige public_key, secret_key e host.")
        self._settings = settings
        self._public_key = str(settings.langfuse_public_key).strip()
        self._secret_key = str(settings.langfuse_secret_key).strip()
        self._host = str(settings.langfuse_host).strip()
        self._client: Any | None = langfuse_client
        self._client_factory = client_factory or _default_langfuse_client_factory
        self._callback_factory = callback_factory or _default_callback_handler_factory
        self._init_attempted = langfuse_client is not None

    @property
    def enabled(self) -> bool:
        return True

    def _log_failure(self, operation: str, exc: Exception) -> None:
        # Nunca registrar secret_key ou host com credenciais em logs (RNF-03).
        logger.warning(
            "langfuse observability degraded",
            extra={"operation": operation, "error_type": type(exc).__name__},
        )

    def _get_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        if self._init_attempted:
            return None
        self._init_attempted = True
        try:
            self._client = self._client_factory(
                public_key=self._public_key,
                secret_key=self._secret_key,
                host=self._host,
            )
            return self._client
        except Exception as exc:  # noqa: BLE001 - falha de observabilidade nunca derruba o chat
            self._log_failure("init", exc)
            return None

    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]:
        tags = list(
            build_trace_tags(
                context,
                default_model=self._settings.llm_model,
                default_environment=self._settings.app_environment,
            )
        )
        try:
            handler = self._callback_factory(
                public_key=self._public_key,
                secret_key=self._secret_key,
                host=self._host,
                session_id=context.thread_id,
                user_id=context.user_id,
                tags=tags,
            )
            return [handler]
        except Exception as exc:  # noqa: BLE001 - nunca derrubar o chat (RNF-11)
            self._log_failure("build_langchain_callbacks", exc)
            return []

    def _record_event(
        self,
        context: TraceContext,
        *,
        event_name: str,
        payload: Mapping[str, Any],
    ) -> bool:
        client = self._get_client()
        if client is None:
            return False
        tags = list(
            build_trace_tags(
                context,
                default_model=self._settings.llm_model,
                default_environment=self._settings.app_environment,
            )
        )
        safe_metadata = sanitize_trace_metadata(payload)
        try:
            trace = client.trace(
                name=event_name,
                session_id=context.thread_id,
                user_id=context.user_id,
                tags=tags,
                metadata=safe_metadata,
            )
            if hasattr(trace, "event"):
                trace.event(name=event_name, metadata=safe_metadata)
            return True
        except Exception as exc:  # noqa: BLE001 - nunca derrubar o chat (RNF-11)
            self._log_failure(f"record_{event_name}", exc)
            return False

    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: str,
        question_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        """Emite evento `guard_blocked` quando a Guarda A2 descarta uma chamada (ADR-0013)."""
        data: dict[str, Any] = {
            "tool_name": tool_name,
            "reason": reason,
            "question_id": question_id,
            **(dict(metadata) if metadata else {}),
        }
        return self._record_event(context, event_name=EVENT_GUARD_BLOCKED, payload=data)

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        """Emite evento do filtro S2 em modo de registro, sem bloquear a resposta (ADR-0013)."""
        data: dict[str, Any] = {
            "mode": "log_only",
            "reason": reason,
            **(dict(metadata) if metadata else {}),
        }
        return self._record_event(context, event_name=EVENT_S2_LEAK_SUSPECTED, payload=data)

    def flush(self) -> None:
        """Descarrega traces pendentes no shutdown da aplicação sem propagar falhas."""
        if self._client is None:
            return
        try:
            self._client.flush()
        except Exception as exc:  # noqa: BLE001 - shutdown nunca quebra por causa do Langfuse
            self._log_failure("flush", exc)


def create_observability(
    settings: Settings,
    *,
    langfuse_client: Any | None = None,
    client_factory: Callable[..., Any] | None = None,
    callback_factory: Callable[..., Any] | None = None,
) -> Observability:
    """Fábrica: retorna `NoOpObservability` sem chaves e `LangfuseObservability` com chaves."""
    if not settings.langfuse_configured:
        return NoOpObservability()
    return LangfuseObservability(
        settings,
        langfuse_client=langfuse_client,
        client_factory=client_factory,
        callback_factory=callback_factory,
    )
