"""Testes sem rede da memória longa (Mem0 + pgvector, degradação graciosa, #30).

Cobre RF-18, RNF-08, RNF-11, RNF-30, D-21, D-46, FN-02 e INV-45. O cliente simulado é um
`create_autospec(mem0.Memory)`: assinatura diferente da versão fixada faz o teste falhar.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import create_autospec
from uuid import uuid4

import mem0
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.domain.long_memory import (
    CUSTOM_FACT_EXTRACTION_PROMPT,
    contains_question_or_answer_key,
    filter_messages_for_long_memory,
    is_valid_user_id,
)
from app.domain.memory import ChatMessage
from app.infrastructure.in_memory_long_memory import InMemoryLongMemory
from app.infrastructure.mem0_long_memory import (
    Mem0LongMemory,
    build_mem0_config,
    create_mem0_client,
)

DB_URL = "postgresql://memory_app:p%40ss%23w@127.0.0.1:1/memory?sslmode=require"
HUMAN = [ChatMessage("human", "Confundo S3 com EBS.")]


def _make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "MEMORY_DATABASE_URL": DB_URL,
        "OLLAMA_BASE_URL": "http://ollama:11434",
    }
    values.update(overrides)
    return Settings(**values)


def _stateful_client() -> Any:
    """Autospec de `mem0.Memory` com estado mínimo para exercitar o contrato da porta."""
    records: list[dict[str, Any]] = []
    client = create_autospec(mem0.Memory, instance=True)

    def add(messages: list[dict[str, str]], *, user_id: str, **_: Any) -> dict[str, Any]:
        records.extend(
            {"id": str(uuid4()), "user_id": user_id, "memory": m["content"]} for m in messages
        )
        return {"results": []}

    def listing(filters: dict[str, Any], top_k: int) -> dict[str, Any]:
        return {"results": [r for r in records if r["user_id"] == filters["user_id"]][:top_k]}

    def delete(memory_id: str) -> None:
        records[:] = [r for r in records if r["id"] != memory_id]

    def delete_all(user_id: str) -> None:
        records[:] = [r for r in records if r["user_id"] != user_id]

    client.add.side_effect = add
    client.search.side_effect = lambda query, *, top_k, filters: listing(filters, top_k)
    client.get_all.side_effect = lambda *, filters, top_k: listing(filters, top_k)
    client.delete.side_effect = delete
    client.delete_all.side_effect = delete_all
    return client


def _all_operations(memory: Any, user_id: str = "u-1") -> list[Any]:
    return [
        memory.recall(user_id, "S3"),
        memory.remember(user_id, HUMAN),
        memory.list_memories(user_id),
        memory.delete_memory("m-1"),
        memory.delete_all_memories(user_id),
    ]


_DEGRADED = [[], False, None, False, False]


# --- configuração e dependências reais ------------------------------------------------------


def test_config_usa_connection_string_direta_history_em_memoria_e_chaves_do_mem0() -> None:
    cfg = build_mem0_config(_make_settings())
    store = cfg["vector_store"]["config"]

    assert cfg["vector_store"]["provider"] == "pgvector"
    assert store["connection_string"] == DB_URL
    assert not {"user", "password", "host", "port", "dbname"} & set(store)
    assert store["embedding_model_dims"] == 384
    assert cfg["embedder"] == {
        "provider": "fastembed",
        "config": {"model": "BAAI/bge-small-en-v1.5", "embedding_dims": 384},
    }
    assert cfg["llm"]["provider"] == "ollama"
    assert cfg["llm"]["config"]["ollama_base_url"] == "http://ollama:11434"
    assert cfg["history_db_path"] == ":memory:"
    assert cfg["custom_instructions"] == CUSTOM_FACT_EXTRACTION_PROMPT
    assert "custom_fact_extraction_prompt" not in cfg

    with pytest.raises(ValidationError):
        Settings(MEMORY_DATABASE_URL="mysql://user:pass@host/memory")


def test_smoke_from_config_real_carrega_os_tres_provedores(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem `fastembed`, `psycopg[pool]` ou `ollama` instalados, este teste falha.

    Só o download do modelo é substituído; o pool aponta para uma porta fechada.
    """
    import mem0.embeddings.fastembed as fastembed_provider

    class _NoDownload:
        embedding_size = 384

        def __init__(self, model_name: str) -> None:
            self.model_name = model_name

    monkeypatch.setattr(fastembed_provider, "TextEmbedding", _NoDownload)

    client = create_mem0_client(build_mem0_config(_make_settings()), llm_timeout_seconds=7)
    try:
        assert type(client.embedding_model).__name__ == "FastEmbedEmbedding"
        assert type(client.vector_store).__name__ == "PGVector"
        assert type(client.llm).__name__ == "OllamaLLM"
        assert client.vector_store.connection_pool.conninfo == DB_URL
        assert client.custom_instructions == CUSTOM_FACT_EXTRACTION_PROMPT
        assert client.db.db_path == ":memory:"
        assert client.llm.client._client.timeout.read == 7
    finally:
        client.vector_store.connection_pool.close()
        client.close()


