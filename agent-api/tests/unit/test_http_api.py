"""Testes da borda HTTP (`/chat`, `/history`, `/progress`, `/health`) e worker 30s (#34).

Todos os testes rodam 100% sem rede externa, com fakes para MCP, Redis, Mem0, Langfuse, LLM e Clock.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from langchain_core.messages import AIMessage, BaseMessage

from app.api.app import (
    LLM_GATEWAY_ERROR_DETAIL,
    THREAD_NOT_FOUND_DETAIL,
    TOOLS_NOT_LOADED_DETAIL,
    create_app,
)
from app.config import Settings
from app.domain.mcp import MCPServerStatus
from app.domain.memory import MockExamDraft
from app.domain.observability import GuardReason, S2Reason, TraceContext
from app.infrastructure.in_memory_long_memory import InMemoryLongMemory
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self._now = initial

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now = self._now + delta


class FakeTool:
    def __init__(self, name: str, handler: Callable[[dict[str, Any]], Awaitable[Any]]) -> None:
        self.name = name
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    async def ainvoke(self, arguments: dict[str, Any]) -> Any:
        self.calls.append(dict(arguments))
        return await self._handler(arguments)


class FakeMCPProvider:
    def __init__(self, tools: Sequence[FakeTool], *, loaded: bool = True) -> None:
        self._tools = list(tools)
        self._by_name = {t.name: t for t in tools}
        self._loaded = loaded

    @property
    def tools_loaded(self) -> bool:
        return self._loaded

    @property
    def status(self) -> MCPServerStatus:
        names = tuple(self._by_name.keys()) if self._loaded else ()
        return MCPServerStatus(tools_loaded=self._loaded, tool_names=names)

    def get_tools(self) -> list[Any]:
        return list(self._tools)

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self._by_name[tool_name].ainvoke(arguments)

    async def reload(self) -> bool:
        return self._loaded

    def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None


class _BoundFakeModel:
    def __init__(self, parent: FakeChatModel) -> None:
        self._parent = parent

    async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
        self._parent.seen_messages.append(list(messages))
        if self._parent.raise_error is not None:
            raise self._parent.raise_error
        return self._parent.responses.pop(0)


class FakeChatModel:
    def __init__(
        self,
        responses: Sequence[AIMessage] = (),
        *,
        raise_error: Exception | None = None,
    ) -> None:
        self.responses = list(responses)
        self.raise_error = raise_error
        self.seen_messages: list[list[BaseMessage]] = []

    def bind_tools(self, tools: Sequence[Any]) -> _BoundFakeModel:
        return _BoundFakeModel(self)

    async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
        return await _BoundFakeModel(self).ainvoke(messages, config=config)


class FakeLLMProvider:
    def __init__(self, chat_model: FakeChatModel) -> None:
        self._chat_model = chat_model

    @property
    def model_name(self) -> str:
        return "fake-ollama"

    def get_chat_model(self) -> Any:
        return self._chat_model


class FakeObservability:
    def __init__(self, *, enabled: bool = True) -> None:
        self._enabled = enabled
        self.shutdown_called = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def build_langchain_callbacks(self, context: TraceContext) -> list[Any]:
        return []

    def record_guard_blocked(
        self,
        context: TraceContext,
        *,
        tool_name: str,
        reason: GuardReason,
        question_id: str | None = None,
    ) -> bool:
        return True

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: S2Reason,
        question_id: str | None = None,
    ) -> bool:
        return True

    def flush(self) -> bool:
        return True

    def shutdown(self) -> bool:
        self.shutdown_called = True
        return True


def _make_tools(
    *,
    progress_result: dict[str, Any] | None = None,
) -> dict[str, FakeTool]:
    async def create_user(args: dict[str, Any]) -> dict[str, Any]:
        return {"user_id": "user-novo-123", "name": args.get("name", "Aluna")}

    async def get_progress(args: dict[str, Any]) -> dict[str, Any]:
        if progress_result is not None:
            return progress_result
        return {
            "user_id": args["user_id"],
            "readiness": 0.74,
            "queue_preview": [{"question_id": "q-1", "box": 1}],
            "mock_history": [{"mock_exam_id": "m-1", "score": 760}],
            "deadline_at": None,
            "server_time": "2026-12-08T15:00:00Z",
        }

    async def submit_mock_exam(args: dict[str, Any]) -> dict[str, Any]:
        return {
            "mock_exam_id": args["mock_exam_id"],
            "finish_mode": args["finish_mode"],
            "submitted_count": len(args["answers"]),
            "score": 750,
        }

    return {
        "create_user": FakeTool("create_user", create_user),
        "get_progress": FakeTool("get_progress", get_progress),
        "submit_mock_exam": FakeTool("submit_mock_exam", submit_mock_exam),
    }


@asynccontextmanager
async def _running_client(app: Any):
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client,
    ):
        yield client


def test_cadastro_devolve_user_id_vincula_thread_e_aceita_mensagem_seguinte() -> None:
    async def run() -> None:
        clock = FakeClock(datetime(2026, 12, 8, 15, 0, tzinfo=UTC))
        short_mem = InMemoryShortMemory(clock=clock)
        long_mem = InMemoryLongMemory()
        obs = FakeObservability(enabled=True)
        tools = _make_tools()
        llm = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "c-1",
                            "name": "create_user",
                            "args": {"name": "Suzana", "level": "iniciante"},
                        }
                    ],
                ),
                AIMessage(content="Cadastro concluído! Bem-vinda, Suzana."),
                AIMessage(content="Vamos começar revisando IAM!"),
            ]
        )
        app = create_app(
            settings=Settings(MAX_MESSAGE_CHARS=200),
            mcp_tools=FakeMCPProvider(list(tools.values())),
            short_memory=short_mem,
            long_memory=long_mem,
            observability=obs,
            llm_provider=FakeLLMProvider(llm),
            clock=clock,
            enable_autosubmit=False,
        )

        async with _running_client(app) as client:
            # 1) Modo cadastro: sem user_id e sem thread_id
            r1 = await client.post("/chat", json={"message": "Oi, sou Suzana, iniciante"})
            assert r1.status_code == 200
            body1 = r1.json()
            thread_id = body1["thread_id"]
            assert UUID(thread_id).version == 4
            assert body1["user_id"] == "user-novo-123"
            assert body1["tools_used"] == ["create_user"]
            assert "Bem-vinda" in body1["reply"]

            # 2) Mensagem seguinte no mesmo thread_id com o user_id recém-criado é aceita
            r2 = await client.post(
                "/chat",
                json={
                    "user_id": "user-novo-123",
                    "thread_id": thread_id,
                    "message": "Quero começar por IAM",
                },
            )
            assert r2.status_code == 200
            assert r2.json()["thread_id"] == thread_id
            assert r2.json()["reply"] == "Vamos começar revisando IAM!"

            # 3) GET /history/{thread_id} com dono retorna os 2 turnos salvos na memória curta
            hist = await client.get(f"/history/{thread_id}", params={"user_id": "user-novo-123"})
            assert hist.status_code == 200
            msgs = hist.json()["messages"]
            assert len(msgs) == 4
            assert msgs[0]["role"] == "human"
            assert msgs[3]["content"] == "Vamos começar revisando IAM!"

            # 4) Outro aluno tentando acessar o mesmo thread_id recebe 404 em /chat e /history
            chat_other = await client.post(
                "/chat",
                json={
                    "user_id": "outro-aluno",
                    "thread_id": thread_id,
                    "message": "Oi",
                },
            )
            assert chat_other.status_code == 404
            assert chat_other.json()["detail"] == THREAD_NOT_FOUND_DETAIL

            hist_other = await client.get(
                f"/history/{thread_id}", params={"user_id": "outro-aluno"}
            )
            assert hist_other.status_code == 404
            assert hist_other.json()["detail"] == THREAD_NOT_FOUND_DETAIL

            # 5) Sem user_id na thread já vinculada também devolve 404 (sem revinculação)
            chat_anon = await client.post(
                "/chat",
                json={"thread_id": thread_id, "message": "Tentando sem dono"},
            )
            assert chat_anon.status_code == 404

        assert obs.shutdown_called is True

    asyncio.run(run())


def test_validacao_422_erro_llm_502_e_tools_nao_carregadas_503() -> None:
    async def run() -> None:
        tools = _make_tools()
        # Cenário A: tools não carregadas -> 503 em /chat e /progress; /health informa degraded
        app_unloaded = create_app(
            settings=Settings(MAX_MESSAGE_CHARS=100),
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=False),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            enable_autosubmit=False,
        )
        async with _running_client(app_unloaded) as client:
            h = await client.get("/health")
            assert h.status_code == 200
            assert h.json()["tools_loaded"] is False
            assert h.json()["dependencies"] == {
                "redis": "available",
                "long_memory": "enabled",
                "langfuse": "disabled",
            }
            assert (await client.get("/progress/u-1")).status_code == 503
            r_chat = await client.post("/chat", json={"user_id": "u-1", "message": "olá"})
            assert r_chat.status_code == 503
            assert r_chat.json()["detail"] == TOOLS_NOT_LOADED_DETAIL

        # Cenário B: validação 422 e falha de LLM -> 502 sem vazar erro interno
        app_err = create_app(
            settings=Settings(MAX_MESSAGE_CHARS=100),
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(
                FakeChatModel(raise_error=RuntimeError("segredo-interno-ollama"))
            ),
            enable_autosubmit=False,
        )
        async with _running_client(app_err) as client:
            assert (await client.post("/chat", json={"message": "   "})).status_code == 422
            assert (await client.post("/chat", json={"message": "x" * 101})).status_code == 422
            r_502 = await client.post("/chat", json={"user_id": "u-1", "message": "oi"})
            assert r_502.status_code == 502
            assert r_502.json()["detail"] == LLM_GATEWAY_ERROR_DETAIL
            assert "segredo-interno-ollama" not in r_502.text

    asyncio.run(run())


def test_progress_repassa_payload_e_traduz_erros_mcp() -> None:
    async def run() -> None:
        # Sucesso: repassa queue_preview, mock_history, deadline_at e server_time
        tools_ok = _make_tools()
        app_ok = create_app(
            mcp_tools=FakeMCPProvider(list(tools_ok.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            enable_autosubmit=False,
        )
        async with _running_client(app_ok) as client:
            resp = await client.get("/progress/user-7")
            assert resp.status_code == 200
            data = resp.json()
            assert data["user_id"] == "user-7"
            assert data["queue_preview"] == [{"question_id": "q-1", "box": 1}]
            assert data["mock_history"] == [{"mock_exam_id": "m-1", "score": 760}]
            assert data["server_time"] == "2026-12-08T15:00:00Z"

        # Erro user_not_found -> 404
        tools_404 = _make_tools(progress_result={"error": "user_not_found", "message": "ausente"})
        app_404 = create_app(
            mcp_tools=FakeMCPProvider(list(tools_404.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            enable_autosubmit=False,
        )
        async with _running_client(app_404) as client:
            assert (await client.get("/progress/inexistente")).status_code == 404

        # Erro study_api_unavailable -> 503
        tools_503 = _make_tools(progress_result={"error": "study_api_unavailable"})
        app_503 = create_app(
            mcp_tools=FakeMCPProvider(list(tools_503.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            enable_autosubmit=False,
        )
        async with _running_client(app_503) as client:
            assert (await client.get("/progress/u-1")).status_code == 503

    asyncio.run(run())


def test_tarefa_periodica_envia_rascunho_completo_vencido_com_relogio_injetado() -> None:
    async def run() -> None:
        t0 = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)
        clock = FakeClock(t0)
        short_mem = InMemoryShortMemory(clock=clock)
        tools = _make_tools()
        mcp_provider = FakeMCPProvider(list(tools.values()), loaded=True)

        draft = MockExamDraft(
            user_id="user-mock-1",
            mock_exam_id="exam-full-42",
            kind="full",
            deadline_at=t0 + timedelta(minutes=90),
            answers={"q-1": ("A",), "q-2": ("B", "D")},
        )
        assert short_mem.save_mock_draft(draft)

        app = create_app(
            mcp_tools=mcp_provider,
            short_memory=short_mem,
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            clock=clock,
            enable_autosubmit=False,
        )
        worker = app.state.autosubmit_worker

        # Antes do prazo (t0 + 30 min): nada enviado
        clock.advance(timedelta(minutes=30))
        assert await worker.run_once() == 0
        assert len(tools["submit_mock_exam"].calls) == 0

        # Após o prazo (t0 + 91 min, ainda dentro dos 15 min de folga do TTL): envia automático
        clock.advance(timedelta(minutes=61))
        assert await worker.run_once() == 1
        assert len(tools["submit_mock_exam"].calls) == 1
        sent = tools["submit_mock_exam"].calls[0]
        assert sent["user_id"] == "user-mock-1"
        assert sent["mock_exam_id"] == "exam-full-42"
        assert sent["finish_mode"] == "automatic"
        assert sent["answers"] == [
            {"question_id": "q-1", "selected": ["A"]},
            {"question_id": "q-2", "selected": ["B", "D"]},
        ]

        # Rascunho removido após o envio automático
        ok, remaining = short_mem.load_mock_draft("user-mock-1", "exam-full-42")
        assert ok is True
        assert remaining is None

    asyncio.run(run())
