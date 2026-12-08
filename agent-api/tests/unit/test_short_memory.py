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
from redis.exceptions import ResponseError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.config import Settings
from app.domain.memory import (
    REDIS_UNAVAILABLE_PRACTICE_NOTICE,
    ChatMessage,
    ConversationState,
    MockExamDraft,
    allowed_tools_for_state,
    trim_messages,
)
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory
from app.infrastructure.redis_short_memory import RedisShortMemory
from app.logging import JsonLogFormatter


class MutableClock:
    def __init__(self, current: datetime) -> None:
        self._current = current

    def now(self) -> datetime:
        return self._current

    def advance(self, **kwargs: int) -> None:
        self._current += timedelta(**kwargs)


class _FakePipeline:
    def __init__(self, client: _FakeRedisClient, transaction: bool) -> None:
        self._client = client
        self.transaction = transaction
        self.ops: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Any:
        if name not in ("rpush", "ltrim", "expire", "set", "hset", "delete", "zadd", "zrem"):
            raise AttributeError(name)

        def queue(*args: Any, **kwargs: Any) -> _FakePipeline:
            self.ops.append((name, args, kwargs))
            return self

        return queue

    def execute(self) -> list[Any]:
        self._client._maybe_fail()
        self._client.executed.append(self)
        return [getattr(self._client, op)(*args, **kwargs) for op, args, kwargs in self.ops]


class _FakeRedisClient:
    """Simulador mínimo de `redis.Redis` com TTL real via `MutableClock` e injeção de falhas."""

    def __init__(self, clock: MutableClock) -> None:
        self._clock = clock
        self._kv: dict[str, str] = {}
        self._lists: dict[str, list[str]] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self._expiries: dict[str, datetime] = {}
        self.executed: list[_FakePipeline] = []
        self.fail_with: BaseException | None = None

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    def _exists(self, key: str) -> bool:
        self._maybe_fail()
        exp = self._expiries.get(key)
        if exp is not None and self._clock.now() >= exp:
            self._drop(key)
        return key in self._kv or key in self._lists or key in self._hashes

    def _drop(self, key: str) -> None:
        for store in (self._kv, self._lists, self._hashes, self._expiries):
            store.pop(key, None)

    def ttl_of(self, key: str) -> int | None:
        if not self._exists(key) or key not in self._expiries:
            return None
        return int((self._expiries[key] - self._clock.now()).total_seconds())

    def raw_list(self, key: str) -> list[str]:
        return list(self._lists.get(key, []))

    def pipeline(self, transaction: bool = True) -> _FakePipeline:
        return _FakePipeline(self, transaction)

    def rpush(self, key: str, *values: str) -> int:
        self._exists(key)
        bucket = self._lists.setdefault(key, [])
        bucket.extend(values)
        return len(bucket)

    def ltrim(self, key: str, start: int, end: int) -> bool:
        if self._exists(key):
            bucket = self._lists[key]
            self._lists[key] = bucket[start:] if end == -1 else bucket[start : end + 1]
        return True

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        self._exists(key)
        bucket = self._lists.get(key, [])
        return list(bucket[start:] if end == -1 else bucket[start : end + 1])

    def expire(self, key: str, seconds: int, *, gt: bool = False) -> bool:
        if not self._exists(key):
            return False
        new = self._clock.now() + timedelta(seconds=seconds)
        current = self._expiries.get(key)
        if gt and (current is None or new <= current):
            return False
        self._expiries[key] = new
        return True

    def get(self, key: str) -> str | None:
        self._exists(key)
        return self._kv.get(key)

    def set(self, key: str, value: str, *, nx: bool = False, ex: int | None = None) -> bool:
        if self._exists(key) and nx:
            return False
        self._kv[key] = value
        self._expiries.pop(key, None)
        if ex is not None:
            self.expire(key, ex)
        return True

    def hset(self, key: str, mapping: dict[str, str]) -> int:
        self._exists(key)
        self._hashes.setdefault(key, {}).update(mapping)
        return len(mapping)

    def hgetall(self, key: str) -> dict[str, str]:
        self._exists(key)
        if key in self._kv or key in self._lists:
            raise ResponseError("WRONGTYPE")
        return dict(self._hashes.get(key, {}))

    def zadd(self, key: str, mapping: dict[str, float]) -> int:
        self._maybe_fail()
        self.zsets.setdefault(key, {}).update(mapping)
        return len(mapping)

    def zrem(self, key: str, member: str) -> int:
        self._maybe_fail()
        return int(self.zsets.get(key, {}).pop(member, None) is not None)

    def zrangebyscore(self, key: str, low: str, high: float) -> list[str]:
        self._maybe_fail()
        assert low == "-inf"
        items = sorted(self.zsets.get(key, {}).items(), key=lambda item: item[1])
        return [member for member, score in items if score <= high]

    def delete(self, key: str) -> int:
        removed = int(self._exists(key))
        self._drop(key)
        return removed


