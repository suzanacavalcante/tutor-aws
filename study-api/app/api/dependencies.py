"""Raiz de composição das dependências HTTP (ADR-0008).

Exceção documentada à regra 3: este módulo importa `infrastructure` para ligar
as portas de `application` aos adaptadores reais.
"""

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.application.ports import DatabaseHealthChecker
from app.infrastructure.db import SQLAlchemyHealthChecker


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
