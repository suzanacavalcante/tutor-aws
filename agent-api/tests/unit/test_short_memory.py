"""Testes unitários sem rede da memória curta, guardas A1, vínculo INV-65 e rascunho (issue #29).

A mesma bateria de contrato roda sobre `InMemoryShortMemory` e `RedisShortMemory` (com cliente
Redis fake determinístico e relógio injetável), garantindo substituição de Liskov sem Docker.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.config import Settings
from app.domain.memory import (
    REDIS_UNAVAILABLE_PRACTICE_NOTICE,
    ChatMessage,
    ConversationState,
    MockExamDraft,
    allowed_tools_for_state,
)
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory
from app.infrastructure.redis_short_memory import RedisShortMemory


class MutableClock:
    def __init__(self, current: datetime) -> None:
        self._current = current

    def now(self) -> datetime:
        return self._current

    def advance(self, **kwargs: int) -> None:
        self._current += timedelta(**kwargs)


class _FakePipeline:
    def __init__(self, client: _FakeRedisClient) -> None:
        self._client = client
        self._ops: list[tuple[str, tuple[Any, ...]]] = []

    def rpush(self, key: str, *values: str) -> _FakePipeline:
        self._ops.append(("rpush", (key, *values)))
        return self

    def ltrim(self, key: str, start: int, end: int) -> _FakePipeline:
        self._ops.append(("ltrim", (key, start, end)))
        return self

    def expire(self, key: str, seconds: int) -> _FakePipeline:
        self._ops.append(("expire", (key, seconds)))
        return self

    def execute(self) -> list[Any]:
        self._client._maybe_fail()
        results: list[Any] = []
        for op, args in self._ops:
            results.append(getattr(self._client, op)(*args))
        return results


class _FakeRedisClient:
    """Simulador mínimo de `redis.Redis` com TTL real via `MutableClock` e injeção de falhas."""

    def __init__(self, clock: MutableClock) -> None:
        self._clock = clock
        self._kv: dict[str, str] = {}
        self._lists: dict[str, list[str]] = {}
        self._expiries: dict[str, datetime] = {}
        self.last_ttls: dict[str, int] = {}
        self.fail_with: Exception | None = None

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    def _purge_if_expired(self, key: str) -> None:
        exp = self._expiries.get(key)
        if exp is not None and self._clock.now() >= exp:
            self._kv.pop(key, None)
            self._lists.pop(key, None)
            self._expiries.pop(key, None)

    def pipeline(self) -> _FakePipeline:
        return _FakePipeline(self)

    def rpush(self, key: str, *values: str) -> int:
        self._maybe_fail()
        self._purge_if_expired(key)
        bucket = self._lists.setdefault(key, [])
        bucket.extend(values)
        return len(bucket)

    def ltrim(self, key: str, start: int, end: int) -> bool:
        self._maybe_fail()
        self._purge_if_expired(key)
        bucket = self._lists.get(key, [])
        if end == -1:
            self._lists[key] = bucket[start:]
        else:
            self._lists[key] = bucket[start : end + 1]
        return True

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        self._maybe_fail()
        self._purge_if_expired(key)
        bucket = self._lists.get(key, [])
        if end == -1:
            return list(bucket[start:])
        return list(bucket[start : end + 1])

    def expire(self, key: str, seconds: int) -> bool:
        self._maybe_fail()
        self.last_ttls[key] = seconds
        self._expiries[key] = self._clock.now() + timedelta(seconds=seconds)
        return True

    def get(self, key: str) -> str | None:
        self._maybe_fail()
        self._purge_if_expired(key)
        return self._kv.get(key)

    def set(
        self,
        key: str,
        value: str,
        *,
        nx: bool = False,
        ex: int | None = None,
    ) -> bool:
        self._maybe_fail()
        self._purge_if_expired(key)
        if nx and key in self._kv:
            return False
        self._kv[key] = value
        if ex is not None:
            self.expire(key, ex)
        return True

    def delete(self, key: str) -> int:
        self._maybe_fail()
        removed = int(key in self._kv or key in self._lists)
        self._kv.pop(key, None)
        self._lists.pop(key, None)
        self._expiries.pop(key, None)
        return removed


def _make_memory(backend: str, clock: MutableClock) -> tuple[Any, _FakeRedisClient | None]:
    if backend == "in_memory":
        mem = InMemoryShortMemory(
            window=3,
            ttl_seconds=3_600,
            full_draft_ttl_seconds=6_300,
            domain_draft_ttl_seconds=604_800,
            max_message_chars=120,
            clock=clock,
        )
        return mem, None
    fake_redis = _FakeRedisClient(clock)
    settings = Settings(
        REDIS_URL="rediss://secret-user:super-secret@redis.aws.internal:6379/0",
        SHORT_MEMORY_WINDOW=3,
        SHORT_MEMORY_TTL=3_600,
        MOCK_EXAM_FULL_DRAFT_TTL_SECONDS=6_300,
        MOCK_EXAM_DOMAIN_DRAFT_TTL_SECONDS=604_800,
        MAX_MESSAGE_CHARS=120,
    )
    return RedisShortMemory(settings, redis_client=fake_redis), fake_redis


@pytest.mark.parametrize("backend", ["in_memory", "redis"])
def test_janela_ttl_isolamento_threads_e_mensagem_vazia(backend: str) -> None:
    """Cobre janela, TTL, isolamento entre threads (INV-44), mensagem vazia e truncamento."""
    clock = MutableClock(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    memory, _ = _make_memory(backend, clock)

    # 1) 2ª mensagem recupera contexto da 1ª na mesma thread; outra thread fica isolada
    assert memory.save("t-1", [ChatMessage("human", "O que é S3?")]) is True
    assert memory.save("t-1", [ChatMessage("ai", "Armazenamento de objetos.")]) is True
    assert memory.save("t-2", [ChatMessage("human", "Fale sobre IAM.")]) is True

    res_t1 = memory.load("t-1")
    assert res_t1.available is True
    assert [m.content for m in res_t1.messages] == ["O que é S3?", "Armazenamento de objetos."]
    assert [m.content for m in memory.load("t-2").messages] == ["Fale sobre IAM."]

    # 2) Mensagem vazia ignorada sem corromper histórico; texto longo truncado no teto
    assert memory.save("t-1", [ChatMessage("human", "   ")]) is True
    assert memory.save("t-1", [ChatMessage("human", "x" * 300)]) is True
    assert memory.save("t-1", [ChatMessage("ai", "Última resposta")]) is True

    # Janela = 3: mantém apenas as 3 mais recentes
    trimmed = memory.load("t-1").messages
    assert len(trimmed) == 3
    assert trimmed[0].content == "Armazenamento de objetos."
    assert len(trimmed[1].content) == 120
    assert trimmed[2].content == "Última resposta"

    # 3) TTL expirado apaga o histórico da thread
    clock.advance(seconds=3_601)
    assert memory.load("t-1").messages == ()


@pytest.mark.parametrize("backend", ["in_memory", "redis"])
def test_vinculo_thread_owner_inv65_recusa_outro_aluno(backend: str) -> None:
    """D-44 / INV-65: thread vinculada a um user_id recusa combinação diferente com mismatch."""
    clock = MutableClock(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    memory, _ = _make_memory(backend, clock)

    assert memory.bind_thread_owner("thread-uuid-1", "user-alice") == "bound"
    assert memory.verify_thread_owner("thread-uuid-1", "user-alice") == "ok"
    assert memory.verify_thread_owner("thread-uuid-1", "user-bob") == "mismatch"
    assert memory.bind_thread_owner("thread-uuid-1", "user-bob") == "mismatch"


@pytest.mark.parametrize("backend", ["in_memory", "redis"])
def test_rascunho_simulado_ttl_por_tipo_e_isolamento_por_mock_exam_id_inv59(backend: str) -> None:
    """ADR-0014 / D-48 / INV-59: TTL próprio por tipo e isolamento por `(user_id, mock_exam_id)`."""
    clock = MutableClock(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    memory, fake_redis = _make_memory(backend, clock)

    full_draft = MockExamDraft(
        user_id="u-1",
        mock_exam_id="m-full",
        kind="full",
        answers={"cc-001": ("A",)},
        deadline_at=clock.now() + timedelta(minutes=90),
    )
    domain_draft = MockExamDraft(
        user_id="u-1",
        mock_exam_id="m-domain",
        kind="domain",
        answers={"cc-001": ("B",)},
    )
    other_user_draft = MockExamDraft(
        user_id="u-2",
        mock_exam_id="m-full",
        kind="full",
        answers={"cc-001": ("C",)},
    )

    assert memory.save_mock_draft(full_draft) is True
    assert memory.save_mock_draft(domain_draft) is True
    assert memory.save_mock_draft(other_user_draft) is True

    if fake_redis is not None:
        assert fake_redis.last_ttls["tutor:short_memory:mock_draft:u-1:m-full"] == 6_300
        assert fake_redis.last_ttls["tutor:short_memory:mock_draft:u-1:m-domain"] == 604_800

    # INV-59: mesma question_id em dois simulados abertos do mesmo aluno guarda respostas separadas
    ok_full, loaded_full = memory.load_mock_draft("u-1", "m-full")
    ok_dom, loaded_dom = memory.load_mock_draft("u-1", "m-domain")
    ok_other, loaded_other = memory.load_mock_draft("u-2", "m-full")
    assert ok_full and loaded_full is not None and loaded_full.answers == {"cc-001": ("A",)}
    assert ok_dom and loaded_dom is not None and loaded_dom.answers == {"cc-001": ("B",)}
    assert ok_other and loaded_other is not None and loaded_other.answers == {"cc-001": ("C",)}

    # Enviar/remover um simulado NÃO altera o rascunho do outro
    assert memory.delete_mock_draft("u-1", "m-full") is True
    assert memory.load_mock_draft("u-1", "m-full") == (True, None)
    assert memory.load_mock_draft("u-1", "m-domain")[1] == domain_draft

    # TTL do completo (105 min = 6300s) expira antes de 24h; domínio (7 dias) sobrevive a 24h!
    assert memory.save_mock_draft(full_draft) is True
    clock.advance(seconds=6_301)
    assert memory.load_mock_draft("u-1", "m-full") == (True, None)
    assert memory.load_mock_draft("u-1", "m-domain")[1] == domain_draft

    clock.advance(days=7)
    assert memory.load_mock_draft("u-1", "m-domain") == (True, None)


def test_falha_do_redis_fail_closed_ds03_sem_excecao_e_sem_vazar_credencial(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """DS-03 / RNF-11 / RNF-03: Redis fora não lança exceção, avisa e bloqueia escritas A1."""
    clock = MutableClock(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    memory, fake_redis = _make_memory("redis", clock)
    assert fake_redis is not None
    fake_redis.fail_with = RedisConnectionError("connection refused")

    with caplog.at_level(logging.WARNING, logger="agent_api.short_memory"):
        load_res = memory.load("t-fail")
        assert load_res.available is False
        assert load_res.messages == ()
        assert load_res.notice == REDIS_UNAVAILABLE_PRACTICE_NOTICE
        assert memory.save("t-fail", [ChatMessage("human", "oi")]) is False
        assert memory.bind_thread_owner("t-fail", "u-1") == "unavailable"
        assert memory.set_state("t-fail", ConversationState(pending_question_id="cc-001")) is False
        assert memory.load_mock_draft("u-1", "m-1") == (False, None)
        assert memory.delete_mock_draft("u-1", "m-1") is False

    # Também cobre TimeoutError sem retry
    fake_redis.fail_with = RedisTimeoutError("timed out")
    assert memory.get_state("t-fail") == (False, ConversationState())

    # Nenhum log vaza senha ou host da URL do Redis
    log_text = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "super-secret" not in log_text
    assert "redis.aws.internal" not in log_text

    # Guarda A1 + DS-03: com Redis fora, next_questions, submit_answer e submit_mock_exam saem!
    tools_down = allowed_tools_for_state(
        has_user_id=True,
        redis_available=load_res.available,
        state=ConversationState(pending_question_id="cc-001", active_mock_exam_id="m-1"),
    )
    assert "next_questions" not in tools_down
    assert "submit_answer" not in tools_down
    assert "submit_mock_exam" not in tools_down
    assert "get_progress" in tools_down
    assert "list_topics" in tools_down


def test_guarda_a1_com_redis_ativo_e_validacao_url_tls_d34() -> None:
    """Confirma exposição A1 com Redis ativo e aceite de `redis://` e `rediss://` (D-34)."""
    # Sem user_id -> só cadastro e catálogo
    assert allowed_tools_for_state(
        has_user_id=False, redis_available=True, state=ConversationState()
    ) == ("create_user", "list_topics")

    # Com user_id, sem questão pendente nem simulado ativo
    idle_tools = allowed_tools_for_state(
        has_user_id=True, redis_available=True, state=ConversationState()
    )
    assert "next_questions" in idle_tools
    assert "report_question" in idle_tools
    assert "submit_answer" not in idle_tools
    assert "submit_mock_exam" not in idle_tools

    # Com questão pendente e simulado ativo
    busy_tools = allowed_tools_for_state(
        has_user_id=True,
        redis_available=True,
        state=ConversationState(pending_question_id="cc-001", active_mock_exam_id="m-1"),
    )
    assert "submit_answer" in busy_tools
    assert "submit_mock_exam" in busy_tools

    # D-34: aceita redis:// e rediss:// (TLS); recusa esquemas inválidos
    assert Settings(REDIS_URL="redis://localhost:6379/0").redis_url.startswith("redis://")
    assert Settings(REDIS_URL="rediss://cache.amazonaws.com:6379/0").redis_url.startswith(
        "rediss://"
    )
    with pytest.raises(ValidationError):
        Settings(REDIS_URL="http://localhost:6379/0")