BACKENDS = ["in_memory", "redis"]
KEY = "tutor:short_memory"
T0 = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)


def _make_memory(backend: str, clock: MutableClock) -> tuple[Any, _FakeRedisClient | None]:
    if backend == "in_memory":
        mem = InMemoryShortMemory(
            window=3,
            ttl_seconds=3_600,
            domain_draft_ttl_seconds=604_800,
            max_message_chars=120,
            max_ai_message_chars=200,
            clock=clock,
        )
        return mem, None
    fake_redis = _FakeRedisClient(clock)
    settings = Settings(
        REDIS_URL="rediss://secret-user:super-secret@redis.aws.internal:6379/0",
        SHORT_MEMORY_WINDOW=3,
        SHORT_MEMORY_TTL=3_600,
        MOCK_EXAM_DOMAIN_DRAFT_TTL_SECONDS=604_800,
        MAX_MESSAGE_CHARS=120,
        MAX_AI_MESSAGE_CHARS=200,
    )
    memory = RedisShortMemory(settings, redis_client=fake_redis, clock=clock)
    return memory, fake_redis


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
        deadline_at=clock.now() + timedelta(minutes=90),
    )

    assert memory.save_mock_draft(full_draft) is True
    assert memory.save_mock_draft(domain_draft) is True
    assert memory.save_mock_draft(other_user_draft) is True

    if fake_redis is not None:
        assert fake_redis.ttl_of(f"{KEY}:mock_draft:u-1:m-full") == 6_300
        assert fake_redis.ttl_of(f"{KEY}:mock_draft:u-1:m-domain") == 604_800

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


# --- revisão do PR #113 -----------------------------------------------------------------------


def _full_draft(clock: MutableClock, minutes: float = 90, **answers: str) -> MockExamDraft:
    return MockExamDraft(
        user_id="u-1",
        mock_exam_id="m-1",
        kind="full",
        answers={q: (a,) for q, a in answers.items()},
        deadline_at=clock.now() + timedelta(minutes=minutes),
    )


@pytest.mark.parametrize("backend", BACKENDS)
def test_verify_so_le_e_nao_cria_dono(backend: str) -> None:
    """INV-65 (achado 1): verificar não cria dono; só o bind explícito vincula."""
    memory, fake_redis = _make_memory(backend, MutableClock(T0))

    assert memory.verify_thread_owner("t-1", "alice") == "unowned"
    if fake_redis is not None:
        assert fake_redis.get(f"{KEY}:owner:t-1") is None
    assert memory.bind_thread_owner("t-1", "bob") == "bound"
    assert memory.verify_thread_owner("t-1", "bob") == "ok"


@pytest.mark.parametrize("backend", BACKENDS)
def test_verify_nao_renova_ttl(backend: str) -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    assert memory.bind_thread_owner("t-1", "alice") == "bound"

    clock.advance(seconds=3_000)
    assert memory.verify_thread_owner("t-1", "alice") == "ok"
    clock.advance(seconds=700)

    assert memory.verify_thread_owner("t-1", "alice") == "unowned"


@pytest.mark.parametrize("backend", BACKENDS)
def test_verify_separa_thread_sem_dono_de_thread_de_outro_aluno(backend: str) -> None:
    """D-01 / INV-65: no cadastro (sem `user_id`) só a thread sem dono pode ser usada."""
    memory, _ = _make_memory(backend, MutableClock(T0))
    assert memory.save("cadastro", [ChatMessage("human", "quero me cadastrar")]) is True

    assert memory.verify_thread_owner("cadastro", None) == "unowned"
    assert memory.verify_thread_owner("cadastro", "alice") == "unowned"

    assert memory.bind_thread_owner("cadastro", "alice") == "bound"
    assert memory.verify_thread_owner("cadastro", None) == "mismatch"
    assert memory.verify_thread_owner("cadastro", "bob") == "mismatch"
    assert memory.verify_thread_owner("cadastro", "alice") == "ok"

    # identificador em branco não é "modo cadastro": recusa
    assert memory.verify_thread_owner("nova", "  ") == "mismatch"
    assert memory.verify_thread_owner("  ", None) == "mismatch"


