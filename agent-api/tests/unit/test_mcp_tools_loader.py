"""Testes da carga das tools MCP com retry/backoff e chamadas fora do laço do LLM (#32).

Todos os testes rodam 100% sem rede externa, usando um servidor `FastMCP` real em processo
via `httpx.ASGITransport` (protocolo `streamable-http` real).
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from mcp.server.fastmcp import FastMCP
from pydantic import ValidationError

from app.api.app import TOOLS_NOT_LOADED_DETAIL, create_app
from app.config import Settings
from app.domain.mcp import (
    MCPToolCallError,
    MCPToolNotFoundError,
    MCPToolsNotLoadedError,
    calculate_backoff_seconds,
    parse_mcp_tool_result,
)
from app.infrastructure.mcp_client import MCPToolManager


class SwitchableASGITransport(httpx.AsyncBaseTransport):
    """Transporte ASGI que permite simular MCP fora do ar, atrasado ou reiniciando."""

    def __init__(self, asgi_app: Any, *, online: bool = True) -> None:
        self._inner = httpx.ASGITransport(app=asgi_app)
        self.online = online
        self.fail_next_calls = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if not self.online:
            raise httpx.ConnectError("MCP server offline (simulado)", request=request)
        if self.fail_next_calls > 0:
            self.fail_next_calls -= 1
            raise httpx.ConnectError("MCP server reiniciando (simulado)", request=request)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


def _build_fake_mcp_server(*, include_tools: bool = True) -> FastMCP:
    server = FastMCP("fake-tutor-mcp", stateless_http=True, json_response=True)

    if include_tools:

        @server.tool()
        async def get_progress(user_id: str) -> dict[str, Any]:
            return {
                "user_id": user_id,
                "readiness": 0.68,
                "queue_preview": [{"question_id": "q-1", "box": 2}],
                "mock_history": [],
                "server_time": "2026-12-08T12:00:00Z",
            }

        @server.tool()
        async def submit_mock_exam(
            user_id: str,
            mock_exam_id: str,
            answers: list[dict[str, Any]],
            finish_mode: str = "manual",
        ) -> dict[str, Any]:
            return {
                "user_id": user_id,
                "mock_exam_id": mock_exam_id,
                "finish_mode": finish_mode,
                "submitted_count": len(answers),
                "score": 780,
                "passed": True,
            }

    return server


def _make_httpx_factory(transport: SwitchableASGITransport):
    def factory(headers: Any = None, timeout: Any = None, auth: Any = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=transport,
            headers=headers,
            timeout=timeout,
            auth=auth,
        )

    return factory


def _test_settings() -> Settings:
    return Settings(
        MCP_SERVER_URL="http://127.0.0.1:8002/mcp",
        MCP_STARTUP_INITIAL_BACKOFF_SECONDS=0.02,
        MCP_STARTUP_MAX_BACKOFF_SECONDS=0.08,
        MCP_REQUEST_TIMEOUT_SECONDS=5.0,
        MCP_SSE_READ_TIMEOUT_SECONDS=5.0,
    )


async def _wait_until(predicate, *, timeout: float = 3.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("Condição não atingida dentro do prazo.")


@asynccontextmanager
async def _running_app(app: Any):
    """Executa o lifespan do FastAPI e devolve um `httpx.AsyncClient` em processo."""
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        yield client


# --- Testes puros de domínio e configuração ---


def test_backoff_exponencial_com_teto() -> None:
    assert calculate_backoff_seconds(1, initial_seconds=1.0, max_seconds=10.0) == 1.0
    assert calculate_backoff_seconds(2, initial_seconds=1.0, max_seconds=10.0) == 2.0
    assert calculate_backoff_seconds(3, initial_seconds=1.0, max_seconds=10.0) == 4.0
    assert calculate_backoff_seconds(4, initial_seconds=1.0, max_seconds=10.0) == 8.0
    assert calculate_backoff_seconds(5, initial_seconds=1.0, max_seconds=10.0) == 10.0
    assert calculate_backoff_seconds(20, initial_seconds=1.0, max_seconds=10.0) == 10.0


def test_backoff_valida_argumentos() -> None:
    with pytest.raises(ValueError):
        calculate_backoff_seconds(0, initial_seconds=1.0, max_seconds=10.0)
    with pytest.raises(ValueError):
        calculate_backoff_seconds(1, initial_seconds=0.0, max_seconds=10.0)


def test_parse_mcp_tool_result_formatos_suportados() -> None:
    assert parse_mcp_tool_result({"ok": True}) == {"ok": True}
    assert parse_mcp_tool_result('{"score": 820}') == {"score": 820}
    assert parse_mcp_tool_result([{"type": "text", "text": '{"readiness": 0.75}'}]) == {
        "readiness": 0.75
    }

    for invalid in ("", "   ", "nao-json", "[1, 2, 3]", 123, []):
        with pytest.raises(MCPToolCallError):
            parse_mcp_tool_result(invalid)


def test_config_valida_mcp_server_url() -> None:
    s = Settings(MCP_SERVER_URL="https://mcp.internal:8002/mcp")
    assert s.mcp_server_url == "https://mcp.internal:8002/mcp"

    with pytest.raises(ValidationError):
        Settings(MCP_SERVER_URL="ftp://mcp.internal:8002/mcp")

    with pytest.raises(ValidationError):
        Settings(MCP_SERVER_URL="http:///mcp")


# --- Testes integrados em processo (FastMCP real via ASGITransport, sem rede) ---


def test_startup_sucesso_imediato_e_chamadas_fora_do_laco_do_llm() -> None:
    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        asgi_mcp = fake_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=True)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )
        app = create_app(settings=_test_settings(), mcp_tools=manager)

        async with fake_mcp.session_manager.run(), _running_app(app) as client:
            await _wait_until(lambda: manager.tools_loaded)

            health = await client.get("/health")
            assert health.status_code == 200
            health_body = health.json()
            assert health_body["status"] == "ok"
            assert health_body["tools_loaded"] is True
            assert health_body["tools_count"] == 2
            assert "dependencies" in health_body

            # Tools prontas para o grafo LangGraph
            tool_names = {tool.name for tool in manager.get_tools()}
            assert tool_names == {"get_progress", "submit_mock_exam"}

            # Chamada direta de get_progress via HTTP GET /progress/{user_id} (ADR-0012)
            progress = await client.get("/progress/user-42")
            assert progress.status_code == 200
            body = progress.json()
            assert body["user_id"] == "user-42"
            assert body["readiness"] == 0.68
            assert body["server_time"] == "2026-12-08T12:00:00Z"

            # Chamada direta de submit_mock_exam fora do laço do LLM (ADR-0014)
            mock_result = await manager.call_tool(
                "submit_mock_exam",
                {
                    "user_id": "user-42",
                    "mock_exam_id": "exam-1",
                    "answers": [{"question_id": "q-1", "selected": ["A"]}],
                    "finish_mode": "auto",
                },
            )
            assert mock_result["mock_exam_id"] == "exam-1"
            assert mock_result["finish_mode"] == "auto"
            assert mock_result["submitted_count"] == 1
            assert mock_result["passed"] is True

            # Tool inexistente levanta MCPToolNotFoundError
            with pytest.raises(MCPToolNotFoundError):
                await manager.call_tool("tool_inexistente", {})

    asyncio.run(run())


def test_mcp_atrasado_api_sobe_503_e_depois_carrega(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="agent_api.mcp")

    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        asgi_mcp = fake_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=False)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )
        app = create_app(settings=_test_settings(), mcp_tools=manager)

        async with fake_mcp.session_manager.run(), _running_app(app) as client:
            # Aguarda pelo menos 2 tentativas falhas enquanto o MCP está fora
            await _wait_until(lambda: manager.status.attempts >= 2)

            health_before = await client.get("/health")
            assert health_before.status_code == 200
            assert health_before.json()["tools_loaded"] is False
            assert health_before.json()["status"] == "degraded"

            # /chat e /progress retornam 503 com mensagem clara (D-20, ADR-0012)
            chat_resp = await client.post("/chat", json={"message": "olá"})
            assert chat_resp.status_code == 503
            assert chat_resp.json()["detail"] == TOOLS_NOT_LOADED_DETAIL

            progress_resp = await client.get("/progress/user-99")
            assert progress_resp.status_code == 503
            assert progress_resp.json()["detail"] == TOOLS_NOT_LOADED_DETAIL

            with pytest.raises(MCPToolsNotLoadedError):
                manager.get_tools()

            # Agora o MCP sobe; o retry em segundo plano deve carregar as tools
            transport.online = True
            await _wait_until(lambda: manager.tools_loaded)

            health_after = await client.get("/health")
            assert health_after.status_code == 200
            assert health_after.json()["tools_loaded"] is True
            assert health_after.json()["status"] == "ok"

            progress_after = await client.get("/progress/user-99")
            assert progress_after.status_code == 200
            assert progress_after.json()["user_id"] == "user-99"

    asyncio.run(run())

    messages = [record.getMessage() for record in caplog.records]
    assert "mcp tools load failed" in messages
    assert "mcp tools retry scheduled" in messages
    assert "mcp tools loaded" in messages


def test_mcp_nunca_sobe_nao_bloqueia_e_encerra_limpo() -> None:
    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        asgi_mcp = fake_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=False)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )
        app = create_app(settings=_test_settings(), mcp_tools=manager)

        async with fake_mcp.session_manager.run(), _running_app(app) as client:
            await _wait_until(lambda: manager.status.attempts >= 3)

            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json()["tools_loaded"] is False
            assert manager.status.last_error_type is not None

            assert (await client.post("/chat", json={"message": "oi"})).status_code == 503
            assert (await client.get("/progress/user-1")).status_code == 503

        # Após sair do lifespan, a tarefa de startup foi cancelada sem erro
        assert manager.tools_loaded is False

    asyncio.run(run())


def test_reconexao_transparente_quando_mcp_falha_no_primeiro_uso() -> None:
    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        asgi_mcp = fake_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=True)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )

        async with fake_mcp.session_manager.run():
            manager.start()
            try:
                await _wait_until(lambda: manager.tools_loaded)
                attempts_before = manager.status.attempts

                # Simula falha transitória na primeira chamada (ex.: restart do mcp-server)
                transport.fail_next_calls = 1
                result = await manager.call_tool("get_progress", {"user_id": "user-restart"})
                assert result["user_id"] == "user-restart"
                assert manager.tools_loaded is True
                assert manager.status.attempts == attempts_before + 1
            finally:
                await manager.stop()

    asyncio.run(run())


def test_queda_persistente_reativa_retry_e_volta_para_503_ate_recuperar() -> None:
    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        asgi_mcp = fake_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=True)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )
        app = create_app(settings=_test_settings(), mcp_tools=manager)

        async with fake_mcp.session_manager.run(), _running_app(app) as client:
            await _wait_until(lambda: manager.tools_loaded)

            # Derruba o servidor MCP depois de carregado
            transport.online = False
            resp_down = await client.get("/progress/user-down")
            assert resp_down.status_code == 503
            assert manager.tools_loaded is False

            health_down = await client.get("/health")
            assert health_down.json()["tools_loaded"] is False

            # Sobe novamente: a tarefa de retry reativada recupera automaticamente
            transport.online = True
            await _wait_until(lambda: manager.tools_loaded)

            resp_up = await client.get("/progress/user-down")
            assert resp_up.status_code == 200
            assert resp_up.json()["user_id"] == "user-down"

    asyncio.run(run())


def test_servidor_mcp_sem_tools_nao_marca_tools_loaded() -> None:
    async def run() -> None:
        empty_mcp = _build_fake_mcp_server(include_tools=False)
        asgi_mcp = empty_mcp.streamable_http_app()
        transport = SwitchableASGITransport(asgi_mcp, online=True)
        manager = MCPToolManager(
            _test_settings(),
            httpx_client_factory=_make_httpx_factory(transport),
        )

        async with empty_mcp.session_manager.run():
            loaded = await manager.reload()
            assert loaded is False
            assert manager.tools_loaded is False
            assert manager.status.last_error_type == "RuntimeError"

    asyncio.run(run())
