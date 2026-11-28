"""Mapeamento de erros de domínio para respostas HTTP padronizadas (RF-13, issue #14)."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.api.schemas import ErrorResponse
from app.domain.errors import ConflictError, NotFoundError, ValidationError


def register_exception_handlers(app: FastAPI) -> None:
    """Registra handlers que traduzem `DomainError` em 404, 409 e 422 sem detalhes internos."""

    @app.exception_handler(NotFoundError)
    async def handle_not_found(_request: Request, exc: NotFoundError) -> JSONResponse:
        body = ErrorResponse(detail=str(exc))
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=body.model_dump())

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
