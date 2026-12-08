"""Aplicação FastAPI da agent-api com lifespan não bloqueante das tools MCP (#32).

Os contratos completos de `/chat`, `/history`, tradução de erros do `/progress` e tarefa
periódica de simulado entram na #34; aqui entram o `lifespan` de carga das tools MCP, o
`/health` com `tools_loaded`, o 503 em `/chat` e `/progress/{user_id}` enquanto as tools
não carregam (D-20, RNF-10) e a chamada direta a `get_progress` fora do laço do LLM (ADR-0012).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, status

from app.application.ports import MCPToolProvider
from app.config import Settings, get_settings
from app.domain.mcp import MCPToolCallError, MCPToolNotFoundError, MCPToolsNotLoadedError
from app.infrastructure.mcp_client import MCPToolManager
from app.logging import configure_logging

TOOLS_NOT_LOADED_DETAIL = (
    "Ferramentas do tutor ainda estão sendo carregadas. Tente novamente em instantes."
)
MCP_UNAVAILABLE_DETAIL = (
    "Serviço de ferramentas de estudo temporariamente indisponível. Tente novamente em instantes."
)

ChatHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


def create_app(
    *,
    settings: Settings | None = None,
    mcp_tools: MCPToolProvider | None = None,
    chat_handler: ChatHandler | None = None,
    configure_logs: bool = False,
) -> FastAPI:
    """Fábrica da aplicação FastAPI com dependências injetáveis para testes sem rede."""
    resolved_settings = settings or get_settings()
    if configure_logs:
        configure_logging(resolved_settings.log_level)
    resolved_mcp: MCPToolProvider = mcp_tools or MCPToolManager(resolved_settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved_settings
        app.state.mcp_tools = resolved_mcp
        resolved_mcp.start()
        try:
            yield
        finally:
            await resolved_mcp.stop()

    app = FastAPI(title="Tutor AWS — Agent API", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved_settings
    app.state.mcp_tools = resolved_mcp

    @app.get("/health")
    async def health() -> dict[str, Any]:
        mcp_status = resolved_mcp.status
        return {
            "status": "ok" if mcp_status.tools_loaded else "degraded",
            "tools_loaded": mcp_status.tools_loaded,
            "tools_count": len(mcp_status.tool_names),
        }

    @app.get("/progress/{user_id}")
    async def get_progress(user_id: str) -> dict[str, Any]:
        if not resolved_mcp.tools_loaded:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            )
        try:
            return await resolved_mcp.call_tool("get_progress", {"user_id": user_id})
        except MCPToolsNotLoadedError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            ) from exc
        except (MCPToolCallError, MCPToolNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=MCP_UNAVAILABLE_DETAIL,
            ) from exc

    @app.post("/chat")
    async def chat(payload: dict[str, Any]) -> dict[str, Any]:
        if not resolved_mcp.tools_loaded:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            )
        if chat_handler is None:
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Fluxo de chat ainda não configurado.",
            )
        return await chat_handler(payload)

    return app
