"""Portas (`Protocol`) da camada de aplicação da agent-api (ADR-0003, ADR-0008, RNF-22)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any, Protocol

from app.domain.memory import (
    ChatMessage,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    ThreadOwnershipStatus,
)
from app.domain.observability import TraceContext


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


class LongMemory(Protocol):
    """Porta da memória longa por `user_id` com degradação graciosa (ADR-0004, RF-18, RNF-08).

    Contrato de falha (RNF-08, RNF-11):
    - Nenhum método propaga exceções de banco, rede, timeout ou download de modelo.
    - Em falha, `recall` devolve `[]`, `remember` devolve `False` e o chat segue normalmente.
    """

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]: ...
    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool: ...
    def list_memories(self, user_id: str) -> list[dict[str, Any]]: ...
    def delete_memory(self, memory_id: str) -> bool: ...
    def delete_all_memories(self, user_id: str) -> bool: ...


class Observability(Protocol):
    """Porta de observabilidade das conversas e eventos de guarda (ADR-0007, ADR-0013, RNF-08).

    Contrato de falha:
    - Sem chaves configuradas, opera como no-op (`enabled=False`, callbacks `[]`).
    - Qualquer falha do backend (Langfuse fora, timeout, rede) nunca propaga exceção ao `/chat`.
    """

    @property
    def enabled(self) -> bool: ...
    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]: ...
    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: str,
        question_id: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool: ...
    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: str,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool: ...
    def flush(self) -> None: ...
