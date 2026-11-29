"""Engine e sessão SQLAlchemy 2 (issue #12).

Usa o mesmo código para SQLite em memória nos testes e PostgreSQL em produção.
"""

import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

logger = logging.getLogger("study_api.db")

# Limites curtos para o /health responder 503 rápido e o startup falhar em tempo limitado.
CONNECT_TIMEOUT_SECONDS = 3
HEALTH_STATEMENT_TIMEOUT_MS = 2000


class Base(DeclarativeBase):
    """Base declarativa para os modelos ORM da study-api (F1-03)."""


def create_db_engine(database_url: str) -> Engine:
    """Cria o engine SQLAlchemy adequado para SQLite (testes) ou PostgreSQL."""
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            return create_engine(
                database_url,
                connect_args=connect_args,
                poolclass=StaticPool,
            )
        return create_engine(database_url, connect_args=connect_args)

    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Cria a fábrica de sessões SQLAlchemy 2."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Cria as tabelas registradas em `Base.metadata` (idempotente)."""
    Base.metadata.create_all(bind=engine)


class SQLAlchemyHealthChecker:
    """Implementação de `DatabaseHealthChecker` usando o engine SQLAlchemy."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def is_healthy(self) -> bool:
        try:
            with self._engine.connect() as conn:
                if conn.dialect.name == "postgresql":
                    # SET LOCAL vale só para a transação da checagem; o valor é constante interna.
                    conn.execute(
                        text(f"SET LOCAL statement_timeout = {HEALTH_STATEMENT_TIMEOUT_MS}")
                    )
                conn.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError as exc:
            # Só o tipo do erro: a mensagem do driver pode conter host, usuário ou URL.
            logger.warning(
                "database health check failed",
                extra={"error_type": type(exc).__name__},
            )
            return False
