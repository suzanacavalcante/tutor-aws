"""Modelos e higiene de dados da observabilidade (ADR-0007, ADR-0013, RNF-03, RNF-18).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

#: Evento emitido quando a guarda A2 descarta uma chamada de `submit_answer` (ADR-0013, D-40).
EVENT_GUARD_BLOCKED = "guard_blocked"
#: Evento emitido pelo filtro S2 em modo de registro, sem bloquear a resposta (ADR-0013).
EVENT_S2_LEAK_SUSPECTED = "s2_answer_leak_suspected"

_SENSITIVE_KEY_TOKENS = (
    "secret",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "token",
    "authorization",
    "cookie",
    "credential",
    "private_key",
)
_SECRET_VALUE_RE = re.compile(
    r"(sk-lf-[A-Za-z0-9_-]+|pk-lf-[A-Za-z0-9_-]+|sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|://[^/\s:@]+:[^/\s@]+@)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TraceContext:
    """Identidade e contexto de um trace de conversa (RNF-18: session_id=thread_id, user_id)."""

    thread_id: str
    user_id: str | None = None
    model: str | None = None
    environment: str | None = None
    extra_tags: tuple[str, ...] = ()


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
    seen: set[str] = set()
    ordered: list[str] = []
    for tag in raw:
        if tag not in seen:
            seen.add(tag)
            ordered.append(tag)
    return tuple(ordered)


def _is_sensitive_key(key: str) -> bool:
    lower = key.lower()
    return any(tok in lower for tok in _SENSITIVE_KEY_TOKENS)


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return sanitize_trace_metadata(value)
    if isinstance(value, (list, tuple)):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str):
        if _SECRET_VALUE_RE.search(value):
            return "[REDACTED]"
        return value[:500]
    return value


def sanitize_trace_metadata(metadata: Mapping[str, Any] | None) -> dict[str, Any]:
    """Remove chaves sensíveis e mascara padrões de API keys/senhas antes de enviar ao trace."""
    if not metadata:
        return {}
    clean: dict[str, Any] = {}
    for key, value in metadata.items():
        key_str = str(key)
        if _is_sensitive_key(key_str):
            continue
        clean[key_str] = _sanitize_value(value)
    return clean
