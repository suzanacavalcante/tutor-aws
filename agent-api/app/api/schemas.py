"""Schemas Pydantic da borda HTTP da agent-api (#34, D-01, D-22, RNF-04)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

#: Mesmo teto de identificador do `mcp-server`.
MAX_USER_ID_CHARS = 128


def normalize_user_id(value: str) -> str:
    cleaned = value.strip()
    # `isprintable` recusa controles e surrogates soltos (que dariam 500 ao serializar)
    if (
        not cleaned
        or len(cleaned) > MAX_USER_ID_CHARS
        or not cleaned.isprintable()
        or cleaned in (".", "..")
        or "/" in cleaned
        or "\\" in cleaned
    ):
        raise ValueError("Identificador de aluno inválido.")
    return cleaned


def normalize_thread_id(value: str) -> str:
    """`thread_id` é UUID v4 na forma canônica (D-44)."""
    cleaned = value.strip().lower()
    try:
        parsed = UUID(cleaned)
    except ValueError:
        parsed = None
    if parsed is None or parsed.version != 4 or str(parsed) != cleaned:
        raise ValueError("thread_id deve ser um UUID v4.")
    return cleaned


class ChatRequest(BaseModel):
    """Corpo de `POST /chat` (D-01: `user_id` e `thread_id` opcionais)."""

    user_id: str | None = Field(default=None)
    message: str
    thread_id: str | None = Field(default=None)

    @field_validator("user_id")
    @classmethod
    def _validate_user_id(cls, value: str | None) -> str | None:
        return None if value is None else normalize_user_id(value)

    @field_validator("thread_id")
    @classmethod
    def _validate_thread_id(cls, value: str | None) -> str | None:
        return None if value is None else normalize_thread_id(value)

    @field_validator("message")
    @classmethod
    def _validate_message_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A mensagem não pode estar vazia.")
        try:
            cleaned.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("A mensagem contém caracteres inválidos.") from exc
        return cleaned


class ToolCall(BaseModel):
    """Tool call do turno para o eval, só com o permitido em `domain/tool_trace.py`."""

    name: str
    status: str
    args: dict[str, Any]
    result: dict[str, Any] | None


class ChatResponse(BaseModel):
    """Resposta de `POST /chat` (devolve `user_id` no cadastro, D-01)."""

    thread_id: str
    reply: str
    tools_used: list[str]
    user_id: str | None = None
    # só com CHAT_EVAL_FIELDS_ENABLED; sem ela os campos nem aparecem no corpo (#38)
    tool_calls: list[ToolCall] | None = None
    fallback: bool | None = None
    trace_id: str | None = None


class HistoryMessage(BaseModel):
    """Item do histórico devolvido por `GET /history/{thread_id}` (D-22)."""

    role: str
    content: str
    created_at: str | None = None


class HistoryResponse(BaseModel):
    """Resposta de `GET /history/{thread_id}` (eval e diagnóstico, D-22)."""

    thread_id: str
    user_id: str
    messages: list[HistoryMessage]
