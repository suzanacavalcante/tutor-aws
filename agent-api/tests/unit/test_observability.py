"""Observabilidade com Langfuse v2 (ADR-0007, ADR-0013, #31).

O SDK é o real (`langfuse==2.60.10` + `langchain==0.3.30`) contra um servidor HTTP local,
para provar o que sai pela rede; fakes só para simular falhas do SDK.
"""

from __future__ import annotations

import json
import logging
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.config import Settings
from app.domain.observability import (
    EVENT_GUARD_BLOCKED,
    EVENT_S2_LEAK_SUSPECTED,
    GuardReason,
    S2Reason,
    TraceContext,
    redact_text,
    sanitize_trace_value,
)
from app.infrastructure.langfuse_observability import (
    LangfuseObservability,
    NoOpObservability,
    create_observability,
)

LOGGER = "agent_api.observability"
SECRET_KEY = "sk-lf-super-secret-value"


class _Collector:
    """Servidor de ingestão falso: guarda o que o SDK envia, ou trava sem responder."""

    def __init__(self) -> None:
        self.raw: list[bytes] = []
        self.mode = "ok"
        self.release = threading.Event()
        collector = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                body = self.rfile.read(int(self.headers["Content-Length"]))
                if collector.mode == "hang":
                    collector.release.wait(30)
                    return
                collector.raw.append(body)
                status, answer = 207, b'{"successes": [], "errors": []}'
                if collector.mode == "error":
                    status, answer = 500, b'{"message": "redis://:segredo-servidor@h"}'
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *_args: Any) -> None:
                return None

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def events(self, kind: str | None = None) -> list[dict[str, Any]]:
        items = [item for raw in list(self.raw) for item in json.loads(raw)["batch"]]
        return [i["body"] for i in items if kind is None or i["type"] == kind]

    def wire(self) -> str:
        return b"".join(self.raw).decode()

    def close(self) -> None:
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def collector() -> Iterator[_Collector]:
    server = _Collector()
    yield server
    server.close()


