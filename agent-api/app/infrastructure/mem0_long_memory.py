"""Adaptador Mem0 OSS + pgvector da porta `LongMemory` (ADR-0004, RF-18, RNF-08, D-21, D-46).

Verificado contra `mem0ai==2.2.1`:
- `Memory.from_config(config_dict)`
- `add(messages, *, user_id=..., prompt=...)`
- `search(query, *, top_k=..., filters={"user_id": ...})`
- `get_all(*, filters={"user_id": ...}, top_k=...)`
- `delete(memory_id)` e `delete_all(user_id=...)`

Inicialização preguiçosa: nunca baixa modelo nem conecta no Postgres no startup; qualquer falha
gera log estruturado (sem credenciais/URL) e degrada graciosamente (`[]` / `False`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import unquote, urlparse

from app.config import Settings
from app.domain.long_memory import (
    CUSTOM_FACT_EXTRACTION_PROMPT,
    extract_fact_texts,
    filter_messages_for_long_memory,
)
from app.domain.memory import ChatMessage

logger = logging.getLogger("agent_api.long_memory")


def build_mem0_config(settings: Settings) -> dict[str, Any]:
    """Monta a configuração do Mem0 OSS usando apenas a credencial do banco `memory` (D-21)."""
    if not settings.memory_database_url:
        raise ValueError("MEMORY_DATABASE_URL não configurada para a memória longa.")

    parsed = urlparse(settings.memory_database_url)
    dbname = parsed.path.lstrip("/") or "memory"
    pgvector_config: dict[str, Any] = {
        "dbname": dbname,
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "host": parsed.hostname or "127.0.0.1",
        "port": parsed.port or 5432,
        "collection_name": settings.memory_collection_name,
        "embedding_model_dims": settings.memory_embedding_dims,
    }

    llm_config: dict[str, Any] = {"model": settings.memory_llm_model}
    if settings.memory_llm_provider == "ollama":
        llm_config["ollama_base_url"] = settings.ollama_base_url

    return {
        "vector_store": {
            "provider": "pgvector",
            "config": pgvector_config,
        },
        "embedder": {
            "provider": "fastembed",
            "config": {
                "model": settings.memory_embedder_model,
                "embedding_dims": settings.memory_embedding_dims,
            },
        },
        "llm": {
            "provider": settings.memory_llm_provider,
            "config": llm_config,
        },
        "custom_fact_extraction_prompt": CUSTOM_FACT_EXTRACTION_PROMPT,
    }


def _default_mem0_factory(config_dict: dict[str, Any]) -> Any:
    from mem0 import Memory

    return Memory.from_config(config_dict)


class Mem0LongMemory:
    """Adaptador `LongMemory` com inicialização preguiçosa e degradação graciosa (RNF-08)."""

    def __init__(
        self,
        settings: Settings,
        *,
        mem0_client: Any | None = None,
        client_factory: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self._settings = settings
        self._client: Any | None = mem0_client
        self._client_factory = client_factory or _default_mem0_factory
        self._init_attempted = mem0_client is not None

    def _log_failure(self, operation: str, exc: Exception) -> None:
        # Nunca registrar MEMORY_DATABASE_URL, senha ou conteúdo do aluno (RNF-03, RNF-30).
        logger.warning(
            "long_memory degraded",
            extra={"operation": operation, "error_type": type(exc).__name__},
        )

    def _get_client(self) -> Any | None:
        if not self._settings.long_memory_enabled:
            return None
        if self._client is not None:
            return self._client
        if self._init_attempted:
            return None
        self._init_attempted = True
        try:
            config_dict = build_mem0_config(self._settings)
            self._client = self._client_factory(config_dict)
            return self._client
        except Exception as exc:  # noqa: BLE001 - degradação graciosa obrigatória (RNF-08)
            self._log_failure("init", exc)
            return None

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]:
        if not user_id.strip() or not query.strip():
            return []
        client = self._get_client()
        if client is None:
            return []
        capped_limit = max(1, min(limit, self._settings.long_memory_recall_limit))
        try:
            raw = client.search(query, top_k=capped_limit, filters={"user_id": user_id})
        except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
            self._log_failure("recall", exc)
            return []
        return extract_fact_texts(raw, limit=capped_limit)

    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not user_id.strip():
            return False
        filtered = filter_messages_for_long_memory(messages)
        if not filtered:
            return True
        client = self._get_client()
        if client is None:
            return False
        try:
            client.add(filtered, user_id=user_id, prompt=CUSTOM_FACT_EXTRACTION_PROMPT)
            return True
        except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
            self._log_failure("remember", exc)
            return False

    def list_memories(self, user_id: str) -> list[dict[str, Any]]:
        """Lista fatos armazenados de `user_id` via `get_all` (manutenção D-46)."""
        if not user_id.strip():
            return []
        client = self._get_client()
        if client is None:
            return []
        try:
            raw = client.get_all(filters={"user_id": user_id})
        except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
            self._log_failure("list_memories", exc)
            return []
        if isinstance(raw, dict) and isinstance(raw.get("results"), list):
            return [dict(item) for item in raw["results"] if isinstance(item, dict)]
        if isinstance(raw, list):
            return [dict(item) for item in raw if isinstance(item, dict)]
        return []

    def delete_memory(self, memory_id: str) -> bool:
        """Remove um fato contaminado específico por `memory_id` (D-46, AM-08)."""
        if not memory_id.strip():
            return False
        client = self._get_client()
        if client is None:
            return False
        try:
            client.delete(memory_id)
            return True
        except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
            self._log_failure("delete_memory", exc)
            return False

    def delete_all_memories(self, user_id: str) -> bool:
        """Apaga toda a memória longa de um aluno (exclusão RNF-30, D-43, D-46)."""
        if not user_id.strip():
            return False
        client = self._get_client()
        if client is None:
            return False
        try:
            client.delete_all(user_id=user_id)
            return True
        except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
            self._log_failure("delete_all_memories", exc)
            return False