def test_telemetria_e_forcada_para_false_antes_do_import_do_mem0() -> None:
    code = (
        "import app.infrastructure.mem0_long_memory\n"
        "from mem0.memory import telemetry\n"
        "print(telemetry.MEM0_TELEMETRY)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, "MEM0_TELEMETRY": "True"},
        capture_output=True,
        text=True,
        timeout=120,
        check=True,
    )
    assert result.stdout.strip().splitlines()[-1] == "False"


@pytest.mark.parametrize(
    "name", ["mem0.memory.main", "mem0.vector_stores.pgvector", "psycopg.pool"]
)
def test_loggers_de_terceiros_ficam_silenciados(
    name: str, caplog: pytest.LogCaptureFixture
) -> None:
    logging.getLogger(name).critical("texto do aluno e senha")
    assert "texto do aluno" not in caplog.text


# --- filtro anti-gabarito (FN-02) -----------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Which service stores objects?\nA) S3\nB) EBS\nC) EFS\nD) EC2",
        "(A) S3\n(B) EBS",
        "**A)** S3\n**B)** EBS",
        "- A) S3\n- B) EBS",
        "A - S3\nB - EBS",
        "A: S3\nB: EBS",
        "A. S3\nB. EBS",
        "Escolha: (A) S3 (B) EBS (C) EFS",
        '{"text": "Which?", "options": {"A": "S3", "B": "EBS"}}',
        "correct_keys=['A']",
        '{"correctKeys": ["B"]}',
        "why_wrong: EBS é bloco",
        "whyWrong",
        "Gabarito: B — Amazon S3",
        "**Gabarito:** B",
        "O gabarito é B",
        "o gabarito e a letra C.",
        "Resposta: B",
        "Resposta: A.",
        "Correct answer: B",
        "The answer is B",
        "The answer is A.",
        "Marque a letra B",
        "A resposta correta é a alternativa C",
        "a resposta correta e S3",
        "ＧＡＢＡＲＩＴＯ： Ｂ",
        "A alternativa correta é a B",
        "A alternativa certa: C",
        "A opção correta é D",
        "a correta é a B",
        "The correct option is B",
        "as respostas corretas são B e D",
        "Gabarito: 1-B, 2-C",
        "As alternativas corretas são A e C.",
        "The correct options are B and D",
        "Gabarito: 1) A, 2) C",
    ],
)
def test_filtro_detecta_questao_ou_gabarito(text: str) -> None:
    assert contains_question_or_answer_key(text)