@pytest.mark.parametrize("backend", BACKENDS)
def test_bind_do_proprio_dono_renova_o_ttl(backend: str) -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    assert memory.bind_thread_owner("t-1", "alice") == "bound"

    clock.advance(seconds=3_000)
    assert memory.bind_thread_owner("t-1", "alice") == "ok"
    clock.advance(seconds=3_000)

    assert memory.verify_thread_owner("t-1", "alice") == "ok"


@pytest.mark.parametrize("backend", BACKENDS)
def test_save_renova_dono_e_estado_junto_com_as_mensagens(backend: str) -> None:
    """Achado 1: o dono não expira antes do histórico; Bob não assume a thread da Alice."""
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    assert memory.bind_thread_owner("t-1", "alice") == "bound"
    assert memory.set_state("t-1", ConversationState(pending_question_id="cc-001")) is True

    clock.advance(seconds=3_000)
    assert memory.save("t-1", [ChatMessage("human", "oi")]) is True
    clock.advance(seconds=3_000)

    assert memory.verify_thread_owner("t-1", "alice") == "ok"
    assert memory.verify_thread_owner("t-1", "bob") == "mismatch"
    assert memory.get_state("t-1") == (True, ConversationState(pending_question_id="cc-001"))


def test_save_renova_ttls_no_mesmo_multi() -> None:
    memory, fake_redis = _make_memory("redis", MutableClock(T0))
    assert memory.save("t-1", [ChatMessage("human", "oi")]) is True

    pipe = fake_redis.executed[-1]
    expired_keys = {args[0] for op, args, _ in pipe.ops if op == "expire"}
    assert pipe.transaction is True
    assert expired_keys == {f"{KEY}:{kind}:t-1" for kind in ("messages", "owner", "state")}


def test_ltrim_mantem_a_lista_crua_na_janela_inv44() -> None:
    memory, fake_redis = _make_memory("redis", MutableClock(T0))
    for i in range(8):
        assert memory.save("t-1", [ChatMessage("human", f"m{i}")]) is True

    assert len(fake_redis.raw_list(f"{KEY}:messages:t-1")) == 3


@pytest.mark.parametrize("backend", BACKENDS)
def test_estado_a1_ida_e_volta_com_ttl(backend: str) -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    state = ConversationState(pending_question_id="cc-001")

    assert memory.set_state("t-1", state) is True
    assert memory.get_state("t-1") == (True, state)
    assert memory.load("t-1").state == state

    clock.advance(seconds=3_601)
    assert memory.get_state("t-1") == (True, ConversationState())


@pytest.mark.parametrize("backend", BACKENDS)
def test_estado_com_simulado_ativo_vive_tanto_quanto_o_rascunho(backend: str) -> None:
    """Achado 7: senão `submit_mock_exam` some da lista com o rascunho vivo; o dono acompanha."""
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    state = ConversationState(active_mock_exam_id="m-d")
    draft = MockExamDraft(user_id="u-1", mock_exam_id="m-d", kind="domain")
    assert memory.bind_thread_owner("t-1", "u-1") == "bound"
    assert memory.set_state("t-1", state) is True
    assert memory.save_mock_draft(draft) is True

    clock.advance(days=6)
    assert memory.get_state("t-1") == (True, state)
    assert memory.verify_thread_owner("t-1", "u-1") == "ok"

    # resposta no 6º dia renova o rascunho; o `save` do mesmo turno renova estado e dono
    assert memory.save_answer(draft, "cc-001", ("A",)) is True
    assert memory.save("t-1", [ChatMessage("human", "A")]) is True
    clock.advance(days=6)
    assert memory.load_mock_draft("u-1", "m-d")[1] is not None
    assert memory.get_state("t-1") == (True, state)
    assert memory.verify_thread_owner("t-1", "u-1") == "ok"


