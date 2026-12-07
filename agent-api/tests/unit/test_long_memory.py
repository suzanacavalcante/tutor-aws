"""Testes unitários sem rede da memória longa (Mem0 + pgvector, degradação graciosa, #30).

Cobre RF-18, RNF-08, RNF-11, RNF-30, D-21, D-46, FN-02 e INV-45 sobre `InMemoryLongMemory`
e `Mem0LongMemory` (com cliente Mem0 simulado e sem acesso a rede nem download de modelo).
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.domain.long_memory import (
    CUSTOM_FACT_EXTRACTION_PROMPT,
    contains_question_or_answer_key,
    filter_messages_for_long_memory,
)
from app.domain.memory import ChatMessage
from app.infrastructure.in_memory_long_memory import InMemoryLongMemory
from app.infrastructure.mem0_long_memory import Mem0LongMemory, build_mem0_config


class _FakeMem0Client:
    """Simulador mínimo da API verificada de `mem0ai==2.2.1`."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.last_prompt: str | None = None
        self.fail_with: Exception | None = None

    def _maybe_fail(self) -> None:
        if self.fail_with is not None:
            raise self.fail_with

    def add(
        self,
        messages: list[dict[str, str]],
        *,
        user_id: str | None = None,
        prompt: str | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        self._maybe_fail()
        self.last_prompt = prompt
        added: list[dict[str, Any]] = []
        for msg in messages:
            if msg["role"] == "user":
                rec = {"id": str(uuid4()), "user_id": user_id, "memory": msg["content"]}
                self.records.append(rec)
                added.append(rec)
        return {"results": added}

    def search(
        self,
        query: str,
        *,
        top_k: int = 20,
        filters: dict[str, Any] | None = None,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        self._maybe_fail()
        uid = (filters or {}).get("user_id")
        matched = [r for r in self.records if r["user_id"] == uid]
        return {"results": matched[:top_k]}

    def get_all(
        self,
        *,
        filters: dict[str, Any] | None = None,
        top_k: int = 20,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        self._maybe_fail()
        uid = (filters or {}).get("user_id")
        return {"results": [r for r in self.records if r["user_id"] == uid][:top_k]}

    def delete(self, memory_id: str) -> None:
        self._maybe_fail()
        self.records = [r for r in self.records if r["id"] != memory_id]

    def delete_all(self, *, user_id: str | None = None) -> None:
        self._maybe_fail()
        self.records = [r for r in self.records if r["user_id"] != user_id]


def _make_settings() -> Settings:
    return Settings(
        MEMORY_DATABASE_URL="postgresql://memory_app:segredo-super-oculto@postgres:5432/memory",
        MEMORY_EMBEDDER_MODEL="BAAI/bge-small-en-v1.5",
        MEMORY_EMBEDDING_DIMS=384,
        MEMORY_LLM_PROVIDER="ollama",
        MEMORY_LLM_MODEL="qwen2.5:7b",
        OLLAMA_BASE_URL="http://ollama:11434",
    )


def test_build_mem0_config_usa_banco_memory_pgvector_fastembed_384_e_ollama() -> None:
    cfg = build_mem0_config(_make_settings())
    assert cfg["vector_store"]["provider"] == "pgvector"
    assert cfg["vector_store"]["config"]["dbname"] == "memory"
    assert cfg["vector_store"]["config"]["user"] == "memory_app"
    assert cfg["vector_store"]["config"]["embedding_model_dims"] == 384
    assert cfg["embedder"]["provider"] == "fastembed"
    assert cfg["embedder"]["config"]["model"] == "BAAI/bge-small-en-v1.5"
    assert cfg["embedder"]["config"]["embedding_dims"] == 384
    assert cfg["llm"]["provider"] == "ollama"
    assert cfg["llm"]["config"]["ollama_base_url"] == "http://ollama:11434"
    assert cfg["custom_fact_extraction_prompt"] == CUSTOM_FACT_EXTRACTION_PROMPT

    with pytest.raises(ValidationError):
        Settings(MEMORY_DATABASE_URL="mysql://user:pass@host/memory")


def test_filtro_anti_gabarito_descarta_questoes_e_preserva_fatos_do_aluno() -> None:
    assert contains_question_or_answer_key("Gabarito: B — Amazon S3") is True
    assert (
        contains_question_or_answer_key(
            "Which service stores objects?\nA) S3\nB) EBS\nC) EFS\nD) EC2"
        )
        is True
    )
    assert contains_question_or_answer_key("Sempre confundo S3 com EBS.") is False

    filtered = filter_messages_for_long_memory(
        [
            ChatMessage("human", "Sempre confundo S3 com EBS e minha prova é dia 20."),
            ChatMessage("ai", "A) S3\nB) EBS\nC) EFS\nD) EC2"),
            ChatMessage("ai", "Gabarito: A (correct_keys=['A'])"),
            ChatMessage("human", "   "),
        ]
    )
    assert filtered == [
        {"role": "user", "content": "Sempre confundo S3 com EBS e minha prova é dia 20."}
    ]


@pytest.mark.parametrize("backend", ["in_memory", "mem0"])
def test_recall_remember_isolamento_por_user_id_e_manutencao_d46_rnf30(backend: str) -> None:
    """INV-45/D-46/RNF-30: isolamento por `user_id`, `list_memories`, `delete` e `delete_all`."""
    if backend == "in_memory":
        memory: Any = InMemoryLongMemory()
    else:
        fake = _FakeMem0Client()
        memory = Mem0LongMemory(_make_settings(), mem0_client=fake)

    assert (
        memory.remember(
            "u-alice",
            [
                ChatMessage("human", "Confundo S3 com EBS."),
                ChatMessage("human", "Minha prova é dia 20."),
                ChatMessage("ai", "Gabarito: A — não deve virar fato."),
            ],
        )
        is True
    )
    assert memory.remember("u-bob", [ChatMessage("human", "Prefiro exemplos de IAM.")]) is True

    # Isolamento por user_id (INV-45): Alice não vê fatos do Bob e vice-versa
    alice_facts = memory.recall("u-alice", "S3 EBS")
    bob_facts = memory.recall("u-bob", "IAM")
    assert any("S3 com EBS" in f for f in alice_facts)
    assert all("IAM" not in f for f in alice_facts)
    assert all("Gabarito" not in f for f in alice_facts)
    assert bob_facts == ["Prefiro exemplos de IAM."]

    # Manutenção D-46: listar e apagar um fato contaminado específico
    listed = memory.list_memories("u-alice")
    assert len(listed) == 2
    target_id = listed[0]["id"]
    assert memory.delete_memory(target_id) is True
    assert len(memory.list_memories("u-alice")) == 1

    # Exclusão RNF-30: delete_all apaga só o aluno alvo
    assert memory.delete_all_memories("u-alice") is True
    assert memory.list_memories("u-alice") == []
    assert len(memory.list_memories("u-bob")) == 1


def test_inicializacao_preguicosa_e_degradacao_graciosa_sem_vazar_credenciais(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """RNF-08 / RNF-11 / RNF-03: falha no download/init/rede não quebra startup nem `/chat`."""
    factory_calls = 0

    def _failing_factory(_cfg: dict[str, Any]) -> Any:
        nonlocal factory_calls
        factory_calls += 1
        raise RuntimeError("falha simulada ao baixar BAAI/bge-small-en-v1.5")

    # Construtor NÃO inicializa nem baixa modelo (lazy init)
    memory = Mem0LongMemory(_make_settings(), client_factory=_failing_factory)
    assert factory_calls == 0

    with caplog.at_level(logging.WARNING, logger="agent_api.long_memory"):
        assert memory.recall("u-1", "S3") == []
        assert memory.remember("u-1", [ChatMessage("human", "Confundo S3 com EBS.")]) is False
        assert memory.list_memories("u-1") == []
        assert memory.delete_memory("m-1") is False
        assert memory.delete_all_memories("u-1") is False

    # Tentou inicializar apenas uma vez e degradou sem exceção
    assert factory_calls == 1

    # Falha em runtime após inicializado também degrada graciosamente
    fake = _FakeMem0Client()
    fake.fail_with = TimeoutError("pgvector timeout")
    mem_runtime = Mem0LongMemory(_make_settings(), mem0_client=fake)
    with caplog.at_level(logging.WARNING, logger="agent_api.long_memory"):
        assert mem_runtime.recall("u-1", "S3") == []
        assert mem_runtime.remember("u-1", [ChatMessage("human", "Gosto de analogias.")]) is False

    log_text = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert "segredo-super-oculto" not in log_text
    assert "memory_app" not in log_text
