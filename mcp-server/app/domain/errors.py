"""Tipos de erro e contrato padronizado para o LLM (D-38, ADR-0002, issue #26).

Este módulo pertence a `domain/`: usa apenas a biblioteca padrão e nunca importa `httpx`.
"""

import re
from typing import Any, Literal

ErrorCode = Literal[
    "not_found",
    "conflict",
    "validation_error",
    "upstream_error",
    "timeout",
    "unavailable",
    "unexpected_error",
]

_URL_PATTERN = re.compile(r"https?://\S+", re.IGNORECASE)
_SENSITIVE_MARKERS = ("traceback", 'file "', "httpx.", "httpcore.", "authorization", "x-api-key")


def sanitize_message(raw_message: str | None, fallback: str) -> str:
    """Garante mensagem limpa em pt-BR sem URL interna, headers ou traceback."""
    if not isinstance(raw_message, str):
        return fallback
    cleaned = " ".join(raw_message.split()).strip()
    if not cleaned:
        return fallback
    lowered = cleaned.lower()
    if _URL_PATTERN.search(cleaned) or any(marker in lowered for marker in _SENSITIVE_MARKERS):
        return fallback
    return cleaned


def make_error_dict(
    error: ErrorCode,
    message: str,
    *,
    status: int | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Constrói o `dict` padronizado de erro devolvido ao agente/LLM."""
    result: dict[str, Any] = {
        "ok": False,
        "error": error,
        "message": message,
        "status": status,
    }
    if extra:
        for key, value in extra.items():
            if key not in result:
                result[key] = value
    return result
