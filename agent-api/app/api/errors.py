"""422 no mesmo formato dos demais erros: `{"detail": "texto"}` (RNF-04, como a `study-api`)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _describe(error: dict[str, Any]) -> str:
    """Texto curto em pt-BR; nunca usa `input` nem `ctx` (dados do usuário e internos)."""
    error_type = error.get("type")
    if error_type == "json_invalid":
        return "JSON inválido."
    label = ".".join(str(part) for part in error.get("loc", ())[1:])[:80]
    if error_type == "missing":
        message = "campo obrigatório."
    elif error_type == "value_error":
        message = str(error.get("msg", "")).removeprefix("Value error, ")
    else:
        message = "valor inválido."
    return f"Campo `{label}`: {message}" if label else message


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        detail = " ".join(dict.fromkeys(_describe(error) for error in exc.errors()))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": detail or "Requisição inválida."},
        )
