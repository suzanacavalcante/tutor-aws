"""Fixtures compartilhadas dos testes da study-api (issue #12)."""

import os
from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

# DATABASE_URL é obrigatório (sem padrão); os testes usam SQLite em memória.
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from app.config import Settings  # noqa: E402
from app.infrastructure.db import create_db_engine, create_session_factory, init_db  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def settings() -> Settings:
    """Configurações de teste com SQLite em memória."""
    return Settings(
        database_url="sqlite:///:memory:",
        question_lang="en",
        tutor_lang="pt-BR",
        log_level="INFO",
    )


@pytest.fixture()
def db_engine(settings: Settings) -> Generator[Engine, None, None]:
    """Engine SQLite em memória isolado por teste."""
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Generator[Session, None, None]:
    """Sessão SQLAlchemy isolada por teste."""
    session_factory = create_session_factory(db_engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def app(settings: Settings, db_engine: Engine) -> FastAPI:
    """Aplicação FastAPI montada com o banco de teste em memória."""
    return create_app(settings=settings, engine=db_engine)


@pytest.fixture()
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    """Cliente HTTP de teste com ciclo de vida (lifespan) ativo."""
    with TestClient(app) as test_client:
        yield test_client
