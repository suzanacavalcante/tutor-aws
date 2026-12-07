"""Adaptador Redis da porta `ShortMemory` (ADR-0003, ADR-0013, ADR-0014, DS-03, D-34).

- Suporta `redis://` (local/Compose) e `rediss://` (TLS na AWS, D-34).
- Timeout curto e sem retry (`retry_on_timeout=False`, DS-03).
- Nunca propaga `RedisError` nem registra a URL/senha do Redis em logs (RNF-11, RNF-03).
- Rascunho de simulado isolado por `(user_id, mock_exam_id)` (INV-59) com TTL próprio
  (completo: prazo + 15 min = 6300s; domínio: 7 dias = 604800s; ADR-0014).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

import redis
from redis.exceptions import RedisError

from app.config import Settings
from app.domain.memory import (
    REDIS_UNAVAILABLE_PRACTICE_NOTICE,
    ChatMessage,
    ChatRole,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    MockExamKind,
    ThreadOwnershipStatus,
    calculate_draft_ttl_seconds,
    trim_messages,
)

logger = logging.getLogger("agent_api.short_memory")

_KEY_PREFIX = "tutor:short_memory"


def _messages_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:messages:{thread_id}"


def _owner_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:owner:{thread_id}"


def _state_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:state:{thread_id}"


def _draft_key(user_id: str, mock_exam_id: str) -> str:
    return f"{_KEY_PREFIX}:mock_draft:{user_id}:{mock_exam_id}"


def _serialize_message(msg: ChatMessage) -> str:
    payload: dict[str, Any] = {"role": msg.role, "content": msg.content}
    if msg.created_at is not None:
        payload["created_at"] = msg.created_at.isoformat()
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_message(raw: str) -> ChatMessage | None:
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        role = data.get("role")
        content = data.get("content")
        if role not in ("human", "ai") or not isinstance(content, str) or not content.strip():
            return None
        created_raw = data.get("created_at")
        created_at = datetime.fromisoformat(created_raw) if isinstance(created_raw, str) else None
        return ChatMessage(role=cast(ChatRole, role), content=content, created_at=created_at)
    except (ValueError, TypeError):
        return None


def _serialize_state(state: ConversationState) -> str:
    return json.dumps(
        {
            "pending_question_id": state.pending_question_id,
            "active_mock_exam_id": state.active_mock_exam_id,
        },
        ensure_ascii=False,
    )


def _deserialize_state(raw: str | None) -> ConversationState:
    if not raw:
        return ConversationState()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return ConversationState()
        pending = data.get("pending_question_id")
        active_mock = data.get("active_mock_exam_id")
        return ConversationState(
            pending_question_id=pending if isinstance(pending, str) and pending else None,
            active_mock_exam_id=active_mock
            if isinstance(active_mock, str) and active_mock
            else None,
        )
    except (ValueError, TypeError):
        return ConversationState()


def _serialize_draft(draft: MockExamDraft) -> str:
    return json.dumps(
        {
            "user_id": draft.user_id,
            "mock_exam_id": draft.mock_exam_id,
            "kind": draft.kind,
            "answers": {qid: list(choices) for qid, choices in draft.answers.items()},
            "deadline_at": draft.deadline_at.isoformat() if draft.deadline_at is not None else None,
        },
        ensure_ascii=False,
    )


def _deserialize_draft(raw: str | None) -> MockExamDraft | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        kind = data.get("kind")
        if kind not in ("full", "domain"):
            return None
        raw_answers = data.get("answers")
        if not isinstance(raw_answers, dict):
            return None
        answers = {
            str(qid): tuple(str(c) for c in choices)
            for qid, choices in raw_answers.items()
            if isinstance(choices, list)
        }
        deadline_raw = data.get("deadline_at")
        deadline_at = (
            datetime.fromisoformat(deadline_raw) if isinstance(deadline_raw, str) else None
        )
        return MockExamDraft(
            user_id=str(data["user_id"]),
            mock_exam_id=str(data["mock_exam_id"]),
            kind=cast(MockExamKind, kind),
            answers=answers,
            deadline_at=deadline_at,
        )
    except (KeyError, ValueError, TypeError):
        return None


class RedisShortMemory:
    """Implementação Redis da porta `ShortMemory` com falha fechada (DS-03)."""

    def __init__(
        self,
        settings: Settings,
        *,
        redis_client: Any | None = None,
    ) -> None:
        self._settings = settings
        self._client: Any = redis_client or redis.Redis.from_url(
            settings.redis_url,
            socket_timeout=settings.redis_socket_timeout_seconds,
            socket_connect_timeout=settings.redis_socket_timeout_seconds,
            retry_on_timeout=False,
            decode_responses=True,
        )

    def _log_failure(self, operation: str, exc: Exception) -> None:
        # Nunca registrar URL ou credenciais do Redis em logs (RNF-03).
        logger.warning(
            "redis short_memory unavailable",
            extra={"operation": operation, "error_type": type(exc).__name__},
        )

    def load(self, thread_id: str) -> MemoryLoadResult:
        if not thread_id.strip():
            return MemoryLoadResult(available=True, messages=(), state=ConversationState())
        try:
            raw_items = self._client.lrange(
                _messages_key(thread_id),
                -self._settings.short_memory_window,
                -1,
            )
            raw_state = self._client.get(_state_key(thread_id))
        except (RedisError, OSError) as exc:
            self._log_failure("load", exc)
            return MemoryLoadResult(
                available=False,
                messages=(),
                state=ConversationState(),
                notice=REDIS_UNAVAILABLE_PRACTICE_NOTICE,
            )

        messages = tuple(
            msg for item in raw_items if (msg := _deserialize_message(str(item))) is not None
        )
        state = _deserialize_state(str(raw_state) if raw_state is not None else None)
        return MemoryLoadResult(available=True, messages=messages, state=state)

    def save(self, thread_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not thread_id.strip():
            return False
        trimmed = trim_messages(
            messages,
            window=self._settings.short_memory_window,
            max_chars=self._settings.max_message_chars,
        )
        if not trimmed:
            return True
        key = _messages_key(thread_id)
        serialized = [_serialize_message(m) for m in trimmed]
        try:
            pipe = self._client.pipeline()
            pipe.rpush(key, *serialized)
            pipe.ltrim(key, -self._settings.short_memory_window, -1)
            pipe.expire(key, self._settings.short_memory_ttl)
            pipe.execute()
            return True
        except (RedisError, OSError) as exc:
            self._log_failure("save", exc)
            return False

    def bind_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus:
        """Vincula `thread_id` a `user_id` uma única vez (SET NX EX; D-44, INV-65)."""
        if not thread_id.strip() or not user_id.strip():
            return "mismatch"
        key = _owner_key(thread_id)
        try:
            created = self._client.set(key, user_id, nx=True, ex=self._settings.short_memory_ttl)
            if created:
                return "bound"
            existing = self._client.get(key)
            if existing == user_id:
                self._client.expire(key, self._settings.short_memory_ttl)
                return "ok"
            return "mismatch"
        except (RedisError, OSError) as exc:
            self._log_failure("bind_thread_owner", exc)
            return "unavailable"

    def verify_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus:
        """Confere se `thread_id` pertence a `user_id`; se ainda sem dono, vincula (INV-65)."""
        return self.bind_thread_owner(thread_id, user_id)

    def get_state(self, thread_id: str) -> tuple[bool, ConversationState]:
        if not thread_id.strip():
            return True, ConversationState()
        try:
            raw = self._client.get(_state_key(thread_id))
            return True, _deserialize_state(str(raw) if raw is not None else None)
        except (RedisError, OSError) as exc:
            self._log_failure("get_state", exc)
            return False, ConversationState()

    def set_state(self, thread_id: str, state: ConversationState) -> bool:
        if not thread_id.strip():
            return False
        try:
            self._client.set(
                _state_key(thread_id),
                _serialize_state(state),
                ex=self._settings.short_memory_ttl,
            )
            return True
        except (RedisError, OSError) as exc:
            self._log_failure("set_state", exc)
            return False

    def save_mock_draft(self, draft: MockExamDraft) -> bool:
        """Grava rascunho de simulado isolado por `(user_id, mock_exam_id)` com TTL próprio."""
        ttl = calculate_draft_ttl_seconds(
            draft.kind,
            full_ttl_seconds=self._settings.mock_exam_full_draft_ttl_seconds,
            domain_ttl_seconds=self._settings.mock_exam_domain_draft_ttl_seconds,
        )
        try:
            self._client.set(
                _draft_key(draft.user_id, draft.mock_exam_id),
                _serialize_draft(draft),
                ex=ttl,
            )
            return True
        except (RedisError, OSError) as exc:
            self._log_failure("save_mock_draft", exc)
            return False

    def load_mock_draft(self, user_id: str, mock_exam_id: str) -> tuple[bool, MockExamDraft | None]:
        if not user_id.strip() or not mock_exam_id.strip():
            return True, None
        try:
            raw = self._client.get(_draft_key(user_id, mock_exam_id))
            return True, _deserialize_draft(str(raw) if raw is not None else None)
        except (RedisError, OSError) as exc:
            self._log_failure("load_mock_draft", exc)
            return False, None

    def delete_mock_draft(self, user_id: str, mock_exam_id: str) -> bool:
        if not user_id.strip() or not mock_exam_id.strip():
            return False
        try:
            self._client.delete(_draft_key(user_id, mock_exam_id))
            return True
        except (RedisError, OSError) as exc:
            self._log_failure("delete_mock_draft", exc)
            return False
