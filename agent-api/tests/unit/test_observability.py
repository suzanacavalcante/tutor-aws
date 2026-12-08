"""Testes unitários sem rede de observabilidade com Langfuse v2 (ADR-0007, ADR-0013, #31).

Cobre:
- Sem chaves -> NoOpObservability (`enabled=False`, `build_langchain_callbacks -> []`).
- Com chaves -> `CallbackHandler` montado com `session_id = thread_id`, `user_id` e `tags`.
- Evento `guard_blocked` (Guarda A2) e evento `s2_answer_leak_suspected` (S2 só registra).
- Sanitização de dados sensíveis (sem API keys/senhas em metadados nem logs).
- Falha simulada no handler, no registro de evento e no `flush()` nunca propaga exceção.
"""

from __future__ import annotations

import logging
from typing import Any

import pytest

from app.config import Settings
from app.domain.observability import (
    EVENT_GUARD_BLOCKED,
    EVENT_S2_LEAK_SUSPECTED,
    TraceContext,
    sanitize_trace_metadata,
)
from app.infrastructure.langfuse_observability import (
    LangfuseObservability,
    NoOpObservability,
    create_observability,
)


class _FakeTrace:
    def __init__(self, kwargs: dict[str, Any]) -> None:
        self.kwargs = kwargs
        self.events: list[dict[str, Any]] = []

    def event(self, **kwargs: Any) -> None:
        self.events.append(kwargs)


class _FakeLangfuseClient:
    def __init__(self) -> None:
        self.traces: list[_FakeTrace] = []
        self.flushed = False
        self.fail_with: Exception | None = None

    def trace(self, **kwargs: Any) -> _FakeTrace:
        if self.fail_with is not None:
            raise self.fail_with
        trace = _FakeTrace(kwargs)
        self.traces.append(trace)
        return trace

    def flush(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        self.flushed = True


def _settings_with_keys() -> Settings:
    return Settings(
        LANGFUSE_PUBLIC_KEY="pk-lf-public-demo",
        LANGFUSE_SECRET_KEY="sk-lf-super-secret-value",
        LANGFUSE_HOST="http://langfuse:3000",
        LLM_MODEL="qwen2.5:7b",
        APP_ENV="local",
    )


def test_sem_chaves_ou_chaves_incompletas_retorna_noop_sem_handler() -> None:
    obs_empty = create_observability(Settings())
    assert isinstance(obs_empty, NoOpObservability)
    assert obs_empty.enabled is False

    ctx = TraceContext(thread_id="thread-1", user_id="user-1")
    assert obs_empty.build_langchain_callbacks(ctx) == []
    assert (
        obs_empty.record_guard_blocked(ctx, tool_name="submit_answer", reason="no_letter") is False
    )
    assert obs_empty.record_s2_event(ctx, reason="leak_pattern") is False
    obs_empty.flush()

    # Faltando LANGFUSE_HOST -> continua NoOp (exige as 3 variáveis, RNF-08)
    partial = Settings(LANGFUSE_PUBLIC_KEY="pk-lf-1", LANGFUSE_SECRET_KEY="sk-lf-1")
    assert isinstance(create_observability(partial), NoOpObservability)


def test_com_chaves_cria_callback_com_session_user_tags_e_registra_guard_blocked_e_s2() -> None:
    captured_cb: dict[str, Any] = {}

    def _fake_callback_factory(**kwargs: Any) -> dict[str, Any]:
        captured_cb.update(kwargs)
        return {"kind": "fake-handler", **kwargs}

    fake_client = _FakeLangfuseClient()
    obs = create_observability(
        _settings_with_keys(),
        langfuse_client=fake_client,
        callback_factory=_fake_callback_factory,
    )
    assert isinstance(obs, LangfuseObservability)
    assert obs.enabled is True

    ctx = TraceContext(
        thread_id="thread-abc",
        user_id="user-42",
        extra_tags=("clf-c02",),
    )
    callbacks = obs.build_langchain_callbacks(ctx)
    assert len(callbacks) == 1
    assert captured_cb["session_id"] == "thread-abc"
    assert captured_cb["user_id"] == "user-42"
    assert captured_cb["host"] == "http://langfuse:3000"
    assert captured_cb["tags"] == ["model:qwen2.5:7b", "env:local", "clf-c02"]

    # Evento guard_blocked (Guarda A2, ADR-0013) com sanitização de segredos
    ok_guard = obs.record_guard_blocked(
        ctx,
        tool_name="submit_answer",
        reason="selected_not_in_user_message",
        question_id="cc-001",
        metadata={
            "api_key": "sk-should-be-removed",
            "note": "chave vazada sk-lf-1234567890",
        },
    )
    assert ok_guard is True
    assert len(fake_client.traces) == 1
    guard_trace = fake_client.traces[0]
    assert guard_trace.kwargs["name"] == EVENT_GUARD_BLOCKED
    assert guard_trace.kwargs["session_id"] == "thread-abc"
    assert guard_trace.kwargs["user_id"] == "user-42"
    assert "api_key" not in guard_trace.kwargs["metadata"]
    assert guard_trace.kwargs["metadata"]["note"] == "[REDACTED]"
    assert guard_trace.kwargs["metadata"]["question_id"] == "cc-001"
    assert guard_trace.events[0]["name"] == EVENT_GUARD_BLOCKED

    # Evento S2 em modo registro (sem bloquear, ADR-0013)
    ok_s2 = obs.record_s2_event(ctx, reason="possible_answer_key_in_free_text")
    assert ok_s2 is True
    assert fake_client.traces[1].kwargs["name"] == EVENT_S2_LEAK_SUSPECTED
    assert fake_client.traces[1].kwargs["metadata"]["mode"] == "log_only"

    # Flush no shutdown
    obs.flush()
    assert fake_client.flushed is True


def test_falha_simulada_do_langfuse_nao_propaga_nem_vaza_secret_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def _boom_callback(**_kwargs: Any) -> Any:
        raise RuntimeError("langfuse callback unavailable")

    fake_client = _FakeLangfuseClient()
    fake_client.fail_with = ConnectionError("langfuse down")

    obs = create_observability(
        _settings_with_keys(),
        langfuse_client=fake_client,
        callback_factory=_boom_callback,
    )
    ctx = TraceContext(thread_id="t-fail", user_id="u-fail")

    with caplog.at_level(logging.WARNING, logger="agent_api.observability"):
        assert obs.build_langchain_callbacks(ctx) == []
        assert obs.record_guard_blocked(ctx, tool_name="submit_answer", reason="blocked") is False
        assert obs.record_s2_event(ctx, reason="s2") is False
        obs.flush()  # nunca propaga no shutdown

    log_text = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "sk-lf-super-secret-value" not in log_text


def test_sanitize_trace_metadata_remove_chaves_sensiveis_e_credenciais() -> None:
    cleaned = sanitize_trace_metadata(
        {
            "ok_field": "valor normal",
            "secret_key": "nao-pode-ir",
            "authorization": "Bearer xyz",
            "nested": {"password": "123", "url": "postgresql://user:pass@host/db"},
        }
    )
    assert cleaned == {
        "ok_field": "valor normal",
        "nested": {"url": "[REDACTED]"},
    }
