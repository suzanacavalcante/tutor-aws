"""Ponto de entrada e raiz de composição da study-api (ADR-0008, issue #12)."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import Engine

from app.api.errors import register_exception_handlers
from app.api.middleware import CorrelationIdMiddleware
from app.api.routers.health import router as health_router
from app.api.routers.mock_exams import router as mock_exams_router
from app.api.routers.progress import router as progress_router
from app.api.routers.study import router as study_router
from app.api.routers.topics import router as topics_router
from app.api.routers.users import router as users_router
from app.application.ports import Clock
from app.config import Settings, get_settings
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import (
    SQLAlchemyHealthChecker,
    create_db_engine,
    create_session_factory,
    init_db,
)
from app.infrastructure.seed import DEFAULT_SEED_PATH, load_seed
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork
from app.logging import configure_logging

logger = logging.getLogger("study_api.startup")


def create_app(
    settings: Settings | None = None,
    *,
    engine: Engine | None = None,
    clock: Clock | None = None,
    seed_path: Path | None = DEFAULT_SEED_PATH,
    load_seed_on_startup: bool = True,
) -> FastAPI:
    """Cria e compõe a aplicação FastAPI da study-api."""
    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    db_engine = engine or create_db_engine(app_settings.database_url)
    owns_engine = engine is None
    session_factory = create_session_factory(db_engine)
    health_checker = SQLAlchemyHealthChecker(db_engine)
    app_clock = clock or SystemClock()

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
        init_db(fastapi_app.state.engine)
        if load_seed_on_startup and seed_path is not None and seed_path.exists():
            fastapi_app.state.seed_report = load_seed(
                fastapi_app.state.session_factory,
                seed_path=seed_path,
            )
        logger.info("study-api started")
        try:
            yield
        finally:
            if owns_engine:
                fastapi_app.state.engine.dispose()

    fastapi_app = FastAPI(
        title="Tutor AWS - Study API",
        version="0.1.0",
        lifespan=lifespan,
    )
    fastapi_app.state.settings = app_settings
    fastapi_app.state.engine = db_engine
    fastapi_app.state.session_factory = session_factory
    fastapi_app.state.health_checker = health_checker
    fastapi_app.state.uow_factory = lambda: SQLAlchemyUnitOfWork(session_factory)
    fastapi_app.state.clock = app_clock

    fastapi_app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(fastapi_app)
    fastapi_app.include_router(health_router)
    fastapi_app.include_router(users_router)
    fastapi_app.include_router(topics_router)
    fastapi_app.include_router(study_router)
    fastapi_app.include_router(mock_exams_router)
    fastapi_app.include_router(progress_router)

    return fastapi_app


app = create_app()
