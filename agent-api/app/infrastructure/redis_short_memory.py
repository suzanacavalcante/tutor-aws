"""Adaptador Redis da porta `ShortMemory` (ADR-0003, ADR-0013, ADR-0014, DS-03, D-34).

- Suporta `redis://` (local/Compose) e `rediss://` (TLS na AWS, D-34).
- Timeout curto e sem retry (`retry_on_timeout=False`, DS-03).
- Nunca propaga `RedisError` nem registra a URL/senha do Redis em logs (RNF-11, RNF-03).
- Rascunho de simulado isolado por `(user_id, mock_exam_id)` (INV-59), em um hash com um campo
  por resposta, com TTL próprio (completo: `deadline_at` + 15 min; domínio: 7 dias; ADR-0014).
- O TTL do dono nunca fica menor que o do histórico ou do estado (INV-65). Usa `EXPIRE ... GT`
  para não encurtar o TTL longo do simulado, o que exige Redis 7.0 ou superior.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from typing import Any, cast

import redis
from redis.exceptions import RedisError, ResponseError

from app.application.ports import Clock
from app.config import Settings
from app.domain.memory import (
    REDIS_UNAVAILABLE_PRACTICE_NOTICE,
    ChatMessage,
    ChatRole,
    ConversationState,
    MemoryLoadResult,
    MockExamDraft,
    MockExamKind,
    MockQuestion,
    ThreadOwnershipStatus,
    calculate_draft_ttl_seconds,
    state_ttl_seconds,
    trim_messages,
)
from app.infrastructure.clock import SystemClock

logger = logging.getLogger("agent_api.short_memory")

_KEY_PREFIX = "tutor:short_memory"
_ANSWER_FIELD = "answer:"

# UnicodeDecodeError vem do `decode_responses`; RecursionError, de JSON aninhado demais.
_UNAVAILABLE_ERRORS = (RedisError, OSError, UnicodeDecodeError, RecursionError)


def _messages_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:messages:{thread_id}"


def _owner_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:owner:{thread_id}"


def _state_key(thread_id: str) -> str:
    return f"{_KEY_PREFIX}:state:{thread_id}"


def _draft_key(user_id: str, mock_exam_id: str) -> str:
    return f"{_KEY_PREFIX}:mock_draft:{user_id}:{mock_exam_id}"


def _deadlines_key() -> str:
    return f"{_KEY_PREFIX}:mock_draft_deadlines"


def _deadline_member(user_id: str, mock_exam_id: str) -> str:
    return f"{user_id}\n{mock_exam_id}"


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
            "pending_multi_select": state.pending_multi_select,
            "mock_question_id": state.mock_question_id,
            "mock_submit_confirmation_pending": state.mock_submit_confirmation_pending,
        },
        ensure_ascii=False,
    )


def _text_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _deserialize_state(raw: str | None) -> ConversationState:
    if not raw:
        return ConversationState()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            return ConversationState()
        multi_select = data.get("pending_multi_select")
        return ConversationState(
            pending_question_id=_text_or_none(data.get("pending_question_id")),
            active_mock_exam_id=_text_or_none(data.get("active_mock_exam_id")),
            pending_multi_select=multi_select if isinstance(multi_select, bool) else None,
            mock_question_id=_text_or_none(data.get("mock_question_id")),
            mock_submit_confirmation_pending=data.get("mock_submit_confirmation_pending") is True,
        )
    except (ValueError, TypeError):
        return ConversationState()


def _draft_header(draft: MockExamDraft) -> dict[str, str]:
    return {
        "user_id": draft.user_id,
        "mock_exam_id": draft.mock_exam_id,
        "kind": draft.kind,
        "deadline_at": draft.deadline_at.isoformat() if draft.deadline_at is not None else "",
        "questions": json.dumps([asdict(q) for q in draft.questions], ensure_ascii=False),
    }


def _answer_field(question_id: str, selected: Sequence[str]) -> tuple[str, str]:
    return f"{_ANSWER_FIELD}{question_id}", json.dumps(list(selected), ensure_ascii=False)


def _deserialize_draft(fields: dict[str, str]) -> MockExamDraft | None:
    """`None` significa corrompido: nenhum campo é descartado em silêncio."""
    try:
        answers: dict[str, tuple[str, ...]] = {}
        for name, raw in fields.items():
            if not name.startswith(_ANSWER_FIELD):
                continue
            choices = json.loads(raw)
            if not isinstance(choices, list) or not all(isinstance(c, str) for c in choices):
                return None
            answers[name.removeprefix(_ANSWER_FIELD)] = tuple(choices)
        deadline_raw = fields["deadline_at"]
        questions = tuple(
            MockQuestion(
                question_id=item["question_id"],
                text=item["text"],
                options=tuple((key, text) for key, text in item["options"]),
                multi_select=item["multi_select"] is True,
            )
            for item in json.loads(fields.get("questions") or "[]")
        )
        return MockExamDraft(
            questions=questions,
            user_id=fields["user_id"],
            mock_exam_id=fields["mock_exam_id"],
            kind=cast(MockExamKind, fields["kind"]),
            answers=answers,
            deadline_at=datetime.fromisoformat(deadline_raw) if deadline_raw else None,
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
        clock: Clock | None = None,
    ) -> None:
        self._settings = settings
        self._clock: Clock = clock or SystemClock()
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

    def _state_ttl(self, state: ConversationState) -> int:
        return state_ttl_seconds(
            state,
            short_ttl_seconds=self._settings.short_memory_ttl,
            domain_ttl_seconds=self._settings.mock_exam_domain_draft_ttl_seconds,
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
            messages = tuple(
                msg for item in raw_items if (msg := _deserialize_message(str(item))) is not None
            )
            state = _deserialize_state(str(raw_state) if raw_state is not None else None)
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("load", exc)
            return MemoryLoadResult(
                available=False,
                messages=(),
                state=ConversationState(),
                notice=REDIS_UNAVAILABLE_PRACTICE_NOTICE,
            )
        return MemoryLoadResult(available=True, messages=messages, state=state)

    def save(self, thread_id: str, messages: Sequence[ChatMessage]) -> bool:
        if not thread_id.strip():
            return False
        trimmed = trim_messages(
            messages,
            window=self._settings.short_memory_window,
            max_chars=self._settings.max_message_chars,
            max_ai_chars=self._settings.max_ai_message_chars,
        )
        if not trimmed:
            return True
        key = _messages_key(thread_id)
        serialized = [_serialize_message(m) for m in trimmed]
        try:
            state_ttl = self._state_ttl(self._read_state(thread_id))
            pipe = self._client.pipeline(transaction=True)
            pipe.rpush(key, *serialized)
            pipe.ltrim(key, -self._settings.short_memory_window, -1)
            pipe.expire(key, self._settings.short_memory_ttl)
            # EXPIRE em chave inexistente não cria nada: thread sem dono continua sem dono
            pipe.expire(_owner_key(thread_id), state_ttl, gt=True)
            pipe.expire(_state_key(thread_id), state_ttl, gt=True)
            pipe.execute()
            return True
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("save", exc)
            return False

    def _read_state(self, thread_id: str) -> ConversationState:
        raw = self._client.get(_state_key(thread_id))
        return _deserialize_state(str(raw) if raw is not None else None)

    def bind_thread_owner(self, thread_id: str, user_id: str) -> ThreadOwnershipStatus:
        """Vincula `thread_id` a `user_id` uma única vez (SET NX EX; D-44, INV-65)."""
        if not thread_id.strip() or not user_id.strip():
            return "mismatch"
        key = _owner_key(thread_id)
        try:
            created = self._client.set(key, user_id, nx=True, ex=self._settings.short_memory_ttl)
            if created:
                return "bound"
            if self._client.get(key) != user_id:
                return "mismatch"
            self._client.expire(key, self._settings.short_memory_ttl, gt=True)
            return "ok"
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("bind_thread_owner", exc)
            return "unavailable"

    def verify_thread_owner(self, thread_id: str, user_id: str | None) -> ThreadOwnershipStatus:
        """Só lê: não cria nem renova o dono (INV-65)."""
        if not thread_id.strip() or (user_id is not None and not user_id.strip()):
            return "mismatch"
        try:
            owner = self._client.get(_owner_key(thread_id))
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("verify_thread_owner", exc)
            return "unavailable"
        if owner is None:
            return "unowned"
        return "ok" if owner == user_id else "mismatch"

    def get_state(self, thread_id: str) -> tuple[bool, ConversationState]:
        if not thread_id.strip():
            return True, ConversationState()
        try:
            return True, self._read_state(thread_id)
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("get_state", exc)
            return False, ConversationState()

    def set_state(self, thread_id: str, state: ConversationState) -> bool:
        if not thread_id.strip():
            return False
        ttl = self._state_ttl(state)
        try:
            pipe = self._client.pipeline(transaction=True)
            pipe.set(_state_key(thread_id), _serialize_state(state), ex=ttl)
            pipe.expire(_owner_key(thread_id), ttl, gt=True)
            pipe.execute()
            return True
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("set_state", exc)
            return False

    def _write_draft(self, operation: str, draft: MockExamDraft, answers: dict[str, str]) -> bool:
        ttl = calculate_draft_ttl_seconds(
            draft.kind,
            now=self._clock.now(),
            deadline_at=draft.deadline_at,
            domain_ttl_seconds=self._settings.mock_exam_domain_draft_ttl_seconds,
        )
        if ttl <= 0:
            return False
        key = _draft_key(draft.user_id, draft.mock_exam_id)
        try:
            pipe = self._client.pipeline(transaction=True)
            pipe.hset(key, mapping={**_draft_header(draft), **answers})
            pipe.expire(key, ttl)
            if draft.kind == "full" and draft.deadline_at is not None:
                pipe.zadd(
                    _deadlines_key(),
                    {
                        _deadline_member(draft.user_id, draft.mock_exam_id): (
                            draft.deadline_at.timestamp()
                        )
                    },
                )
            pipe.execute()
            return True
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure(operation, exc)
            return False

    def save_mock_draft(self, draft: MockExamDraft) -> bool:
        answers = dict(_answer_field(qid, choices) for qid, choices in draft.answers.items())
        return self._write_draft("save_mock_draft", draft, answers)

    def save_answer(self, draft: MockExamDraft, question_id: str, selected: Sequence[str]) -> bool:
        if not question_id.strip():
            return False
        return self._write_draft("save_answer", draft, dict([_answer_field(question_id, selected)]))

    def load_mock_draft(self, user_id: str, mock_exam_id: str) -> tuple[bool, MockExamDraft | None]:
        if not user_id.strip() or not mock_exam_id.strip():
            return True, None
        try:
            fields = self._client.hgetall(_draft_key(user_id, mock_exam_id))
            if not fields:
                return True, None
            draft = _deserialize_draft(fields)
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("load_mock_draft", exc)
            return False, None
        if draft is None or (draft.user_id, draft.mock_exam_id) != (user_id, mock_exam_id):
            logger.warning(
                "redis short_memory corrupted mock draft",
                extra={"operation": "load_mock_draft"},
            )
            return False, None
        return True, draft

    def delete_mock_draft(self, user_id: str, mock_exam_id: str) -> bool:
        if not user_id.strip() or not mock_exam_id.strip():
            return False
        try:
            pipe = self._client.pipeline(transaction=True)
            pipe.delete(_draft_key(user_id, mock_exam_id))
            pipe.zrem(_deadlines_key(), _deadline_member(user_id, mock_exam_id))
            pipe.execute()
            return True
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("delete_mock_draft", exc)
            return False

    def unschedule_mock_draft(self, user_id: str, mock_exam_id: str) -> bool:
        try:
            self._client.zrem(_deadlines_key(), _deadline_member(user_id, mock_exam_id))
            return True
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("unschedule_mock_draft", exc)
            return False

    def list_expired_full_mock_drafts(self, now: datetime) -> tuple[bool, list[MockExamDraft]]:
        expired: list[MockExamDraft] = []
        try:
            members = self._client.zrangebyscore(_deadlines_key(), "-inf", now.timestamp())
            for raw_member in members:
                draft = self._read_indexed_draft(str(raw_member))
                # o índice só tem completos e é gravado na mesma transação do prazo
                if draft is not None:
                    expired.append(draft)
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("list_expired_full_mock_drafts", exc)
            return False, []
        return True, expired

    def _read_indexed_draft(self, member: str) -> MockExamDraft | None:
        """Um rascunho ruim não pode travar o envio dos outros; falha de conexão sobe."""
        user_id, _, mock_exam_id = member.partition("\n")
        draft = None
        try:
            fields = self._client.hgetall(_draft_key(user_id, mock_exam_id))
            if not fields:
                self._client.zrem(_deadlines_key(), member)
                return None
            draft = _deserialize_draft(fields)
        except (ResponseError, UnicodeDecodeError, RecursionError):
            pass
        if draft is None or (draft.user_id, draft.mock_exam_id) != (user_id, mock_exam_id):
            logger.warning(
                "redis short_memory corrupted mock draft",
                extra={"operation": "list_expired_full_mock_drafts"},
            )
            return None
        return draft

    def is_available(self) -> bool:
        try:
            return bool(self._client.ping())
        except _UNAVAILABLE_ERRORS as exc:
            self._log_failure("ping", exc)
            return False
