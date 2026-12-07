"""Portas (`Protocol`) da camada de aplicação da agent-api (ADR-0003, ADR-0008, RNF-22)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.domain.memory import (
    ChatMessage,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    ThreadOwnershipStatus,
)


class Clock(Protocol):
    """Relógio injetável em UTC (RNF-15)."""

    def now(self) -> datetime: ...


class ShortMemory(Protocol):
    """Porta da memória curta, vínculo `thread_id ↔ user_id`, estado A1 e rascunho de simulado.

    Contrato de falha (DS-03, RNF-11):
    - Nenhum método deve propagar exceção de conexão/timeout do Redis para fora do adaptador.
    - Em falha do Redis, leituras retornam `available=False` / `"unavailable"` e escritas
      retornam `False` (falha fechada para prática de questões e envio de simulados).
    """

    def load(self, thread_id: str) -> MemoryLoadResult: ...
    def save(self, thread_id: str, messages: Sequence[ChatMessage]) -> bool: ...
    def bind_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus: ...
    def verify_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus: ...
    def get_state(self, thread_id: str) -> tuple[bool, ConversationState]: ...
    def set_state(self, thread_id: str, state: ConversationState) -> bool: ...
    def save_mock_draft(self, draft: MockExamDraft) -> bool: ...
    def load_mock_draft(
        self, user_id: str, mock_exam_id: str
    ) -> tuple[bool, MockExamDraft | None]: ...
    def delete_mock_draft(self, user_id: str, mock_exam_id: str) -> bool: ...