@pytest.mark.parametrize(
    "text",
    [
        "Sempre confundo S3 com EBS.",
        "Minha prova é dia 20.",
        "The answer is a bit unclear to me.",
        "Quero tentar sem ver o gabarito: me dê dicas.",
        "Não achei a resposta: e agora?",
        "Outra opção é estudar de manhã.",
        "Tenho um plano A e um plano B.",
        "Prefiro exemplos: a teoria cansa.",
        "A opção certa é estudar de manhã.",
        "A forma correta é a que explica o porquê.",
        "Quais são as respostas corretas e como estudo isso?",
        "As alternativas corretas são difíceis de achar.",
        "Estou certa de que é difícil.",
        "Gabarito: 1 dica por questão já ajuda.",
    ],
)
def test_filtro_nao_descarta_fala_comum(text: str) -> None:
    assert not contains_question_or_answer_key(text)


def test_so_mensagens_humanas_seguem_para_o_mem0_com_prompt() -> None:
    client = create_autospec(mem0.Memory, instance=True)
    memory = Mem0LongMemory(_make_settings(), mem0_client=client)
    messages = [
        ChatMessage("human", "  Sempre confundo S3 com EBS.  "),
        ChatMessage("ai", "O S3 guarda objetos; o EBS, blocos."),
        ChatMessage("human", "Gabarito: B"),
        ChatMessage("human", "   "),
    ]

    assert memory.remember("u-1", messages) is True

    client.add.assert_called_once_with(
        [{"role": "user", "content": "Sempre confundo S3 com EBS."}],
        user_id="u-1",
        prompt=CUSTOM_FACT_EXTRACTION_PROMPT,
    )
    assert filter_messages_for_long_memory([ChatMessage("ai", "Olá")]) == []


def test_recall_filtra_a_saida_e_respeita_o_teto_configurado() -> None:
    client = create_autospec(mem0.Memory, instance=True)
    client.search.return_value = {
        "results": [{"memory": "Gabarito: B"}] + [{"memory": f"fato {i}"} for i in range(10)]
    }
    memory = Mem0LongMemory(_make_settings(LONG_MEMORY_RECALL_LIMIT=3), mem0_client=client)

    assert memory.recall("u-1", "S3", limit=50) == ["fato 0", "fato 1", "fato 2"]
    client.search.assert_called_once_with("S3", top_k=3, filters={"user_id": "u-1"})


# --- isolamento por aluno (INV-45) ----------------------------------------------------------


@pytest.mark.parametrize("user_id", ["*", "", " ", "a b", "u-1\n", "x" * 129, "u:1", "-u"])
def test_user_id_invalido_nao_chega_ao_mem0(user_id: str) -> None:
    client = create_autospec(mem0.Memory, instance=True)
    memory = Mem0LongMemory(_make_settings(), mem0_client=client)

    assert not is_valid_user_id(user_id)
    for target in (memory, InMemoryLongMemory()):
        assert target.recall(user_id, "S3") == []
        assert target.remember(user_id, HUMAN) is False
        assert target.list_memories(user_id) is None
        assert target.delete_all_memories(user_id) is False
    assert client.method_calls == []


def test_user_id_uuid_e_aceito() -> None:
    assert is_valid_user_id(str(uuid4()))


@pytest.mark.parametrize("backend", ["in_memory", "mem0"])
def test_contrato_isolamento_manutencao_d46_e_exclusao_rnf30(backend: str) -> None:
    memory: Any = (
        InMemoryLongMemory()
        if backend == "in_memory"
        else Mem0LongMemory(_make_settings(), mem0_client=_stateful_client())
    )
    messages = [
        ChatMessage("human", "Confundo S3 com EBS."),
        ChatMessage("human", "Minha prova é dia 20."),
        ChatMessage("ai", "Anotado."),
    ]

    assert memory.remember("u-alice", messages) is True
    assert memory.remember("u-bob", [ChatMessage("human", "Prefiro exemplos de IAM.")]) is True
    assert any("S3 com EBS" in f for f in memory.recall("u-alice", "S3 EBS"))
    assert memory.recall("u-bob", "IAM") == ["Prefiro exemplos de IAM."]

    listed = memory.list_memories("u-alice")
    assert len(listed) == 2
    assert memory.delete_memory(listed[0]["id"]) is True
    assert len(memory.list_memories("u-alice")) == 1
    assert memory.delete_all_memories("u-alice") is True
    assert memory.list_memories("u-alice") == []
    assert len(memory.list_memories("u-bob")) == 1


