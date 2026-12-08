"""Cliente e carregador de tools MCP com retry/backoff no startup (ADR-0012, ADR-0014, #32).

Usa `langchain-mcp-adapters` (`MultiServerMCPClient`, transporte `streamable_http`) tanto para
fornecer as tools ao grafo LangGraph (`get_tools`) quanto para invocação direta fora do laço
do LLM (`call_tool`, ex.: `get_progress` e `submit_mock_exam`).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.config import Settings
from app.domain.mcp import (
    MCPServerStatus,
    MCPToolCallError,
    MCPToolNotFoundError,
    MCPToolsNotLoadedError,
    calculate_backoff_seconds,
    parse_mcp_tool_result,
)

logger = logging.getLogger("agent_api.mcp")

SleepFn = Callable[[float], Awaitable[None]]


def _root_error_type(exc: BaseException) -> str:
    """Extrai o nome do tipo da causa raiz (desembrulha `ExceptionGroup` do AnyIO)."""
    current: BaseException = exc
    while isinstance(current, BaseExceptionGroup) and current.exceptions:
        current = current.exceptions[0]
    return type(current).__name__


class MCPToolManager:
    """Gerencia a carga não bloqueante, prontidão (`tools_loaded`) e chamadas diretas ao MCP.

    Estratégia de reconexão/recarga se o `mcp-server` reiniciar:
    - O `MultiServerMCPClient` abre uma sessão `streamable_http` nova por chamada de tool.
    - Se `call_tool` falhar, o gerenciador executa uma recarga única sob `asyncio.Lock`
      (*single-flight*) e repete a chamada uma vez; se a recarga também falhar, marca
      `tools_loaded = False`, reativa a tarefa de retry em segundo plano e levanta
      `MCPToolCallError` (503 na borda HTTP).
    """

    def __init__(
        self,
        settings: Settings,
        *,
        server_name: str = "study",
        httpx_client_factory: Callable[..., Any] | None = None,
        sleep_fn: SleepFn | None = None,
    ) -> None:
        self._settings = settings
        self._server_name = server_name
        self._httpx_client_factory = httpx_client_factory
        self._sleep: SleepFn = sleep_fn or asyncio.sleep

        self._tools: list[Any] = []
        self._tools_by_name: dict[str, Any] = {}
        self._tools_loaded: bool = False
        self._attempts: int = 0
        self._last_error_type: str | None = None

        self._reload_lock = asyncio.Lock()
        self._startup_task: asyncio.Task[None] | None = None
        self._stopped: bool = False

    @property
    def tools_loaded(self) -> bool:
        return self._tools_loaded

    @property
    def status(self) -> MCPServerStatus:
        return MCPServerStatus(
            tools_loaded=self._tools_loaded,
            tool_names=tuple(self._tools_by_name.keys()),
            attempts=self._attempts,
            last_error_type=self._last_error_type,
        )

    def _build_client(self) -> MultiServerMCPClient:
        connection: dict[str, Any] = {
            "transport": "streamable_http",
            "url": self._settings.mcp_server_url,
            "timeout": timedelta(seconds=self._settings.mcp_request_timeout_seconds),
            "sse_read_timeout": timedelta(seconds=self._settings.mcp_sse_read_timeout_seconds),
        }
        if self._httpx_client_factory is not None:
            connection["httpx_client_factory"] = self._httpx_client_factory
        return MultiServerMCPClient({self._server_name: connection})

    async def _fetch_tools_once(self) -> list[Any]:
        client = self._build_client()
        tools = await asyncio.wait_for(
            client.get_tools(server_name=self._server_name),
            timeout=self._settings.mcp_request_timeout_seconds,
        )
        if not tools:
            raise RuntimeError("Servidor MCP não retornou nenhuma tool.")
        return list(tools)

    async def reload(self) -> bool:
        """Tenta recarregar as tools sob lock (*single-flight*). Nunca propaga exceção."""
        async with self._reload_lock:
            self._attempts += 1
            attempt = self._attempts
            try:
                tools = await self._fetch_tools_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                error_type = _root_error_type(exc)
                self._tools = []
                self._tools_by_name = {}
                self._tools_loaded = False
                self._last_error_type = error_type
                logger.warning(
                    "mcp tools load failed",
                    extra={
                        "attempt": attempt,
                        "error_type": error_type,
                        "tools_loaded": False,
                    },
                )
                return False

            self._tools = tools
            self._tools_by_name = {tool.name: tool for tool in tools}
            self._tools_loaded = True
            self._last_error_type = None
            logger.info(
                "mcp tools loaded",
                extra={
                    "attempt": attempt,
                    "tools_count": len(tools),
                    "tool_names": sorted(self._tools_by_name.keys()),
                    "tools_loaded": True,
                },
            )
            return True

    def start(self) -> None:
        """Inicia a carga em segundo plano sem bloquear a subida da API."""
        self._stopped = False
        self._ensure_startup_task()

    def _ensure_startup_task(self) -> None:
        if self._stopped:
            return
        if self._startup_task is not None and not self._startup_task.done():
            return
        self._startup_task = asyncio.create_task(
            self._startup_loop(),
            name="agent-api-mcp-tools-loader",
        )

    async def _startup_loop(self) -> None:
        loop_attempt = 0
        while not self._stopped and not self._tools_loaded:
            loop_attempt += 1
            loaded = await self.reload()
            if loaded or self._stopped:
                return
            delay = calculate_backoff_seconds(
                loop_attempt,
                initial_seconds=self._settings.mcp_startup_initial_backoff_seconds,
                max_seconds=self._settings.mcp_startup_max_backoff_seconds,
            )
            logger.info(
                "mcp tools retry scheduled",
                extra={
                    "attempt": self._attempts,
                    "next_retry_seconds": delay,
                },
            )
            await self._sleep(delay)

    async def stop(self) -> None:
        """Cancela a tarefa de carga em segundo plano no encerramento da aplicação."""
        self._stopped = True
        task = self._startup_task
        self._startup_task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    def get_tools(self) -> list[Any]:
        """Devolve as tools carregadas para o grafo LangGraph."""
        if not self._tools_loaded:
            raise MCPToolsNotLoadedError("Tools MCP ainda não foram carregadas.")
        return list(self._tools)

    async def _invoke_tool(self, tool: Any, arguments: dict[str, Any]) -> dict[str, Any]:
        raw = await asyncio.wait_for(
            tool.ainvoke(arguments),
            timeout=self._settings.mcp_request_timeout_seconds,
        )
        return parse_mcp_tool_result(raw)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Invoca uma tool MCP diretamente fora do laço do LLM (ADR-0012, ADR-0014)."""
        if not self._tools_loaded:
            raise MCPToolsNotLoadedError("Tools MCP ainda não foram carregadas.")

        tool = self._tools_by_name.get(tool_name)
        if tool is None:
            raise MCPToolNotFoundError(f"Tool MCP '{tool_name}' não encontrada.")

        try:
            return await self._invoke_tool(tool, arguments)
        except asyncio.CancelledError:
            raise
        except MCPToolCallError:
            raise
        except Exception as first_exc:
            error_type = _root_error_type(first_exc)
            logger.warning(
                "mcp direct tool call failed; attempting reload",
                extra={
                    "tool_name": tool_name,
                    "error_type": error_type,
                },
            )

        reloaded = await self.reload()
        if not reloaded:
            self._ensure_startup_task()
            raise MCPToolCallError(
                f"Falha ao executar tool MCP '{tool_name}' e ao reconectar ao servidor MCP."
            )

        refreshed_tool = self._tools_by_name.get(tool_name)
        if refreshed_tool is None:
            raise MCPToolNotFoundError(f"Tool MCP '{tool_name}' não encontrada após recarga.")

        try:
            return await self._invoke_tool(refreshed_tool, arguments)
        except asyncio.CancelledError:
            raise
        except MCPToolCallError:
            raise
        except Exception as retry_exc:
            retry_error_type = _root_error_type(retry_exc)
            logger.warning(
                "mcp direct tool call failed after reload",
                extra={
                    "tool_name": tool_name,
                    "error_type": retry_error_type,
                },
            )
            raise MCPToolCallError(
                f"Falha ao executar tool MCP '{tool_name}' após recarga."
            ) from retry_exc
