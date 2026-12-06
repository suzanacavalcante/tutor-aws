"""Raiz de composição do mcp-server (porta 8002, streamable-http, issue #27)."""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from app.application.use_cases import StudyApiGateway
from app.config import Settings, get_settings
from app.infrastructure.study_api_client import HttpxStudyApiClient
from app.logging import configure_logging
from app.mcp.server import create_mcp_server

logger = logging.getLogger("mcp_server.main")


def build_server(settings: Settings | None = None) -> FastMCP:
    """Monta cliente HTTP resiliente, gateway da aplicação e servidor FastMCP."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    client = HttpxStudyApiClient(cfg)
    gateway = StudyApiGateway(client)
    return create_mcp_server(gateway, settings=cfg)


def create_asgi_app(settings: Settings | None = None) -> object:
    """Factory ASGI para execução via `uvicorn --factory app.main:create_asgi_app`."""
    return build_server(settings).streamable_http_app()


def main() -> None:
    """Sobe o servidor FastMCP sobre `streamable-http` na porta configurada (padrão 8002)."""
    cfg = get_settings()
    server = build_server(cfg)
    logger.info("mcp-server starting", extra={"port": cfg.port, "transport": "streamable-http"})
    server.run(transport="streamable-http")


if __name__ == "__main__":
    main()