def test_list_memories_pede_todos_os_fatos() -> None:
    client = create_autospec(mem0.Memory, instance=True)
    client.get_all.return_value = {"results": []}
    Mem0LongMemory(_make_settings(), mem0_client=client).list_memories("u-1")
    client.get_all.assert_called_once_with(filters={"user_id": "u-1"}, top_k=10_000)


@pytest.mark.parametrize("backend", ["in_memory", "mem0"])
def test_list_memories_distingue_vazio_confirmado_de_nao_confirmado(backend: str) -> None:
    """RNF-30: a exclusão é conferida pela lista; falha não pode parecer "apagado"."""
    if backend == "in_memory":
        memory: Any = InMemoryLongMemory()
        assert memory.list_memories("u-1") == []
        memory.available = False
    else:
        client = create_autospec(mem0.Memory, instance=True)
        client.get_all.return_value = {"results": []}
        memory = Mem0LongMemory(_make_settings(), mem0_client=client)
        assert memory.list_memories("u-1") == []
        client.get_all.side_effect = RuntimeError("banco fora")

    assert memory.delete_all_memories("u-1") is (backend == "mem0")
    assert memory.list_memories("u-1") is None


def test_list_memories_com_resposta_inesperada_nao_confirma_vazio() -> None:
    client = create_autospec(mem0.Memory, instance=True)
    client.get_all.return_value = {"erro": "formato novo"}
    memory = Mem0LongMemory(_make_settings(), mem0_client=client)
    assert memory.list_memories("u-1") is None


def test_list_memories_sem_url_do_banco_nao_confirma_vazio() -> None:
    memory = Mem0LongMemory(Settings(MEMORY_DATABASE_URL=None))
    assert memory.list_memories("u-1") is None


# --- degradação graciosa (RNF-08, RNF-11, RNF-03) -------------------------------------------


def test_memoria_desligada_nao_inicializa_nem_chama_o_cliente() -> None:
    client = create_autospec(mem0.Memory, instance=True)
    memory = Mem0LongMemory(_make_settings(LONG_MEMORY_ENABLED=False), mem0_client=client)

    assert _all_operations(memory) == _DEGRADED
    assert client.method_calls == []