@pytest.mark.parametrize("backend", BACKENDS)
def test_bind_e_save_nao_encurtam_ttl_longo_do_simulado(backend: str) -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    assert memory.bind_thread_owner("t-1", "u-1") == "bound"
    assert memory.set_state("t-1", ConversationState(active_mock_exam_id="m-d")) is True

    # o bind vem depois do save: um `save` posterior mascararia um bind que encurta o TTL
    assert memory.save("t-1", [ChatMessage("human", "oi")]) is True
    assert memory.bind_thread_owner("t-1", "u-1") == "ok"
    clock.advance(days=6)

    assert memory.verify_thread_owner("t-1", "u-1") == "ok"
    assert memory.get_state("t-1")[1].active_mock_exam_id == "m-d"


@pytest.mark.parametrize("backend", BACKENDS)
def test_save_answer_nao_perde_resposta_anterior(backend: str) -> None:
    """Achado 6: duas leituras seguidas de duas gravações mantêm as duas respostas."""
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    assert memory.save_mock_draft(_full_draft(clock)) is True
    _, first = memory.load_mock_draft("u-1", "m-1")
    _, second = memory.load_mock_draft("u-1", "m-1")

    assert memory.save_answer(first, "q1", ("A",)) is True
    assert memory.save_answer(second, "q2", ("B", "C")) is True

    _, loaded = memory.load_mock_draft("u-1", "m-1")
    assert loaded.answers == {"q1": ("A",), "q2": ("B", "C")}
    assert loaded.deadline_at == first.deadline_at

    assert memory.save_answer(loaded, "q1", ("D",)) is True
    assert memory.load_mock_draft("u-1", "m-1")[1].answers["q1"] == ("D",)
    assert memory.save_answer(loaded, "  ", ("A",)) is False


def test_save_answer_grava_so_o_campo_da_questao() -> None:
    clock = MutableClock(T0)
    memory, fake_redis = _make_memory("redis", clock)
    assert memory.save_answer(_full_draft(clock, q0="Z"), "q1", ("A",)) is True

    pipe = fake_redis.executed[-1]
    fields = next(kwargs["mapping"] for op, _, kwargs in pipe.ops if op == "hset")
    assert pipe.transaction is True
    assert [f for f in fields if f.startswith("answer:")] == ["answer:q1"]


@pytest.mark.parametrize("backend", BACKENDS)
def test_ttl_do_completo_segue_o_prazo(backend: str) -> None:
    """Achado 8: `deadline_at + 900 - agora`, também nas regravações."""
    clock = MutableClock(T0)
    memory, fake_redis = _make_memory(backend, clock)
    draft = _full_draft(clock, minutes=5)
    assert memory.save_mock_draft(draft) is True
    if fake_redis is not None:
        assert fake_redis.ttl_of(f"{KEY}:mock_draft:u-1:m-1") == 1_200

    clock.advance(seconds=1_000)
    assert memory.save_answer(draft, "q1", ("A",)) is True
    clock.advance(seconds=199)
    assert memory.load_mock_draft("u-1", "m-1")[1] is not None
    clock.advance(seconds=1)
    assert memory.load_mock_draft("u-1", "m-1") == (True, None)

    # passado o prazo + 15 min, a escrita é recusada (nada de chave sem prazo)
    assert memory.save_answer(draft, "q2", ("B",)) is False
    assert memory.save_mock_draft(draft) is False


