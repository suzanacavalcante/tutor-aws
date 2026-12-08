"""Entrypoint ASGI da agent-api para Uvicorn/Docker (porta 8000, #35)."""

from __future__ import annotations

from fastapi import FastAPI

from app.api.app import create_app


def create_asgi_app() -> FastAPI:
    """Fábrica ASGI usada pelo Uvicorn (`uvicorn --factory app.main:create_asgi_app`)."""
    return create_app(configure_logs=True)
