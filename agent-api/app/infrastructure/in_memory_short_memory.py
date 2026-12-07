"""Fake em memória da porta `ShortMemory` para testes sem Redis (RNF-17, ADR-0003).

Simula TTL real via `Clock` injetável e permite simular queda do Redis (`available = False`)
para testar a política fail-closed (DS-03) de forma determinística.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from app.application.ports import Clock
from app.domain.memory import (
    DEFAULT_DOMAIN_DRAFT_TTL_SECONDS,
    DEFAULT_FULL_DRAFT_TTL_SECONDS,
    DEFAULT_MAX_MESSAGE_CHARS,
    REDIS_UNAVAILABLE_PRACTICE_NOTICE,
    ChatMessage,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    ThreadOwnershipStatus,
    calculate_draft_ttl_seconds,
    trim_messages,
)
from app.infrastructure.clock import SystemClock


class InMemoryShortMemory:
    """Implementação determinística em memória de `ShortMemory`."""

    def __init__(
        self,
        *,
        window: int = 10,
        ttl_seconds: int = 86_400,
        full_draft_ttl_seconds: int = DEFAULT_FULL_DRAFT_TTL_SECONDS,
        domain_draft_ttl_seconds: int = DEFAULT_DOMAIN_DRAFT_TTL_SECONDS,
        max_message_chars: int = DEFAULT_MAX_MESSAGE_CHARS,
        clock: Clock | None = None,
    ) -> None:
        self._window = window
        self._ttl_seconds = ttl_seconds
        self._full_draft_ttl = full_draft_ttl_seconds
        self._domain_draft_ttl = domain_draft_ttl_seconds
        self._max_chars = max_message_chars
        self._clock: Clock = clock or SystemClock()
        self.available: bool = True

        self._messages: dict[str, tuple[list[ChatMessage], datetime]] = {}
        self._owners: dict[str, tuple[str, datetime]] = {}
        self._states: dict[str, tuple[ConversationState, datetime]] = {}
        self._drafts: dict[tuple[str, str], tuple[MockExamDraft, datetime]] = {}

    def _is_expired(self, expires_at: datetime) -> bool:
        return self._clock.now() >= expires_at

    def _expiry(self, ttl_seconds: int) -> datetime:
        return self._clock.now() + timedelta(seconds=ttl_seconds)

    def load(self, thread_id: str) -> MemoryLoadResult:
        if not self.available:
            return MemoryLoadResult(
                available=False,
                messages=(),
                state=ConversationState(),
                notice=REDIS_UNAVAILABLE_PRACTICE_NOTICE,
            )
        entry = self._messages.get(thread_id)
        msgs: tuple[ChatMessage, ...] = ()
        if entry is not None:
            items, exp = entry
            if self._is_expired(exp):
                self._messages.pop(thread_id, None)
            else:
                msgs = tuple(items[-self._window :])
        _, state = self.get_state(thread_id)
        return MemoryLoadResult(available=True, messages=msgs, state=state)

    def save(self, thread_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not self.available:
            return False
        if not thread_id.strip():
            return False
        trimmed = trim_messages(messages, window=self._window, max_chars=self._max_chars)
        if not trimmed:
            return True
        existing_entry = self._messages.get(thread_id)
        current: list[ChatMessage] = []
        if existing_entry is not None and not self._is_expired(existing_entry[1]):
            current = list(existing_entry[0])
        current.extend(trimmed)
        current = current[-self._window :]
        self._messages[thread_id] = (current, self._expiry(self._ttl_seconds))
        return True

    def bind_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus:
        if not self.available:
            return "unavailable"
        if not thread_id.strip() or not user_id.strip():
            return "mismatch"
        entry = self._owners.get(thread_id)
        if entry is not None and self._is_expired(entry[1]):
            self._owners.pop(thread_id, None)
            entry = None
        if entry is None:
            self._owners[thread_id] = (user_id, self._expiry(self._ttl_seconds))
            return "bound"
        owner, _ = entry
        if owner == user_id:
            self._owners[thread_id] = (owner, self._expiry(self._ttl_seconds))
            return "ok"
        return "mismatch"

    def verify_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus:
        return self.bind_thread_owner(thread_id, user_id)

    def get_state(self, thread_id: str) -> tuple[bool, ConversationState]:
        if not self.available:
            return False, ConversationState()
        entry = self._states.get(thread_id)
        if entry is None:
            return True, ConversationState()
        state, exp = entry
        if self._is_expired(exp):
            self._states.pop(thread_id, None)
            return True, ConversationState()
        return True, state

    def set_state(self, thread_id: str, state: ConversationState) -> bool:
        if not self.available:
            return False
        if not thread_id.strip():
            return False
        self._states[thread_id] = (state, self._expiry(self._ttl_seconds))
        return True

    def save_mock_draft(self, draft: MockExamDraft) -> bool:
        if not self.available:
            return False
        ttl = calculate_draft_ttl_seconds(
            draft.kind,
            full_ttl_seconds=self._full_draft_ttl,
            domain_ttl_seconds=self._domain_draft_ttl,
        )
        self._drafts[(draft.user_id, draft.mock_exam_id)] = (draft, self._expiry(ttl))
        return True

    def load_mock_draft(self, user_id: str, mock_exam_id: str) -> tuple[bool, MockExamDraft | None]:
        if not self.available:
            return False, None
        key = (user_id, mock_exam_id)
        entry = self._drafts.get(key)
        if entry is None:
            return True, None
        draft, exp = entry
        if self._is_expired(exp):
            self._drafts.pop(key, None)
            return True, None
        return True, draft

    def delete_mock_draft(self, user_id: str, mock_exam_id: str) -> bool:
        if not self.available:
            return False
        self._drafts.pop((user_id, mock_exam_id), None)
        return True
