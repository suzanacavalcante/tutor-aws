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
    "request_rejected",
    "rate_limited",
    "unexpected_error",
]

_MAX_MESSAGE_LENGTH = 300

# Lista de bloqueio (não de permissão): textos de domínio da Study API em pt-BR passam; qualquer
# indício de infraestrutura interna vira o fallback. O teto de tamanho limita o que escapar.
_BLOCKED_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\w+://",  # qualquer esquema de URL (http, ftp, sqlite, postgresql...)
        r"(?:^|\s)//",  # URL sem esquema (//host/x)
        r"\bwww\.",
        r"[\w.\-\]]:\d{2,5}\b",  # host:porta, [::1]:8001
        r"\[[0-9a-f:.]+\]",  # IPv6 entre colchetes
        r"::|\b(?:[0-9a-f]{1,4}:){3,}",  # IPv6 sem colchetes
        r"\b\d{1,3}(?:\.\d{1,3}){3}\b",  # IPv4
        r"\b[a-z]:[\/]",  # caminho Windows (C:\ ou C:/)
        r"\\\\",  # UNC (\servidor\share)
        r"(?:^|[\s(\"'=])/[\w.\-]+(?:/[\w.\-]+)+",  # caminho POSIX com 2+ segmentos
        r"\.(?:py|pyc|db|sqlite3?|env|ini|ya?ml|toml|log)\b",  # arquivos internos
        r"\bbearer\b",
        r"x-request-id|x-api-key|authorization",
        r"api[_-]?key|\b(?:password|passwd|secret|token)\s*[=:]",
        r"\b(?:sqlalchemy|psycopg2?|asyncpg|httpx|httpcore|starlette|uvicorn|fastapi|pydantic)\b",
        r"\bapp\.\w",  # módulo interno (app.main)
        r"\b\w+(?:\.\w+)+(?:error|exception)\b",  # exceção qualificada
        r"traceback|file \"",
    )
)


def sanitize_message(raw_message: str | None, fallback: str) -> str:
    """Devolve a mensagem limpa ou o `fallback` pt-BR (lista de bloqueio + teto de tamanho).

    Bloqueia URLs, host:porta, IPs, caminhos de arquivo, headers, segredos, nomes de
    módulo/exceção, rastros de pilha e qualquer texto acima de 300 caracteres.
    """
    if not isinstance(raw_message, str) or len(raw_message) > 4 * _MAX_MESSAGE_LENGTH:
        return fallback
    cleaned = " ".join(raw_message.split())
    if not cleaned or len(cleaned) > _MAX_MESSAGE_LENGTH:
        return fallback
    if any(pattern.search(cleaned) for pattern in _BLOCKED_PATTERNS):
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
