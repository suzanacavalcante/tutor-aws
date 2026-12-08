"""Tipos puros, exceções e utilitários do cliente MCP da agent-api (ADR-0012, ADR-0014, #32)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

#: Únicas tools que a agent-api repete (P-03): só leem. Toda tool fora desta lista é tratada como
#: escrita, inclusive `next_questions`, que registra a questão servida.
READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {"get_progress", "get_review_queue", "get_user_profile", "list_topics"}
)


#: Erros do `mcp-server` em que a escrita pode ter sido executada antes da falha (P-03).
UNCERTAIN_ERROR_CODES: frozenset[str] = frozenset(
    {"timeout", "unavailable", "upstream_error", "unexpected_error"}
)


class MCPToolsNotLoadedError(RuntimeError):
    """Sinaliza que as tools MCP ainda não foram carregadas (gera HTTP 503, D-20)."""


class MCPToolNotFoundError(LookupError):
    """Sinaliza que o nome de tool solicitado não existe no registro MCP carregado."""


class MCPToolCallError(RuntimeError):
    """Sinaliza falha de comunicação, timeout ou resposta inválida ao chamar uma tool MCP."""


@dataclass(frozen=True)
class MCPServerStatus:
    """Fotografia imutável do estado da carga das tools MCP para `/health` e diagnóstico."""

    tools_loaded: bool
    tool_names: tuple[str, ...] = ()
    attempts: int = 0
    last_error_type: str | None = None


def calculate_backoff_seconds(
    attempt: int,
    *,
    initial_seconds: float,
    max_seconds: float,
) -> float:
    """Calcula backoff exponencial com teto (`attempt` começa em 1)."""
    if attempt < 1:
        raise ValueError("attempt deve ser >= 1")
    if initial_seconds <= 0 or max_seconds <= 0:
        raise ValueError("initial_seconds e max_seconds devem ser > 0")
    effective_max = max(initial_seconds, max_seconds)
    exponent = min(attempt - 1, 30)
    delay = initial_seconds * (2**exponent)
    return float(min(delay, effective_max))


def parse_mcp_tool_result(raw: Any) -> dict[str, Any]:
    """Converte o retorno de uma tool MCP (`dict`, JSON `str` ou blocos de texto) em `dict`.

    O `langchain-mcp-adapters` devolve `str` JSON (ou lista de blocos `{"type": "text", ...}`)
    quando a tool do `FastMCP` retorna um dicionário.
    """
    if isinstance(raw, dict):
        return raw

    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise MCPToolCallError("Resposta vazia da tool MCP.")
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise MCPToolCallError("Resposta da tool MCP não é JSON válido.") from exc
        if not isinstance(parsed, dict):
            raise MCPToolCallError("Resposta da tool MCP não é um objeto JSON.")
        return parsed

    if isinstance(raw, list):
        text_parts: list[str] = []
        for item in raw:
            if isinstance(item, dict) and item.get("type") == "text":
                part = item.get("text")
                if isinstance(part, str):
                    text_parts.append(part)
            elif isinstance(item, str):
                text_parts.append(item)
        if text_parts:
            return parse_mcp_tool_result("\n".join(text_parts))

    raise MCPToolCallError("Formato de resposta inesperado da tool MCP.")
