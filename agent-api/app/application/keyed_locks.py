"""Trava assíncrona por chave, para serializar os turnos de um mesmo `thread_id` (INV-65).

Vale dentro de um processo; o MVP roda uma réplica (DS-01).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


class KeyedLocks:
    def __init__(self) -> None:
        self._entries: dict[str, tuple[asyncio.Lock, int]] = {}

    def __len__(self) -> int:
        return len(self._entries)

    @asynccontextmanager
    async def hold(self, key: str) -> AsyncIterator[None]:
        lock, users = self._entries.get(key) or (asyncio.Lock(), 0)
        self._entries[key] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            lock, users = self._entries[key]
            if users == 1:
                # sem isto, cada conversa deixaria uma trava na memória para sempre
                del self._entries[key]
            else:
                self._entries[key] = (lock, users - 1)