def test_falha_de_cada_operacao_degrada_sem_registrar_a_mensagem_da_excecao(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = create_autospec(mem0.Memory, instance=True)
    error = RuntimeError(f"falhou em {DB_URL} com texto do aluno")
    for name in ("search", "add", "get_all", "delete", "delete_all"):
        getattr(client, name).side_effect = error
    memory = Mem0LongMemory(_make_settings(), mem0_client=client)

    with caplog.at_level(logging.WARNING, logger="agent_api.long_memory"):
        assert _all_operations(memory) == _DEGRADED

    assert [r.operation for r in caplog.records] == [
        "recall",
        "remember",
        "list_memories",
        "delete_memory",
        "delete_all_memories",
    ]
    assert {r.error_type for r in caplog.records} == {"RuntimeError"}
    log_text = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "memory_app" not in log_text
    assert "texto do aluno" not in log_text


def test_init_preguicoso_tenta_de_novo_so_depois_do_intervalo() -> None:
    now = [100.0]
    attempts: list[float] = []
    client = _stateful_client()

    def factory(_config: dict[str, Any]) -> Any:
        attempts.append(now[0])
        if len(attempts) == 1:
            raise RuntimeError("falha transitória ao baixar o modelo")
        return client

    memory = Mem0LongMemory(
        _make_settings(LONG_MEMORY_INIT_RETRY_SECONDS=30),
        client_factory=factory,
        monotonic=lambda: now[0],
    )
    assert attempts == []

    assert memory.remember("u-1", HUMAN) is False
    now[0] += 29
    assert memory.remember("u-1", HUMAN) is False
    assert attempts == [100.0]

    now[0] += 1
    assert memory.remember("u-1", HUMAN) is True
    assert attempts == [100.0, 130.0]


def test_chamada_concorrente_espera_o_init_em_andamento() -> None:
    release = threading.Event()
    started = threading.Event()
    builds: list[int] = []
    client = create_autospec(mem0.Memory, instance=True)
    client.search.return_value = {"results": [{"memory": "fato"}]}

    def factory(_config: dict[str, Any]) -> Any:
        builds.append(1)
        started.set()
        release.wait(5)
        return client

    memory = Mem0LongMemory(_make_settings(LONG_MEMORY_TIMEOUT_SECONDS=5), client_factory=factory)
    results: list[list[str]] = []
    threads = [
        threading.Thread(target=lambda: results.append(memory.recall("u-1", "S3")))
        for _ in range(2)
    ]
    threads[0].start()
    assert started.wait(5)
    threads[1].start()
    time.sleep(0.05)
    release.set()
    for thread in threads:
        thread.join(5)

    assert results == [["fato"], ["fato"]]
    assert builds == [1]


@pytest.mark.parametrize(
    ("method", "call", "degraded", "max_in_flight"),
    [
        ("search", lambda m: m.recall("u-1", "S3"), [], 4),
        ("get_all", lambda m: m.list_memories("u-1"), None, 4),
        ("add", lambda m: m.remember("u-1", HUMAN), False, 2),
        ("delete", lambda m: m.delete_memory("m-1"), False, 2),
        ("delete_all", lambda m: m.delete_all_memories("u-1"), False, 2),
    ],
)
def test_operacao_pendurada_respeita_o_prazo_e_nao_acumula_threads(
    method: str, call: Any, degraded: Any, max_in_flight: int
) -> None:
    release = threading.Event()
    client = create_autospec(mem0.Memory, instance=True)
    operation = getattr(client, method)
    operation.side_effect = lambda *_a, **_k: release.wait(10)
    memory = Mem0LongMemory(
        _make_settings(LONG_MEMORY_TIMEOUT_SECONDS=0.05, LONG_MEMORY_WRITE_TIMEOUT_SECONDS=0.05),
        mem0_client=client,
    )
    before = threading.active_count()
    started_at = time.monotonic()
    try:
        assert [call(memory) for _ in range(10)] == [degraded] * 10
        assert time.monotonic() - started_at < 3
        assert threading.active_count() - before <= max_in_flight
        assert operation.call_count == max_in_flight
    finally:
        release.set()

    limit = time.monotonic() + 5
    while threading.active_count() > before and time.monotonic() < limit:
        time.sleep(0.01)
    call(memory)
    assert operation.call_count == max_in_flight + 1


def test_falha_ao_criar_thread_degrada_e_devolve_a_vaga(monkeypatch: pytest.MonkeyPatch) -> None:
    client = create_autospec(mem0.Memory, instance=True)
    memory = Mem0LongMemory(_make_settings(), mem0_client=client)

    def refuse(_self: threading.Thread) -> None:
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as patched:
        patched.setattr(threading.Thread, "start", refuse)
        assert [memory.delete_memory("m-1") for _ in range(5)] == [False] * 5

    assert memory.delete_memory("m-1") is True


def test_init_pendurado_respeita_o_prazo() -> None:
    release = threading.Event()
    memory = Mem0LongMemory(
        _make_settings(LONG_MEMORY_TIMEOUT_SECONDS=0.05),
        client_factory=lambda _config: release.wait(10),
    )
    started_at = time.monotonic()
    try:
        assert [memory.recall("u-1", "S3") for _ in range(10)] == [[]] * 10
        assert time.monotonic() - started_at < 3
    finally:
        release.set()
