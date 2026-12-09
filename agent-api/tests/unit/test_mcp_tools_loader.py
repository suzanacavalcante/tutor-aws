"""Testes da carga das tools MCP com retry/backoff e chamadas fora do laço do LLM (#32).

Todos os testes rodam 100% sem rede externa: o servidor é o `create_mcp_server` do `mcp-server`
deste repositório (com gateway fake), em processo, via `httpx.ASGITransport`. Assim os nomes, os
schemas e a validação das tools são os reais.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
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
        self.lose_tool_responses = 0
        self.hang = False

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if not self.online:
            raise httpx.ConnectError("MCP server offline (simulado)", request=request)
        if self.fail_next_calls > 0:
            self.fail_next_calls -= 1
            raise httpx.ConnectError("MCP server reiniciando (simulado)", request=request)
        if self.hang:
            await asyncio.Event().wait()
        response = await self._inner.handle_async_request(request)
        if self.lose_tool_responses > 0 and _is_tool_call(request):
            # o servidor já executou a tool; só a resposta se perde (P-03)
            self.lose_tool_responses -= 1
            raise httpx.ReadError("resposta perdida (simulado)", request=request)
        return response

    async def aclose(self) -> None:
        await self._inner.aclose()


def _is_tool_call(request: httpx.Request) -> bool:
    return bool(request.content) and json.loads(request.content).get("method") == "tools/call"


def _load_real_create_mcp_server() -> Any:
    """Importa `create_mcp_server` do `mcp-server`, cujo pacote também se chama `app`."""

    def app_modules() -> dict[str, Any]:
        return {n: m for n, m in sys.modules.items() if n == "app" or n.startswith("app.")}

    saved = app_modules()
    for name in saved:
        del sys.modules[name]
    mcp_server_dir = str(Path(__file__).resolve().parents[3] / "mcp-server")
    sys.path.insert(0, mcp_server_dir)
    try:
        return importlib.import_module("app.mcp.server").create_mcp_server
    finally:
        sys.path.remove(mcp_server_dir)
        for name in app_modules():
            del sys.modules[name]
        sys.modules.update(saved)


create_real_mcp_server = _load_real_create_mcp_server()


class FakeStudyGateway:
    """Study API fake atrás do `mcp-server` real; registra cada execução."""

    def __init__(self) -> None:
        self.progress_calls: list[str] = []
        self.submissions: list[dict[str, Any]] = []
        self.progress_error: Exception | None = None

    def get_progress(self, user_id: str) -> dict[str, Any]:
        self.progress_calls.append(user_id)
        if self.progress_error is not None:
            raise self.progress_error
        return {
            "user_id": user_id,
            "readiness": 0.68,
            "queue_preview": [{"question_id": "q-1", "box": 2}],
            "mock_history": [],
            "server_time": "2026-12-08T12:00:00Z",
        }

    def submit_mock_exam(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: dict[str, list[str]],
        finish_mode: str = "manual",
    ) -> dict[str, Any]:
        self.submissions.append(
            {
                "user_id": user_id,
                "mock_exam_id": mock_exam_id,
                "answers": answers,
                "finish_mode": finish_mode,
            }
        )
        return {"mock_exam_id": mock_exam_id, "score": 780, "passed": True}


def _build_fake_mcp_server(gateway: FakeStudyGateway | None = None) -> FastMCP:
    return create_real_mcp_server(gateway or FakeStudyGateway())


def _submit_args(**overrides: Any) -> dict[str, Any]:
    return {
        "user_id": "user-42",
        "mock_exam_id": "exam-1",
        "answers": {"q-1": ["A"]},
        "finish_mode": "automatic",
        **overrides,
    }


@asynccontextmanager
async def _loaded_manager(gateway: FakeStudyGateway, **settings: Any):
    """Manager já carregado; o backoff fica parado para só contar recargas pedidas por chamadas."""

    async def never_wake(_seconds: float) -> None:
        await asyncio.Event().wait()

    fake_mcp = _build_fake_mcp_server(gateway)
    transport = SwitchableASGITransport(fake_mcp.streamable_http_app())
    manager = MCPToolManager(
        _test_settings(**settings),
        httpx_client_factory=_make_httpx_factory(transport),
        sleep_fn=never_wake,
    )
    async with fake_mcp.session_manager.run():
        try:
            assert await manager.reload()
            yield manager, transport
        finally:
            await manager.stop()


def _make_httpx_factory(transport: SwitchableASGITransport):
    def factory(headers: Any = None, timeout: Any = None, auth: Any = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=transport,
            headers=headers,
            timeout=timeout,
            auth=auth,
        )

    return factory


def _test_settings(**overrides: Any) -> Settings:
    return Settings(
        **{
            "MCP_SERVER_URL": "http://127.0.0.1:8002/mcp",
            "MCP_STARTUP_INITIAL_BACKOFF_SECONDS": 0.02,
            "MCP_STARTUP_MAX_BACKOFF_SECONDS": 0.08,
            "MCP_REQUEST_TIMEOUT_SECONDS": 5.0,
            "MCP_SSE_READ_TIMEOUT_SECONDS": 5.0,
            **overrides,
        }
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


@pytest.mark.parametrize(
    "url",
    ["http://user:s3nha@mcp:8002/mcp", "http://user@mcp:8002/mcp", "http://:s3nha@mcp:8002/mcp"],
)
def test_config_recusa_credenciais_em_mcp_server_url(url: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        Settings(MCP_SERVER_URL=url)
    assert "s3nha" not in str(excinfo.value)


def test_config_backoff_inicial_segue_p03(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MCP_STARTUP_INITIAL_BACKOFF_SECONDS", raising=False)
    monkeypatch.delenv("MCP_STARTUP_MAX_BACKOFF_SECONDS", raising=False)
    settings = Settings()
    assert settings.mcp_startup_initial_backoff_seconds == 2.0
    assert settings.mcp_startup_max_backoff_seconds == 30.0


# --- Testes integrados em processo (FastMCP real via ASGITransport, sem rede) ---


def test_startup_sucesso_imediato_e_chamadas_fora_do_laco_do_llm() -> None:
    gateway = FakeStudyGateway()

    async def run() -> None:
        fake_mcp = _build_fake_mcp_server(gateway)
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
            assert health_body["tools_count"] == 11
            assert "dependencies" in health_body

            # Tools prontas para o grafo LangGraph
            tool_names = {tool.name for tool in manager.get_tools()}
            assert {"get_progress", "submit_mock_exam"} <= tool_names

            # Chamada direta de get_progress via HTTP GET /progress/{user_id} (ADR-0012)
            progress = await client.get("/progress/user-42")
            assert progress.status_code == 200
            body = progress.json()
            assert body["user_id"] == "user-42"
            assert body["readiness"] == 0.68
            assert body["server_time"] == "2026-12-08T12:00:00Z"

            # Chamada direta de submit_mock_exam fora do laço do LLM (ADR-0014)
            mock_result = await manager.call_tool("submit_mock_exam", _submit_args())
            assert mock_result["passed"] is True
            assert gateway.submissions == [_submit_args()]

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
        empty_mcp = FastMCP("empty", stateless_http=True, json_response=True)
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


# --- Contrato real de `submit_mock_exam` ---


def test_contrato_real_recusa_answers_em_lista_sem_executar_nem_recarregar() -> None:
    gateway = FakeStudyGateway()

    async def run() -> None:
        async with _loaded_manager(gateway) as (manager, _):
            attempts = manager.status.attempts
            as_list = [{"question_id": "q-1", "selected": ["A"]}]
            with pytest.raises(MCPToolCallError):
                await manager.call_tool("submit_mock_exam", _submit_args(answers=as_list))

            rejected = await manager.call_tool("submit_mock_exam", _submit_args(finish_mode="auto"))
            assert rejected["status"] == 422

            assert gateway.submissions == []
            assert manager.status.attempts == attempts
            assert manager.tools_loaded is True

    asyncio.run(run())


# --- Repetição de chamadas (P-03) ---


def test_escrita_com_resposta_perdida_executa_uma_unica_vez() -> None:
    gateway = FakeStudyGateway()

    async def run() -> None:
        async with _loaded_manager(gateway, MCP_REQUEST_TIMEOUT_SECONDS=0.5) as (
            manager,
            transport,
        ):
            attempts = manager.status.attempts
            transport.lose_tool_responses = 1
            with pytest.raises(MCPToolCallError):
                await manager.call_tool("submit_mock_exam", _submit_args())

            assert len(gateway.submissions) == 1
            # o transporte falhou: recarrega, mas não reenvia
            assert manager.status.attempts == attempts + 1

    asyncio.run(run())


def test_leitura_com_resposta_perdida_repete_uma_vez() -> None:
    gateway = FakeStudyGateway()

    async def run() -> None:
        async with _loaded_manager(gateway, MCP_REQUEST_TIMEOUT_SECONDS=0.5) as (
            manager,
            transport,
        ):
            transport.lose_tool_responses = 1
            result = await manager.call_tool("get_progress", {"user_id": "user-1"})
            assert result["user_id"] == "user-1"
            assert gateway.progress_calls == ["user-1", "user-1"]

    asyncio.run(run())


def test_erro_da_propria_tool_nao_repete_nem_recarrega() -> None:
    gateway = FakeStudyGateway()
    gateway.progress_error = RuntimeError("falha interna")

    async def run() -> None:
        async with _loaded_manager(gateway) as (manager, _):
            attempts = manager.status.attempts
            with pytest.raises(MCPToolCallError):
                await manager.call_tool("get_progress", {"user_id": "user-1"})
            assert gateway.progress_calls == ["user-1"]
            assert manager.status.attempts == attempts

    asyncio.run(run())


# --- Single-flight, timeouts, backoff e encerramento ---


def test_falhas_concorrentes_compartilham_uma_unica_recarga() -> None:
    async def run() -> None:
        async with _loaded_manager(FakeStudyGateway()) as (manager, transport):
            attempts = manager.status.attempts
            transport.online = False
            results = await asyncio.gather(
                *(manager.call_tool("get_progress", {"user_id": f"u-{i}"}) for i in range(10)),
                return_exceptions=True,
            )
            assert all(isinstance(r, MCPToolCallError) for r in results)
            assert manager.status.attempts == attempts + 1

    asyncio.run(run())


def test_cancelar_um_chamador_nao_cancela_a_recarga_compartilhada() -> None:
    async def run() -> None:
        async with _loaded_manager(FakeStudyGateway()) as (manager, _):
            first = asyncio.create_task(manager.reload())
            second = asyncio.create_task(manager.reload())
            await asyncio.sleep(0)
            first.cancel()
            assert await second is True

    asyncio.run(run())


def test_timeout_na_carga_com_mcp_pendurado() -> None:
    async def run() -> None:
        async with _loaded_manager(FakeStudyGateway(), MCP_REQUEST_TIMEOUT_SECONDS=0.2) as (
            manager,
            transport,
        ):
            transport.hang = True
            assert await asyncio.wait_for(manager.reload(), timeout=3.0) is False
            assert manager.status.last_error_type == "TimeoutError"

    asyncio.run(run())


def test_timeout_na_chamada_com_mcp_pendurado() -> None:
    async def run() -> None:
        async with _loaded_manager(FakeStudyGateway(), MCP_REQUEST_TIMEOUT_SECONDS=0.2) as (
            manager,
            transport,
        ):
            transport.hang = True
            with pytest.raises(MCPToolCallError):
                await asyncio.wait_for(
                    manager.call_tool("submit_mock_exam", _submit_args()), timeout=3.0
                )

    asyncio.run(run())


def test_loop_de_carga_dorme_o_backoff_calculado() -> None:
    delays: list[float] = []

    async def run() -> None:
        enough = asyncio.Event()

        async def record_sleep(seconds: float) -> None:
            delays.append(seconds)
            if len(delays) == 5:
                enough.set()
                await asyncio.Event().wait()

        transport = SwitchableASGITransport(
            _build_fake_mcp_server().streamable_http_app(), online=False
        )
        manager = MCPToolManager(
            _test_settings(
                MCP_STARTUP_INITIAL_BACKOFF_SECONDS=2.0, MCP_STARTUP_MAX_BACKOFF_SECONDS=10.0
            ),
            httpx_client_factory=_make_httpx_factory(transport),
            sleep_fn=record_sleep,
        )
        manager.start()
        try:
            await asyncio.wait_for(enough.wait(), timeout=3.0)
        finally:
            await manager.stop()

    asyncio.run(run())
    assert delays == [2.0, 4.0, 8.0, 10.0, 10.0]


def test_stop_cancela_a_carga_em_andamento() -> None:
    async def run() -> None:
        transport = SwitchableASGITransport(_build_fake_mcp_server().streamable_http_app())
        transport.hang = True
        manager = MCPToolManager(
            _test_settings(), httpx_client_factory=_make_httpx_factory(transport)
        )
        manager.start()
        await _wait_until(lambda: manager.status.attempts == 1)
        loader_tasks = [t for t in asyncio.all_tasks() if t.get_name().startswith("agent-api-mcp-")]
        assert len(loader_tasks) == 2

        await asyncio.wait_for(manager.stop(), timeout=1.0)

        assert all(task.cancelled() for task in loader_tasks)

    asyncio.run(run())


def test_chamador_cancelado_durante_recarga_que_falha_nao_deixa_503_permanente() -> None:
    async def run() -> None:
        fake_mcp = _build_fake_mcp_server()
        transport = SwitchableASGITransport(fake_mcp.streamable_http_app())
        manager = MCPToolManager(
            _test_settings(MCP_REQUEST_TIMEOUT_SECONDS=0.2),
            httpx_client_factory=_make_httpx_factory(transport),
        )
        async with fake_mcp.session_manager.run():
            try:
                assert await manager.reload()
                attempts = manager.status.attempts
                transport.fail_next_calls = 1
                transport.hang = True
                caller = asyncio.create_task(
                    manager.call_tool("get_progress", {"user_id": "user-1"})
                )
                await _wait_until(lambda: manager.status.attempts == attempts + 1)
                caller.cancel()
                await _wait_until(lambda: not manager.tools_loaded)

                transport.hang = False
                await _wait_until(lambda: manager.tools_loaded)
            finally:
                await manager.stop()

    asyncio.run(run())
