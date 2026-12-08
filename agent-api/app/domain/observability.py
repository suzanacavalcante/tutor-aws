"""Modelos e higiene de dados da observabilidade (ADR-0007, ADR-0013, RNF-03, RNF-18).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import uuid4

#: Evento emitido quando a guarda A2 descarta uma chamada de `submit_answer` (ADR-0013, D-40).
EVENT_GUARD_BLOCKED = "guard_blocked"
#: Evento emitido pelo filtro S2 em modo de registro, sem bloquear a resposta (ADR-0013).
EVENT_S2_LEAK_SUSPECTED = "s2_answer_leak_suspected"

REDACTED = "[REDACTED]"
_MAX_DEPTH = 20


class GuardReason(StrEnum):
    """Qual dos 4 testes da guarda A2 reprovou (system design, 11.1)."""

    CHOICE_NOT_IN_LAST_MESSAGE = "choice_not_in_last_message"
    QUESTION_NOT_PENDING = "question_not_pending"
    USER_NOT_FROM_SESSION = "user_not_from_session"
    REPEATED_CALL = "repeated_call"


class S2Reason(StrEnum):
    """O que o filtro S2 viu no texto final; fechado para nunca carregar o texto."""

    ANSWER_KEY_ASSERTED = "answer_key_asserted"


@dataclass(frozen=True)
class TraceContext:
    """Contexto de **um turno** de conversa (RNF-18: session_id=thread_id, user_id).

    Os callbacks e os eventos de guarda do turno usam o mesmo objeto, para cair no mesmo trace.
    """

    thread_id: str
    user_id: str | None = None
    model: str | None = None
    environment: str | None = None
    extra_tags: tuple[str, ...] = ()
    trace_id: str = field(default_factory=lambda: str(uuid4()))


def build_trace_tags(
    context: TraceContext,
    *,
    default_model: str,
    default_environment: str,
) -> tuple[str, ...]:
    """Monta tags padronizadas (modelo, ambiente e extras) sem duplicatas."""
    model = (context.model or default_model).strip()
    env = (context.environment or default_environment).strip()
    raw = [f"model:{model}", f"env:{env}", *(t.strip() for t in context.extra_tags if t.strip())]
    return tuple(dict.fromkeys(raw))


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # credencial em URL, inclusive com usuário vazio (redis://:senha@) e '@' na senha
    (re.compile(r"://[^/\s:@\"']*:[^/\s\"']+@"), f"://{REDACTED}@"),
    (re.compile(r"\b(?:sk|pk)-lf-[A-Za-z0-9_-]+"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), REDACTED),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"), REDACTED),
    (re.compile(r"\b(bearer)\s+[A-Za-z0-9._~+/=-]{6,}", re.IGNORECASE), rf"\1 {REDACTED}"),
    (
        re.compile(r"\b(authorization\s*[:=]\s*basic)\s+[A-Za-z0-9+/=]+", re.IGNORECASE),
        rf"\1 {REDACTED}",
    ),
    (
        re.compile(
            r"\b(password|passwd|pwd|secret_key|secret_access_key|api_?key|token)"
            r"=[^\s&,;\"']+",
            re.IGNORECASE,
        ),
        rf"\1={REDACTED}",
    ),
)
# gabarito serializado como texto que não é JSON (ex.: repr de dict)
_ANSWER_KEY_FIELD_RE = re.compile(r"(correct_?keys|why_?wrong)[\"']?\s*[:=]", re.IGNORECASE)
_SENSITIVE_KEY_PARTS = (
    "secret",
    "password",
    "passwd",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "privatekey",
    "correctkeys",
    "whywrong",
)


def _is_sensitive_key(key: str) -> bool:
    flat = key.lower().replace("_", "").replace("-", "")
    # só o singular: `input_tokens` e `total_tokens` são contagens, não segredos
    return flat.endswith("token") or any(part in flat for part in _SENSITIVE_KEY_PARTS)


def redact_text(text: str) -> str:
    """Mascara segredos e gabarito num texto, preservando o restante."""
    stripped = text.strip()
    if stripped[:1] in ("{", "["):
        try:
            parsed = json.loads(stripped)
        except (ValueError, RecursionError):
            pass
        else:
            cleaned = sanitize_trace_value(parsed)
            return text if cleaned == parsed else json.dumps(cleaned, ensure_ascii=False)
    if _ANSWER_KEY_FIELD_RE.search(text):
        return REDACTED
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def sanitize_trace_value(value: Any, *, max_chars: int | None = None) -> Any:
    """Cópia segura de um valor antes de ir ao trace; `max_chars` corta textos longos."""

    def walk(item: Any, path: frozenset[int]) -> Any:
        if item is None or isinstance(item, (bool, int, float)):
            return item
        if isinstance(item, str):
            return redact_text(item)[:max_chars]
        if isinstance(item, BaseException):
            return walk(f"{type(item).__name__}: {item}", path)
        if isinstance(item, (Mapping, list, tuple, set, frozenset)):
            if id(item) in path or len(path) >= _MAX_DEPTH:
                return "[CYCLE]"
            path = path | {id(item)}
            if isinstance(item, Mapping):
                return {
                    str(k): REDACTED if _is_sensitive_key(str(k)) else walk(v, path)
                    for k, v in item.items()
                }
            return [walk(v, path) for v in item]
        # tipo desconhecido: só o nome, porque o repr pode carregar qualquer coisa
        return f"<{type(item).__name__}>"

    return walk(value, frozenset())


_TOOL_NAME_RE = re.compile(r"[a-z_]{1,64}")
_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")


def safe_identifier(value: Any) -> str | None:
    """Devolve o id só se tiver formato de id e não parecer segredo."""
    if isinstance(value, str) and _IDENTIFIER_RE.fullmatch(value) and redact_text(value) == value:
        return value
    return None


def guard_blocked_fields(
    *, tool_name: str, reason: GuardReason, question_id: str | None
) -> dict[str, str]:
    """Lista fechada do que o evento `guard_blocked` carrega: nada de texto livre."""
    fields = {
        "tool_name": tool_name
        if isinstance(tool_name, str) and _TOOL_NAME_RE.fullmatch(tool_name)
        else "invalid",
        "reason": reason.value if isinstance(reason, GuardReason) else "unknown",
    }
    if question := safe_identifier(question_id):
        fields["question_id"] = question
    return fields


def s2_fields(*, reason: S2Reason, question_id: str | None) -> dict[str, str]:
    """Lista fechada do evento S2, sempre em modo de registro (ADR-0013)."""
    fields = {
        "reason": reason.value if isinstance(reason, S2Reason) else "unknown",
        "mode": "log_only",
    }
    if question := safe_identifier(question_id):
        fields["question_id"] = question
    return fields
