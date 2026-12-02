"""Raiz de composição das dependências HTTP (ADR-0008).

Exceção documentada à regra 3: este módulo importa `infrastructure` para ligar
as portas de `application` aos adaptadores reais.
"""

from collections.abc import Callable, Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.application.ports import Clock, DatabaseHealthChecker, UnitOfWork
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
