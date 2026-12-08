"""Adaptador Mem0 OSS + pgvector da porta `LongMemory` (ADR-0004, RF-18, RNF-08, D-21, D-46).

Verificado contra `mem0ai==2.2.1`:
- `Memory.from_config(config_dict)`
- `add(messages, *, user_id=..., prompt=...)`
- `search(query, *, top_k=..., filters={"user_id": ...})`
- `get_all(*, filters={"user_id": ...}, top_k=...)`
- `delete(memory_id)` e `delete_all(user_id=...)`

Inicialização preguiçosa: nunca baixa modelo nem conecta no Postgres no startup. Toda operação
tem prazo; falha ou estouro gera log estruturado (sem mensagem da exceção) e `[]` / `False`
(`None` em `list_memories`).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable, Sequence
from contextvars import copy_context
from functools import partial
from typing import Any, TypeVar

from app.config import Settings
from app.domain.long_memory import (
    CUSTOM_FACT_EXTRACTION_PROMPT,
    extract_fact_texts,
    filter_messages_for_long_memory,
    is_valid_user_id,
)
from app.domain.memory import ChatMessage

# O mem0 lê esta variável no import (telemetria PostHog ligada por padrão): forçar antes (RNF-30)
os.environ["MEM0_TELEMETRY"] = "False"

# Esses loggers registram a mensagem da exceção e às vezes texto do aluno (RNF-03)
for _name in ("mem0", "psycopg", "psycopg.pool"):
    logging.getLogger(_name).setLevel(logging.CRITICAL + 1)

logger = logging.getLogger("agent_api.long_memory")

#: `get_all` do mem0 devolve só 20 por padrão; a manutenção precisa ver todos os fatos (D-46)
_LIST_ALL_TOP_K = 10_000
#: Teto de threads presas em chamadas penduradas; escritas lentas não esgotam as leituras
_MAX_READS_IN_FLIGHT = 4
_MAX_WRITES_IN_FLIGHT = 2

T = TypeVar("T")


def build_mem0_config(settings: Settings) -> dict[str, Any]:
    """Monta a configuração do Mem0 OSS usando apenas a credencial do banco `memory` (D-21)."""
    if not settings.memory_database_url:
        raise ValueError("MEMORY_DATABASE_URL não configurada para a memória longa.")

    # A URL vai inteira: remontá-la quebra senha com `%` e descarta `sslmode` (D-34)
    pgvector_config: dict[str, Any] = {
        "connection_string": settings.memory_database_url,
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
        "custom_instructions": CUSTOM_FACT_EXTRACTION_PROMPT,
        # o padrão `~/.mem0/history.db` guarda falas e fatos que `delete_all` não apaga (RNF-30)
        "history_db_path": ":memory:",
    }


def create_mem0_client(config_dict: dict[str, Any], *, llm_timeout_seconds: float) -> Any:
    from mem0 import Memory

    uses_ollama = config_dict["llm"]["provider"] == "ollama"
    client = Memory.from_config(config_dict)
    if uses_ollama:
        # o `OllamaConfig` do mem0 não expõe timeout; troca o cliente por um com prazo
        from ollama import Client

        client.llm.client = Client(
            host=client.llm.config.ollama_base_url, timeout=llm_timeout_seconds
        )
    return client


class Mem0LongMemory:
    """Adaptador `LongMemory` com inicialização preguiçosa e degradação graciosa (RNF-08).

    Cada chamada roda em thread daemon com prazo. `False` por prazo significa "não confirmado":
    a thread segue e a escrita ainda pode ser concluída.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        mem0_client: Any | None = None,
        client_factory: Callable[[dict[str, Any]], Any] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._settings = settings
        self._client: Any | None = mem0_client
        self._client_factory = client_factory or partial(
            create_mem0_client, llm_timeout_seconds=settings.long_memory_llm_timeout_seconds
        )
        self._monotonic = monotonic
        self._init_lock = threading.Lock()
        self._retry_at = float("-inf")
        self._read_slots = threading.BoundedSemaphore(_MAX_READS_IN_FLIGHT)
        self._write_slots = threading.BoundedSemaphore(_MAX_WRITES_IN_FLIGHT)

    def _log_failure(self, operation: str, error_type: str) -> None:
        # Nunca registrar a mensagem da exceção: pode conter URL, senha ou texto do aluno
        logger.warning(
            "long_memory degraded",
            extra={"operation": operation, "error_type": error_type},
        )

    def _get_client(self, wait_seconds: float) -> Any | None:
        if self._client is not None:
            return self._client
        if not self._init_lock.acquire(timeout=wait_seconds):
            return None
        try:
            if self._client is None and self._monotonic() >= self._retry_at:
                try:
                    self._client = self._client_factory(build_mem0_config(self._settings))
                except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
                    self._retry_at = (
                        self._monotonic() + self._settings.long_memory_init_retry_seconds
                    )
                    self._log_failure("init", type(exc).__name__)
            return self._client
        finally:
            self._init_lock.release()

    def _run(self, operation: str, call: Callable[[Any], T], default: T, *, write: bool) -> T:
        if not self._settings.long_memory_enabled:
            return default
        timeout = (
            self._settings.long_memory_write_timeout_seconds
            if write
            else self._settings.long_memory_timeout_seconds
        )
        slots = self._write_slots if write else self._read_slots
        # Sem vaga não há fila: enfileirar atrás de chamadas penduradas só acumularia threads
        if not slots.acquire(blocking=False):
            self._log_failure(operation, "TooManyInFlight")
            return default

        result = [default]
        done = threading.Event()

        def work() -> None:
            try:
                client = self._get_client(timeout)
                if client is not None:
                    result[0] = call(client)
            except Exception as exc:  # noqa: BLE001 - degradação graciosa (RNF-08)
                self._log_failure(operation, type(exc).__name__)
            finally:
                slots.release()
                done.set()

        # daemon: uma chamada pendurada não pode impedir o processo de encerrar
        try:
            threading.Thread(target=copy_context().run, args=(work,), daemon=True).start()
        except RuntimeError as exc:  # limite de threads do processo
            slots.release()
            self._log_failure(operation, type(exc).__name__)
            return default
        if not done.wait(timeout):
            self._log_failure(operation, "TimeoutError")
            return default
        return result[0]

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]:
        if not is_valid_user_id(user_id) or not query.strip():
            return []
        capped = max(1, min(limit, self._settings.long_memory_recall_limit))

        def search(client: Any) -> list[str]:
            raw = client.search(query, top_k=capped, filters={"user_id": user_id})
            return extract_fact_texts(raw, limit=capped)

        return self._run("recall", search, [], write=False)

    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not is_valid_user_id(user_id):
            return False
        filtered = filter_messages_for_long_memory(messages)
        if not filtered:
            return True

        def add(client: Any) -> bool:
            client.add(filtered, user_id=user_id, prompt=CUSTOM_FACT_EXTRACTION_PROMPT)
            return True

        return self._run("remember", add, False, write=True)

    def list_memories(self, user_id: str) -> list[dict[str, Any]] | None:
        """Lista os fatos de `user_id` (D-46); `None` é "não confirmado", `[]` é vazio de fato."""
        if not is_valid_user_id(user_id):
            return None

        def get_all(client: Any) -> list[dict[str, Any]] | None:
            raw = client.get_all(filters={"user_id": user_id}, top_k=_LIST_ALL_TOP_K)
            items = raw.get("results") if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                return None
            return [dict(item) for item in items if isinstance(item, dict)]

        return self._run("list_memories", get_all, None, write=False)

    def delete_memory(self, memory_id: str) -> bool:
        """Remove um fato por `memory_id` (D-46). Não checa dono: não expor por HTTP."""
        if not memory_id.strip():
            return False

        def delete(client: Any) -> bool:
            client.delete(memory_id)
            return True

        return self._run("delete_memory", delete, False, write=True)

    def delete_all_memories(self, user_id: str) -> bool:
        """Apaga toda a memória longa de um aluno (exclusão RNF-30, D-43, D-46)."""
        if not is_valid_user_id(user_id):
            return False

        def delete_all(client: Any) -> bool:
            client.delete_all(user_id=user_id)
            return True

        return self._run("delete_all_memories", delete_all, False, write=True)
