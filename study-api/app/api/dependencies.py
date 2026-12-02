"""Raiz de composição das dependências HTTP (ADR-0008).

Exceção documentada à regra 3: este módulo importa `infrastructure` para ligar
as portas de `application` aos adaptadores reais.
"""

from collections.abc import Callable, Generator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.application.ports import Clock, DatabaseHealthChecker, UnitOfWork
from app.domain.errors import NotFoundError
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import SQLAlchemyHealthChecker
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """Fornece uma sessão SQLAlchemy por requisição."""
    session_factory = request.app.state.session_factory
    session: Session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_health_checker(request: Request) -> DatabaseHealthChecker:
    """Fornece o verificador de saúde do banco de dados."""
    checker: DatabaseHealthChecker | None = getattr(request.app.state, "health_checker", None)
    if checker is not None:
        return checker
    return SQLAlchemyHealthChecker(request.app.state.engine)


def get_uow_factory(request: Request) -> Callable[[], UnitOfWork]:
    """Fornece a fábrica de `UnitOfWork` ligada à sessão SQLAlchemy da aplicação."""
    factory: Callable[[], UnitOfWork] | None = getattr(request.app.state, "uow_factory", None)
    if factory is not None:
        return factory
    return lambda: SQLAlchemyUnitOfWork(request.app.state.session_factory)


def get_clock(request: Request) -> Clock:
    """Fornece o relógio injetável da aplicação (RNF-15)."""
    clock: Clock | None = getattr(request.app.state, "clock", None)
    if clock is not None:
        return clock
    return SystemClock()


# Ids de caminho (uuid4 gerados pela API) nunca têm caracteres de controle. Um `NUL` chegaria ao
# driver do PostgreSQL e viraria 500; rejeitar aqui, antes do banco, mantém o 404 padronizado.
MAX_PATH_ID_LENGTH = 128


def is_valid_path_id(value: str) -> bool:
    """Diz se o id de caminho tem formato aceitavel: 1 a 128 caracteres imprimiveis."""
    # `isprintable` recusa NUL e demais caracteres de controle.
    return 0 < len(value) <= MAX_PATH_ID_LENGTH and value.isprintable()


def valid_user_id(user_id: str) -> str:
    if not is_valid_path_id(user_id):
        raise NotFoundError("Aluno não encontrado.")
    return user_id


def valid_mock_exam_id(mock_exam_id: str) -> str:
    if not is_valid_path_id(mock_exam_id):
        raise NotFoundError("Simulado não encontrado.")
    return mock_exam_id


UserIdPath = Annotated[str, Depends(valid_user_id)]
MockExamIdPath = Annotated[str, Depends(valid_mock_exam_id)]