def _settings(host: str, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "LANGFUSE_PUBLIC_KEY": "pk-lf-public-demo",
        "LANGFUSE_SECRET_KEY": SECRET_KEY,
        "LANGFUSE_HOST": host,
        "LLM_MODEL": "qwen2.5:7b",
        "APP_ENV": "local",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def make_obs() -> Iterator[Callable[..., LangfuseObservability]]:
    created: list[LangfuseObservability] = []

    def factory(host: str, **overrides: Any) -> LangfuseObservability:
        obs = create_observability(_settings(host, **overrides))
        assert isinstance(obs, LangfuseObservability)
        created.append(obs)
        return obs

    yield factory
    for obs in created:
        obs.shutdown()


def _records(caplog: pytest.LogCaptureFixture, message: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LOGGER and r.getMessage() == message]


def _log_dump(caplog: pytest.LogCaptureFixture) -> str:
    return " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)


# --- desligado ---------------------------------------------------------------------------


def test_sem_chaves_ou_chaves_incompletas_retorna_noop_sem_handler() -> None:
    obs = create_observability(Settings())
    assert isinstance(obs, NoOpObservability)
    assert obs.enabled is False
    assert obs.build_langchain_callbacks(TraceContext(thread_id="t1", user_id="u1")) == []
    assert obs.flush() is True
    assert obs.shutdown() is True

    partial = Settings(LANGFUSE_PUBLIC_KEY="pk-lf-1", LANGFUSE_SECRET_KEY="sk-lf-1")
    assert isinstance(create_observability(partial), NoOpObservability)
    blank = _settings("http://h:3000", LANGFUSE_SECRET_KEY="   ")
    assert isinstance(create_observability(blank), NoOpObservability)


def test_noop_registra_eventos_de_guarda_no_log(caplog: pytest.LogCaptureFixture) -> None:
    obs = NoOpObservability()
    ctx = TraceContext(thread_id="t1", user_id="u1", trace_id="trace-1")
    with caplog.at_level(logging.INFO, logger=LOGGER):
        assert (
            obs.record_guard_blocked(
                ctx,
                tool_name="submit_answer",
                reason=GuardReason.REPEATED_CALL,
                question_id="cc-001",
            )
            is False
        )
        assert obs.record_s2_event(ctx, reason=S2Reason.ANSWER_KEY_ASSERTED) is False

    guard = _records(caplog, EVENT_GUARD_BLOCKED)[0]
    assert (guard.reason, guard.tool_name, guard.question_id) == (
        "repeated_call",
        "submit_answer",
        "cc-001",
    )
    assert (guard.trace_id, guard.thread_id) == ("trace-1", "t1")
    s2 = _records(caplog, EVENT_S2_LEAK_SUSPECTED)[0]
    assert (s2.reason, s2.mode) == ("answer_key_asserted", "log_only")


def test_secret_key_nao_aparece_em_repr_nem_dump_das_settings() -> None:
    settings = _settings("http://h:3000")
    assert SECRET_KEY not in repr(settings)
    assert SECRET_KEY not in str(settings.model_dump())
    assert settings.langfuse_configured is True


def test_a2_tem_exatamente_quatro_motivos_de_bloqueio() -> None:
    assert [r.value for r in GuardReason] == [
        "choice_not_in_last_message",
        "question_not_pending",
        "user_not_from_session",
        "repeated_call",
    ]


def test_cada_contexto_de_turno_tem_trace_id_proprio() -> None:
    first, second = TraceContext(thread_id="t"), TraceContext(thread_id="t")
    assert first.trace_id and first.trace_id != second.trace_id


# --- SDK real ----------------------------------------------------------------------------


def _fake_llm(answer: str = "S3 guarda objetos.") -> GenericFakeChatModel:
    message = AIMessage(
        content=answer,
        usage_metadata={"input_tokens": 11, "output_tokens": 7, "total_tokens": 18},
    )
    return GenericFakeChatModel(messages=iter([message]))


def test_turno_real_gera_trace_com_sessao_usuario_tags_e_tokens(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    ctx = TraceContext(thread_id="thread-abc", user_id="user-42", extra_tags=("clf-c02",))

    callbacks = obs.build_langchain_callbacks(ctx)
    assert [type(c).__module__ for c in callbacks] == ["langfuse.callback.langchain"]
    chain = RunnableLambda(lambda text: text) | _fake_llm()
    chain.invoke("O que é S3?", config={"callbacks": callbacks})
    assert obs.flush() is True

    traces = collector.events("trace-create")
    assert {t["id"] for t in traces} == {ctx.trace_id}
    assert traces[0]["sessionId"] == "thread-abc"
    assert traces[0]["userId"] == "user-42"
    assert traces[0]["tags"] == ["model:qwen2.5:7b", "env:local", "clf-c02"]
    # as atualizações do próprio handler não podem apagar a identidade do trace
    for update in traces[1:]:
        for field in ("sessionId", "userId", "tags"):
            assert update.get(field, traces[0][field]) == traces[0][field]
    assert any("O que é S3?" in json.dumps(t, ensure_ascii=False) for t in traces)

    generation = collector.events("generation-create") + collector.events("generation-update")
    assert {g["traceId"] for g in generation} == {ctx.trace_id}
    usage = next(g["usage"] for g in generation if g.get("usage"))
    assert (usage["input"], usage["output"], usage["total"]) == (11, 7, 18)


def test_um_unico_cliente_para_varios_turnos(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    first = obs.build_langchain_callbacks(TraceContext(thread_id="t"))[0]
    threads = threading.active_count()
    handlers = [obs.build_langchain_callbacks(TraceContext(thread_id="t"))[0] for _ in range(20)]

    assert threading.active_count() <= threads
    assert all(h.langfuse is None for h in handlers)
    assert {id(h._task_manager) for h in handlers} == {id(first._task_manager)}
    assert len({h.trace.id for h in handlers}) == 20


def test_eventos_de_guarda_entram_no_trace_do_turno(
    collector: _Collector,
    make_obs: Callable[..., LangfuseObservability],
    caplog: pytest.LogCaptureFixture,
) -> None:
    obs = make_obs(collector.url)
    ctx = TraceContext(thread_id="thread-abc", user_id="user-42")
    callbacks = obs.build_langchain_callbacks(ctx)
    RunnableLambda(lambda text: text).invoke("oi", config={"callbacks": callbacks})
    with caplog.at_level(logging.INFO, logger=LOGGER):
        assert obs.record_guard_blocked(
            ctx,
            tool_name="submit_answer",
            reason=GuardReason.CHOICE_NOT_IN_LAST_MESSAGE,
            question_id="cc-001",
        )
        assert obs.record_s2_event(ctx, reason=S2Reason.ANSWER_KEY_ASSERTED)
    obs.flush()

    assert {t["id"] for t in collector.events("trace-create")} == {ctx.trace_id}
    events = {e["name"]: e for e in collector.events("event-create")}
    assert {e["traceId"] for e in events.values()} == {ctx.trace_id}
    assert events[EVENT_GUARD_BLOCKED]["metadata"] == {
        "tool_name": "submit_answer",
        "reason": "choice_not_in_last_message",
        "question_id": "cc-001",
    }
    assert events[EVENT_S2_LEAK_SUSPECTED]["metadata"] == {
        "reason": "answer_key_asserted",
        "mode": "log_only",
    }
    assert _records(caplog, EVENT_GUARD_BLOCKED) and _records(caplog, EVENT_S2_LEAK_SUSPECTED)


def test_evento_sem_callbacks_ainda_leva_sessao_e_usuario(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    ctx = TraceContext(thread_id="thread-9", user_id="user-9")
    obs.record_guard_blocked(ctx, tool_name="submit_answer", reason=GuardReason.REPEATED_CALL)
    obs.flush()

    (trace,) = collector.events("trace-create")
    assert (trace["id"], trace["sessionId"], trace["userId"]) == (
        ctx.trace_id,
        "thread-9",
        "user-9",
    )


def test_campos_de_evento_fora_da_lista_nao_saem(
    collector: _Collector,
    make_obs: Callable[..., LangfuseObservability],
    caplog: pytest.LogCaptureFixture,
) -> None:
    obs = make_obs(collector.url)
    ctx = TraceContext(thread_id="t", user_id="u")
    with caplog.at_level(logging.INFO, logger=LOGGER):
        obs.record_guard_blocked(
            ctx,
            tool_name="a resposta correta é B",
            reason="o gabarito é B",  # type: ignore[arg-type]
            question_id="sk-lf-1234567890abcdef",
        )
    obs.flush()

    (event,) = collector.events("event-create")
    assert event["metadata"] == {"tool_name": "invalid", "reason": "unknown"}
    assert "gabarito" not in collector.wire() + _log_dump(caplog)
    assert "sk-lf-1234567890abcdef" not in collector.wire() + _log_dump(caplog)


def test_chamadas_simultaneas_nao_perdem_eventos(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    results: list[bool] = []
    barrier = threading.Barrier(5)

    def record() -> None:
        barrier.wait()
        results.append(
            obs.record_guard_blocked(
                TraceContext(thread_id="t"),
                tool_name="submit_answer",
                reason=GuardReason.REPEATED_CALL,
            )
        )

    threads = [threading.Thread(target=record) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    obs.flush()

    assert results == [True] * 5
    assert len(collector.events("event-create")) == 5


def test_segredos_e_campos_proibidos_nao_saem_pela_rede(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    ctx = TraceContext(thread_id="t", user_id="u", extra_tags=("redis://:senha-tag@h",))
    config = {
        "callbacks": obs.build_langchain_callbacks(ctx),
        "metadata": {
            "authorization": "Basic dXNlcjpzZW5oYQ==",
            "nota": "Bearer abc.def-meta",
            "longa": "x" * 900,
            "total_tokens": 321,
        },
    }
    tool_result = json.dumps({"is_correct": True, "correct_keys": ["B"], "why_wrong": "porque-sim"})
    RunnableLambda(lambda text: tool_result).invoke(
        f"minha chave {SECRET_KEY} e redis://:senha-entrada@host:6379/0", config=config
    )

    def explode(_value: str) -> str:
        raise RuntimeError("falha em redis://:senha-excecao@h com Bearer abc.def-excecao")

    with pytest.raises(RuntimeError):
        RunnableLambda(explode).invoke("oi", config=config)
    obs.flush()

    wire = collector.wire()
    for leaked in (
        SECRET_KEY,
        "senha-tag",
        "senha-entrada",
        "senha-excecao",
        "abc.def",
        "dXNlcjpzZW5oYQ==",
        "porque-sim",
        "x" * 501,
    ):
        assert leaked not in wire
    assert "minha chave [REDACTED]" in wire
    assert any(e.get("statusMessage") for e in collector.events())
    metadata = [e["metadata"] for e in collector.events("span-create") if e.get("metadata")]
    assert any(m.get("total_tokens") == 321 and m.get("longa") == "x" * 500 for m in metadata)


def test_cliente_recebe_mask_e_fila_limitada(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url, LANGFUSE_MAX_QUEUE_SIZE=10)
    collector.mode = "hang"
    task_manager = obs._client.task_manager
    assert task_manager._mask(data={"k": "Bearer abc.def-123"}) == {"k": "Bearer [REDACTED]"}

    for _ in range(100):
        obs.record_s2_event(TraceContext(thread_id="t"), reason=S2Reason.ANSWER_KEY_ASSERTED)
    assert task_manager._ingestion_queue.qsize() <= 10


def test_timeout_configurado_vale_para_as_requisicoes_do_sdk(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    # sem o repasse, o SDK espera 20 s por requisição e o flush estoura o prazo
    obs = make_obs(collector.url, LANGFUSE_TIMEOUT_SECONDS=1, LANGFUSE_SHUTDOWN_TIMEOUT_SECONDS=8)
    collector.mode = "hang"
    obs.record_s2_event(TraceContext(thread_id="t"), reason=S2Reason.ANSWER_KEY_ASSERTED)

    assert obs.flush() is True


@pytest.mark.parametrize("scenario", ["hang", "closed_port"])
def test_flush_e_shutdown_respeitam_o_prazo(
    collector: _Collector,
    make_obs: Callable[..., LangfuseObservability],
    scenario: str,
) -> None:
    if scenario == "hang":
        collector.mode = "hang"
        host = collector.url
    else:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            host = f"http://127.0.0.1:{probe.getsockname()[1]}"
    obs = make_obs(host, LANGFUSE_SHUTDOWN_TIMEOUT_SECONDS=0.5)
    ctx = TraceContext(thread_id="t")
    for _ in range(40):
        obs.record_s2_event(ctx, reason=S2Reason.ANSWER_KEY_ASSERTED)

    started = time.monotonic()
    obs.flush()
    obs.shutdown()
    assert time.monotonic() - started < 2.5

    assert obs.enabled is False
    assert obs.build_langchain_callbacks(ctx) == []
    assert obs.record_s2_event(ctx, reason=S2Reason.ANSWER_KEY_ASSERTED) is False


@pytest.mark.parametrize("mode", ["hang", "ok"])
def test_saida_do_processo_sem_chamar_shutdown(collector: _Collector, mode: str) -> None:
    """Servidor travado não segura a saída; servidor são recebe o que estava na fila."""
    collector.mode = mode
    script = textwrap.dedent(
        f"""
        from app.config import Settings
        from app.domain.observability import S2Reason, TraceContext
        from app.infrastructure.langfuse_observability import create_observability

        obs = create_observability(Settings(
            LANGFUSE_PUBLIC_KEY="pk-lf-x", LANGFUSE_SECRET_KEY="sk-lf-x",
            LANGFUSE_HOST="{collector.url}", LANGFUSE_TIMEOUT_SECONDS=30,
            LANGFUSE_SHUTDOWN_TIMEOUT_SECONDS=0.5))
        for _ in range(40):
            obs.record_s2_event(TraceContext(thread_id="t"), reason=S2Reason.ANSWER_KEY_ASSERTED)
        print("fim", flush=True)
        """
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    assert "fim" in completed.stdout
    if mode == "ok":
        assert len(collector.events("event-create")) == 40


def test_logs_do_sdk_nao_vazam_payload_nem_resposta_do_servidor(
    collector: _Collector,
    make_obs: Callable[..., LangfuseObservability],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # handler próprio na raiz, como o da aplicação: o `caplog` também se prende a loggers
    # que não propagam e esconderia a contenção
    records: list[logging.LogRecord] = []
    root_handler = logging.Handler(level=logging.DEBUG)
    root_handler.emit = records.append  # type: ignore[method-assign]
    root = logging.getLogger()
    monkeypatch.setattr(root, "level", logging.DEBUG)
    monkeypatch.setattr(root, "handlers", [root_handler])
    monkeypatch.setenv("LANGFUSE_DEBUG", "True")
    collector.mode = "error"

    obs = make_obs(collector.url)
    callbacks = obs.build_langchain_callbacks(TraceContext(thread_id="t"))
    RunnableLambda(lambda t: t).invoke("texto-do-aluno", config={"callbacks": callbacks})
    obs.flush()

    dump = " ".join(r.getMessage() + str(r.__dict__) for r in records)
    assert "texto-do-aluno" not in dump
    assert "segredo-servidor" not in dump
    assert any(r.getMessage() == "langfuse sdk warning" for r in records)


# --- falhas ------------------------------------------------------------------------------


class _BrokenClient:
    def trace(self, **_kwargs: Any) -> Any:
        raise ConnectionError(f"langfuse down {SECRET_KEY}")

    def flush(self) -> None:
        raise ConnectionError("langfuse down")

    shutdown = flush


def _failing_factory(_settings: Settings) -> Any:
    raise ModuleNotFoundError(f"sem langchain {SECRET_KEY}")


@pytest.mark.parametrize("factory", [_failing_factory, lambda _s: _BrokenClient()])
def test_falha_do_langfuse_nao_propaga_nem_vaza_e_o_log_permanece(
    factory: Callable[[Settings], Any], caplog: pytest.LogCaptureFixture
) -> None:
    ctx = TraceContext(thread_id="t-fail", user_id="u-fail")
    with caplog.at_level(logging.INFO, logger=LOGGER):
        obs = create_observability(_settings("http://h:3000"), client_factory=factory)
        assert obs.build_langchain_callbacks(ctx) == []
        assert (
            obs.record_guard_blocked(
                ctx, tool_name="submit_answer", reason=GuardReason.REPEATED_CALL
            )
            is False
        )
        assert obs.record_s2_event(ctx, reason=S2Reason.ANSWER_KEY_ASSERTED) is False
        obs.flush()
        obs.shutdown()

    assert _records(caplog, EVENT_GUARD_BLOCKED) and _records(caplog, EVENT_S2_LEAK_SUSPECTED)
    assert _records(caplog, "langfuse observability degraded")
    assert SECRET_KEY not in _log_dump(caplog)


def test_entrada_malformada_nao_propaga(
    collector: _Collector, make_obs: Callable[..., LangfuseObservability]
) -> None:
    obs = make_obs(collector.url)
    bad = TraceContext(thread_id="t", extra_tags=(None,))  # type: ignore[arg-type]
    assert obs.build_langchain_callbacks(bad) == []
    assert (
        obs.record_guard_blocked(bad, tool_name=None, reason=None)  # type: ignore[arg-type]
        is False
    )
    assert (
        NoOpObservability().record_s2_event(None, reason=None) is False  # type: ignore[arg-type]
    )


# --- higiene (domínio) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("redis://:minhasenha@host:6379/0", "minhasenha"),
        ("postgresql://user:p@ss@host/db", "p@ss"),
        ("Authorization: Bearer abc.def", "abc.def"),
        ("conninfo host=db password=minhasenha", "minhasenha"),
        ("chave AKIAABCDEFGHIJKLMNOP aqui", "AKIAABCDEFGHIJKLMNOP"),
        ("pk-lf-1234567890abcdef", "1234567890abcdef"),
        ("{'correct_keys': ['B']}", "['B']"),
        ('{"whyWrong": {"A": "motivo"}}', "motivo"),
    ],
)
def test_redact_text_mascara_segredos_e_gabarito(text: str, secret: str) -> None:
    assert secret not in redact_text(text)


@pytest.mark.parametrize(
    "text",
    ["O plano Basic Support é gratuito.", "Qual a diferença entre S3 e EBS?", "task-queue-1"],
)
def test_redact_text_preserva_conversa_normal(text: str) -> None:
    assert redact_text(text) == text


def test_sanitize_trata_chaves_excecoes_ciclos_e_truncamento() -> None:
    cyclic: dict[str, Any] = {"ok": "valor"}
    cyclic["self"] = cyclic
    cleaned = sanitize_trace_value(
        {
            "input_tokens": 11,
            "total_tokens": 18,
            "access_token": "abc",
            "secret_key": "abc",
            "correct_keys": ["B"],
            "why_wrong": "x",
            "erro": ValueError("redis://:senha@h"),
            "ciclo": cyclic,
            "longo": "y" * 20,
        },
        max_chars=10,
    )
    assert cleaned["input_tokens"] == 11 and cleaned["total_tokens"] == 18
    for key in ("access_token", "secret_key", "correct_keys", "why_wrong"):
        assert cleaned[key] == "[REDACTED]"
    assert "senha" not in cleaned["erro"]
    assert cleaned["ciclo"] == {"ok": "valor", "self": "[CYCLE]"}
    assert cleaned["longo"] == "y" * 10
