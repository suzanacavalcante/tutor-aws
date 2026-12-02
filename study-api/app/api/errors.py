"""Mapeamento de erros de domínio para respostas HTTP padronizadas (RF-13, issue #14)."""

from collections.abc import Sequence
from typing import Any, cast

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.schemas import DomainShortage, ErrorResponse, MockExamRefusedError
from app.domain.errors import (
    ConflictError,
    MockExamRefusedDomainError,
    NotFoundError,
    ValidationError,
)
from app.domain.exam_spec import DomainId

_LOCATION_PREFIXES = frozenset({"body", "query", "path", "header", "cookie"})
_MAX_FIELD_LABEL = 80
_CUSTOM_PREFIXES = ("Value error, ", "Assertion failed, ")
_TYPE_ERRORS = frozenset(
    {
        "string_type",
        "int_type",
        "int_parsing",
        "float_type",
        "float_parsing",
        "bool_type",
        "bool_parsing",
        "list_type",
        "dict_type",
        "model_type",
        "model_attributes_type",
    }
)
_DATE_ERRORS = frozenset({"date_type", "date_parsing", "date_from_datetime_parsing"})


def _field_label(loc: Sequence[int | str]) -> str:
    parts = [str(part) for part in loc]
    if parts and parts[0] in _LOCATION_PREFIXES:
        parts = parts[1:]
    return ".".join(parts)[:_MAX_FIELD_LABEL]


def _message_pt(error: Any) -> str:
    """Traduz um erro do Pydantic para texto curto em pt-BR, sem `input` nem `ctx` cru."""
    err_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    if err_type in ("value_error", "assertion_error"):
        msg = str(error.get("msg", ""))
        for prefix in _CUSTOM_PREFIXES:
            msg = msg.removeprefix(prefix)
        return msg or "valor inválido."
    if err_type == "missing":
        return "campo obrigatório."
    if err_type == "extra_forbidden":
        return "campo não permitido."
    if err_type in ("literal_error", "enum"):
        expected = str(ctx.get("expected", "")).replace(" or ", " ou ")
        return f"valor inválido; valores aceitos: {expected}." if expected else "valor inválido."
    if err_type in _DATE_ERRORS:
        return "data inválida; use o formato AAAA-MM-DD."
    if err_type in _TYPE_ERRORS:
        return "tipo de valor inválido."
    if err_type == "too_short":
        return f"tamanho abaixo do mínimo ({ctx.get('min_length', '?')})."
    if err_type == "too_long":
        return f"tamanho acima do máximo ({ctx.get('max_length', '?')})."
    if err_type in ("greater_than_equal", "greater_than"):
        limit = ctx.get("ge", ctx.get("gt", "?"))
        return f"valor abaixo do mínimo permitido ({limit})."
    if err_type in ("less_than_equal", "less_than"):
        limit = ctx.get("le", ctx.get("lt", "?"))
        return f"valor acima do máximo permitido ({limit})."
    if err_type == "json_invalid":
        return "JSON inválido."
    return "valor inválido."


def format_validation_errors(errors: Sequence[Any]) -> str:
    """Junta os erros de entrada numa mensagem legível, uma parte por campo (RF-13)."""
    parts: list[str] = []
    for error in errors:
        label = _field_label(error.get("loc", ()))
        if error.get("type") == "json_invalid":
            label = ""
        message = _message_pt(error)
        part = f"Campo `{label}`: {message}" if label else message
        if part not in parts:
            parts.append(part)
    return " ".join(parts) or "Requisição inválida."


def register_exception_handlers(app: FastAPI) -> None:
    """Registra handlers que traduzem `DomainError` e erros de entrada em 404, 409 e 422."""

    @app.exception_handler(NotFoundError)
    async def handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        body = ErrorResponse(detail=str(exc))
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=body.model_dump())

    @app.exception_handler(MockExamRefusedDomainError)
    async def handle_mock_exam_refused(
        _request: Request,
        exc: MockExamRefusedDomainError,
    ) -> JSONResponse:
        body = MockExamRefusedError(
            detail=str(exc),
            reason=exc.reason,
            shortages=[
                DomainShortage(domain=cast(DomainId, dom), missing=missing)
                for dom, missing in exc.shortages
            ],
        )
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=body.model_dump())

    @app.exception_handler(ConflictError)
    async def handle_conflict(_request: Request, exc: ConflictError) -> JSONResponse:
        body = ErrorResponse(detail=str(exc))
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=body.model_dump())

    @app.exception_handler(ValidationError)
    async def handle_validation(_request: Request, exc: ValidationError) -> JSONResponse:
        body = ErrorResponse(detail=str(exc))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=body.model_dump(),
        )

    # O 422 padrão do FastAPI ecoa `input` e `ctx` (dados do usuário e internos) e vem em
    # inglês; aqui sai no mesmo formato `ErrorResponse` dos demais erros (RF-13).
    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        body = ErrorResponse(detail=format_validation_errors(exc.errors()))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=body.model_dump(),
        )
