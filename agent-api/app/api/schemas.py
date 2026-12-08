"""Schemas Pydantic da borda HTTP da agent-api (#34, D-01, D-22, RNF-04)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Corpo de `POST /chat` (D-01: `user_id` e `thread_id` opcionais)."""

    user_id: str | None = Field(default=None)
    message: str
    thread_id: str | None = Field(default=None)

    @field_validator("user_id", "thread_id")
    @classmethod
    def _strip_optional_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Identificador não pode ser vazio.")
        return cleaned

    @field_validator("message")
    @classmethod
    def _validate_message_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("A mensagem não pode estar vazia.")
        return cleaned


class ChatResponse(BaseModel):
    """Resposta de `POST /chat` (devolve `user_id` no cadastro, D-01)."""

    thread_id: str
    reply: str
    tools_used: list[str]
    user_id: str | None = None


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
