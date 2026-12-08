"""Cliente e carregador de tools MCP com retry/backoff no startup (ADR-0012, ADR-0014, #32).

Usa `langchain-mcp-adapters` (`MultiServerMCPClient`, transporte `streamable_http`) tanto para
fornecer as tools ao grafo LangGraph (`get_tools`) quanto para invocação direta fora do laço
do LLM (`call_tool`, ex.: `get_progress` e `submit_mock_exam`).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient
from mcp.shared.exceptions import McpError
from mcp.types import CONNECTION_CLOSED

from app.config import Settings
from app.domain.mcp import (
    READ_ONLY_TOOLS,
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


def _is_transport_error(exc: BaseException) -> bool:
    """Distingue falha de transporte/timeout de erro devolvido pela própria tool."""
    if isinstance(exc, BaseExceptionGroup):
        return any(_is_transport_error(inner) for inner in exc.exceptions)
    if isinstance(exc, McpError):
        return exc.error.code in (CONNECTION_CLOSED, httpx.codes.REQUEST_TIMEOUT)
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.is_server_error
    return isinstance(exc, (httpx.TransportError, TimeoutError, ConnectionError))


class MCPToolManager:
    """Gerencia a carga não bloqueante, prontidão (`tools_loaded`) e chamadas diretas ao MCP.

    Estratégia de reconexão/recarga se o `mcp-server` reiniciar:
    - O `MultiServerMCPClient` abre uma sessão `streamable_http` nova por chamada de tool.
    - Falha de transporte ou timeout em `call_tool` dispara uma recarga; chamadas concorrentes
      aguardam a mesma recarga (*single-flight*). Se ela falhar, marca `tools_loaded = False`
      e reativa o retry em segundo plano.
    - Só tools de `READ_ONLY_TOOLS` são repetidas (uma vez). Uma escrita pode ter sido executada
      com a resposta perdida, então levanta `MCPToolCallError` sem repetir (P-03).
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

        self._reload_task: asyncio.Task[bool] | None = None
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
        """Recarrega as tools; quem chega durante uma recarga recebe o resultado dela.

        Nunca propaga erro da carga.
        """
        task = self._reload_task
        if task is None or task.done():
            task = asyncio.create_task(self._load_tools(), name="agent-api-mcp-reload")
            self._reload_task = task
        # shield: cancelar um chamador não pode cancelar a recarga dos demais
        return await asyncio.shield(task)

    async def _load_tools(self) -> bool:
        self._attempts += 1
        attempt = self._attempts
        try:
            tools = await self._fetch_tools_once()
        except Exception as exc:
            error_type = _root_error_type(exc)
            was_loaded = self._tools_loaded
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
            # aqui e não no chamador: ele pode ter sido cancelado enquanto esperava a recarga
            if was_loaded:
                self._ensure_startup_task(failed_attempts=1)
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

    def _ensure_startup_task(self, *, failed_attempts: int = 0) -> None:
        if self._stopped:
            return
        if self._startup_task is not None and not self._startup_task.done():
            return
        self._startup_task = asyncio.create_task(
            self._startup_loop(failed_attempts),
            name="agent-api-mcp-tools-loader",
        )

    async def _startup_loop(self, failed_attempts: int) -> None:
        while not self._stopped and not self._tools_loaded:
            if failed_attempts:
                delay = calculate_backoff_seconds(
                    failed_attempts,
                    initial_seconds=self._settings.mcp_startup_initial_backoff_seconds,
                    max_seconds=self._settings.mcp_startup_max_backoff_seconds,
                )
                logger.info(
                    "mcp tools retry scheduled",
                    extra={"attempt": self._attempts, "next_retry_seconds": delay},
                )
                await self._sleep(delay)
                if self._stopped or self._tools_loaded:
                    return
            if await self.reload():
                return
            failed_attempts += 1

    async def stop(self) -> None:
        """Cancela as tarefas de carga no encerramento da aplicação."""
        self._stopped = True
        tasks = [t for t in (self._startup_task, self._reload_task) if t and not t.done()]
        self._startup_task = None
        self._reload_task = None
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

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
        except MCPToolCallError:
            raise
        except Exception as first_exc:
            transport_failure = _is_transport_error(first_exc)
            logger.warning(
                "mcp direct tool call failed",
                extra={
                    "tool_name": tool_name,
                    "error_type": _root_error_type(first_exc),
                    "transport_failure": transport_failure,
                },
            )
            if not transport_failure:
                raise MCPToolCallError(f"A tool MCP '{tool_name}' devolveu erro.") from first_exc

            if not await self.reload():
                raise MCPToolCallError(
                    f"Falha ao executar tool MCP '{tool_name}' e ao reconectar ao servidor MCP."
                ) from first_exc

            if tool_name not in READ_ONLY_TOOLS:
                raise MCPToolCallError(
                    f"Resultado incerto da tool MCP '{tool_name}'; a chamada não foi repetida."
                ) from first_exc

        refreshed_tool = self._tools_by_name.get(tool_name)
        if refreshed_tool is None:
            raise MCPToolNotFoundError(f"Tool MCP '{tool_name}' não encontrada após recarga.")

        try:
            return await self._invoke_tool(refreshed_tool, arguments)
        except MCPToolCallError:
            raise
        except Exception as retry_exc:
            logger.warning(
                "mcp direct tool call failed after reload",
                extra={"tool_name": tool_name, "error_type": _root_error_type(retry_exc)},
            )
            raise MCPToolCallError(
                f"Falha ao executar tool MCP '{tool_name}' após recarga."
            ) from retry_exc
