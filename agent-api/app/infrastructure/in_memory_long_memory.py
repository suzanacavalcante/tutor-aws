"""Fake em memória da porta `LongMemory` para testes sem Mem0/Postgres (RNF-17, INV-45)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import uuid4

from app.domain.long_memory import filter_messages_for_long_memory, is_valid_user_id
from app.domain.memory import ChatMessage


class InMemoryLongMemory:
    """Implementação determinística em memória de `LongMemory` com escopo por `user_id`."""

    def __init__(self) -> None:
        self.available: bool = True
        self._records: dict[str, list[dict[str, str]]] = {}

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]:
        if not self.available or not is_valid_user_id(user_id) or not query.strip():
            return []
        entries = self._records.get(user_id, [])
        if not entries:
            return []
        terms = {w.lower() for w in query.split() if len(w) >= 2}
        scored: list[tuple[int, str]] = []
        for entry in entries:
            text = entry["memory"]
            lower = text.lower()
            hits = sum(1 for term in terms if term in lower)
            scored.append((hits, text))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [text for _, text in scored[:limit]]

    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not self.available or not is_valid_user_id(user_id):
            return False
        filtered = filter_messages_for_long_memory(messages)
        if not filtered:
            return True
        bucket = self._records.setdefault(user_id, [])
        for msg in filtered:
            bucket.append({"id": str(uuid4()), "user_id": user_id, "memory": msg["content"]})
        return True

    def list_memories(self, user_id: str) -> list[dict[str, Any]] | None:
        if not self.available or not is_valid_user_id(user_id):
            return None
        return [dict(item) for item in self._records.get(user_id, [])]

    def delete_memory(self, memory_id: str) -> bool:
        if not self.available or not memory_id.strip():
            return False
        for uid, items in self._records.items():
            before = len(items)
            self._records[uid] = [item for item in items if item["id"] != memory_id]
            if len(self._records[uid]) < before:
                return True
        return False

    def delete_all_memories(self, user_id: str) -> bool:
        if not self.available or not is_valid_user_id(user_id):
            return False
        self._records.pop(user_id, None)
        return True