def test_rascunho_completo_exige_prazo_com_fuso() -> None:
    with pytest.raises(ValueError):
        MockExamDraft(user_id="u", mock_exam_id="m", kind="full")
    with pytest.raises(ValueError):
        MockExamDraft(
            user_id="u", mock_exam_id="m", kind="full", deadline_at=datetime(2026, 12, 7, 15, 0)
        )


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "outro"},
        {"user_id": "intruso"},
        {"mock_exam_id": "m-outro"},
        {"deadline_at": "ontem"},
        {"deadline_at": ""},
        {"deadline_at": "2026-12-07T15:00:00"},
        {"answer:q1": "{nao-json"},
        {"answer:q1": '"A"'},
        {"answer:q1": "[1]"},
        {"answer:q1": "[" * 100_000},
    ],
)
def test_rascunho_corrompido_ou_de_outro_dono_e_indisponivel(
    fields: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    """Achado 5: não pode parecer "sem rascunho" (viraria envio em branco)."""
    clock = MutableClock(T0)
    memory, fake_redis = _make_memory("redis", clock)
    assert memory.save_mock_draft(_full_draft(clock, q1="A")) is True
    fake_redis.hset(f"{KEY}:mock_draft:u-1:m-1", mapping=fields)

    with caplog.at_level(logging.WARNING, logger="agent_api.short_memory"):
        assert memory.load_mock_draft("u-1", "m-1") == (False, None)

    assert [r.operation for r in caplog.records] == ["load_mock_draft"]


def _all_operations(memory: Any, clock: MutableClock) -> list[tuple[str, Any, Any]]:
    draft = _full_draft(clock)
    down = (False, ConversationState())
    return [
        ("load", lambda: memory.load("t").available, False),
        ("save", lambda: memory.save("t", [ChatMessage("human", "oi")]), False),
        ("bind", lambda: memory.bind_thread_owner("t", "u-1"), "unavailable"),
        ("verify", lambda: memory.verify_thread_owner("t", "u-1"), "unavailable"),
        ("get_state", lambda: memory.get_state("t"), down),
        ("set_state", lambda: memory.set_state("t", ConversationState()), False),
        ("save_mock_draft", lambda: memory.save_mock_draft(draft), False),
        ("save_answer", lambda: memory.save_answer(draft, "q1", ("A",)), False),
        ("load_mock_draft", lambda: memory.load_mock_draft("u-1", "m-1"), (False, None)),
        ("delete_mock_draft", lambda: memory.delete_mock_draft("u-1", "m-1"), False),
    ]


@pytest.mark.parametrize(
    "error",
    [
        RedisConnectionError("AUTH super-secret em redis.aws.internal"),
        RedisTimeoutError("super-secret"),
        OSError("super-secret"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "super-secret"),
        RecursionError("super-secret"),
    ],
    ids=lambda e: type(e).__name__,
)
def test_toda_operacao_falha_fechada_sem_vazar_a_mensagem_do_erro(
    error: BaseException, caplog: pytest.LogCaptureFixture
) -> None:
    clock = MutableClock(T0)
    memory, fake_redis = _make_memory("redis", clock)
    fake_redis.fail_with = error
    operations = _all_operations(memory, clock)

    with caplog.at_level(logging.DEBUG, logger="agent_api.short_memory"):
        for name, call, expected in operations:
            assert call() == expected, name

    formatter = JsonLogFormatter()
    text = " ".join(formatter.format(r) + str(r.__dict__) for r in caplog.records)
    assert len(caplog.records) == len(operations)
    assert "super-secret" not in text
    assert "redis.aws.internal" not in text


def test_fake_em_memoria_falha_fechado_em_toda_operacao() -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory("in_memory", clock)
    memory.available = False

    for name, call, expected in _all_operations(memory, clock):
        assert call() == expected, name

    memory.available = True
    assert memory.load("t").messages == ()
    assert memory.load_mock_draft("u-1", "m-1") == (True, None)


def test_json_aninhado_demais_vira_indisponivel() -> None:
    """Achado 4: `RecursionError` do parser não pode escapar do adaptador."""
    memory, fake_redis = _make_memory("redis", MutableClock(T0))
    bomb = "[" * 100_000
    fake_redis.rpush(f"{KEY}:messages:t", bomb)
    assert memory.load("t").available is False

    fake_redis.delete(f"{KEY}:messages:t")
    fake_redis.set(f"{KEY}:state:t", bomb)
    assert memory.load("t").available is False
    assert memory.get_state("t") == (False, ConversationState())
    assert memory.save("t", [ChatMessage("human", "oi")]) is False


def test_cliente_real_tem_timeout_curto_e_sem_retry() -> None:
    """DS-03: sem `socket_timeout` o chat travaria com o Redis pendurado."""
    memory = RedisShortMemory(Settings(REDIS_SOCKET_TIMEOUT_SECONDS=0.7))
    kwargs = memory._client.connection_pool.connection_kwargs

    assert kwargs["socket_timeout"] == 0.7
    assert kwargs["socket_connect_timeout"] == 0.7
    assert kwargs["retry_on_timeout"] is False
    assert kwargs["decode_responses"] is True


def test_limite_de_mensagem_p04_e_limite_separado_da_ia() -> None:
    settings = Settings()
    assert settings.max_message_chars == 2_000
    assert settings.max_ai_message_chars == 4_000

    kept = trim_messages(
        [ChatMessage("human", "h" * 5_000), ChatMessage("ai", "a" * 5_000)], window=10
    )
    assert [len(m.content) for m in kept] == [2_000, 4_000]


@pytest.mark.parametrize("backend", BACKENDS)
def test_save_aplica_o_limite_de_cada_papel(backend: str) -> None:
    memory, _ = _make_memory(backend, MutableClock(T0))
    assert memory.save("t", [ChatMessage("human", "h" * 500), ChatMessage("ai", "a" * 500)])

    assert [len(m.content) for m in memory.load("t").messages] == [120, 200]


def test_url_invalida_nao_vaza_a_senha(monkeypatch: pytest.MonkeyPatch) -> None:
    """Achado 9 (RNF-03)."""
    monkeypatch.setenv("REDIS_URL", "http://user:super-secret@redis.aws.internal:6379/0")
    with pytest.raises(ValidationError) as info:
        Settings()

    assert "super-secret" not in str(info.value)
    assert "super-secret" not in repr(info.value)


# --- Índice de prazos do simulado completo (ADR-0014, #34) ---


def _due_draft(user_id: str, deadline: datetime, mock_exam_id: str = "m-1") -> MockExamDraft:
    return MockExamDraft(
        user_id=user_id,
        mock_exam_id=mock_exam_id,
        kind="full",
        deadline_at=deadline,
        answers={"q-1": ("A",)},
    )


@pytest.mark.parametrize("backend", BACKENDS)
def test_lista_so_completos_vencidos_e_respeita_desagendamento(backend: str) -> None:
    clock = MutableClock(T0)
    memory, _ = _make_memory(backend, clock)
    due = T0 + timedelta(minutes=10)
    assert memory.save_mock_draft(_due_draft("vencido", due))
    assert memory.save_mock_draft(_due_draft("no-prazo", due + timedelta(minutes=1)))
    assert memory.save_mock_draft(
        MockExamDraft(user_id="dominio", mock_exam_id="m-1", kind="domain")
    )

    def listed(at: datetime) -> list[str]:
        available, drafts = memory.list_expired_full_mock_drafts(at)
        assert available
        return sorted(d.user_id for d in drafts)

    assert listed(due - timedelta(seconds=1)) == []
    assert listed(due) == ["vencido"]
    assert memory.unschedule_mock_draft("vencido", "m-1")
    assert listed(due) == []
    assert memory.load_mock_draft("vencido", "m-1")[1] is not None
    assert memory.delete_mock_draft("no-prazo", "m-1")
    assert listed(due + timedelta(minutes=2)) == []


def test_indice_do_redis_so_tem_completos_e_esvazia_ao_apagar() -> None:
    memory, fake = _make_memory("redis", MutableClock(T0))
    assert fake is not None
    memory.save_mock_draft(MockExamDraft(user_id="d", mock_exam_id="m-1", kind="domain"))
    memory.save_mock_draft(_due_draft("f", T0 + timedelta(minutes=10)))
    index = fake.zsets[f"{KEY}:mock_draft_deadlines"]
    assert list(index) == ["f\nm-1"]
    memory.delete_mock_draft("f", "m-1")
    assert index == {}


@pytest.mark.parametrize("corruption", ["json", "wrongtype"])
def test_rascunho_corrompido_nao_bloqueia_os_demais(corruption: str) -> None:
    clock = MutableClock(T0)
    memory, fake = _make_memory("redis", clock)
    assert fake is not None
    due = T0 + timedelta(minutes=10)
    memory.save_mock_draft(_due_draft("ruim", due))
    memory.save_mock_draft(_due_draft("bom", due + timedelta(seconds=1)))
    key = f"{KEY}:mock_draft:ruim:m-1"
    if corruption == "json":
        fake.hset(key, {"answer:q-1": "{"})
    else:
        fake.delete(key)
        fake.set(key, "texto")
    available, drafts = memory.list_expired_full_mock_drafts(due + timedelta(minutes=1))
    assert available and [d.user_id for d in drafts] == ["bom"]


def test_listagem_com_redis_fora_e_indisponivel_e_membro_orfao_sai_do_indice() -> None:
    clock = MutableClock(T0)
    memory, fake = _make_memory("redis", clock)
    assert fake is not None
    memory.save_mock_draft(_due_draft("f", T0 + timedelta(minutes=10)))
    clock.advance(minutes=60)
    assert memory.list_expired_full_mock_drafts(clock.now()) == (True, [])
    assert fake.zsets[f"{KEY}:mock_draft_deadlines"] == {}
    fake.fail_with = RedisConnectionError()
    assert memory.list_expired_full_mock_drafts(clock.now()) == (False, [])
