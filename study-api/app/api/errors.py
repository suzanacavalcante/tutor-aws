"""Mapeamento de erros de domínio para respostas HTTP padronizadas (RF-13, issue #14)."""

from typing import cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.schemas import DomainShortage, ErrorResponse, MockExamRefusedError
from app.domain.errors import (
    ConflictError,
    MockExamRefusedDomainError,
    NotFoundError,
    ValidationError,
)
from app.domain.exam_spec import DomainId


def register_exception_handlers(app: FastAPI) -> None:
    """Registra handlers que traduzem `DomainError` em 404, 409 e 422 sem detalhes internos."""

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
