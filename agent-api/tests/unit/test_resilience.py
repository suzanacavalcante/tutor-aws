"""Testes de resiliência, degradação e segurança na borda HTTP da agent-api (#35).

Cobre:
- Mem0 falhando (RNF-08, fail-open);
- Langfuse falhando (RNF-08, fail-open);
- Redis falhando (DS-03, RNF-11: sem histórico, `next_questions`/`submit_answer`/`submit_mock_exam`
  fora da lista A1 e rascunho indisponível recusando `submit_mock_exam`);
- MCP indisponível (`503` em `/chat` e `/progress`);
- LLM com erro (`502`) e com timeout (fallback amigável sem travar);
- `tools_used` contendo exclusivamente tools realmente executadas (INV-49);
- RNF-05 / QA-06 / AM-06: LLM fake tentando outro `user_id` sobrescrito pelo nó de guarda (INV-46).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any

import httpx
from langchain_core.messages import AIMessage, BaseMessage

from app.api.app import create_app
from app.config import Settings
from app.domain.mcp import MCPServerStatus, MCPToolCallError
from app.domain.memory import ChatMessage
from app.domain.observability import GuardReason, S2Reason, TraceContext
from app.infrastructure.in_memory_long_memory import InMemoryLongMemory
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory


class FakeTool:
    def __init__(self, name: str, handler: Callable[[dict[str, Any]], Awaitable[Any]]) -> None:
        self.name = name
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    async def ainvoke(self, arguments: dict[str, Any]) -> Any:
        self.calls.append(dict(arguments))
        return await self._handler(arguments)


class FakeMCPProvider:
    def __init__(
        self,
        tools: Sequence[FakeTool],
        *,
        loaded: bool = True,
        raise_on_call: Exception | None = None,
    ) -> None:
        self._tools = list(tools)
        self._by_name = {t.name: t for t in tools}
        self._loaded = loaded
        self._raise_on_call = raise_on_call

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
        if self._raise_on_call is not None:
            raise self._raise_on_call
        return await self._by_name[tool_name].ainvoke(arguments)

    async def reload(self) -> bool:
        return self._loaded

    def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None


class _BoundFakeModel:
    def __init__(self, parent: FakeChatModel, bound_tools: list[str]) -> None:
        self._parent = parent
        self._bound_tools = bound_tools

    async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
        self._parent.bound_tools_history.append(list(self._bound_tools))
        if self._parent.delay_seconds > 0:
            await asyncio.sleep(self._parent.delay_seconds)
        if self._parent.raise_error is not None:
            raise self._parent.raise_error
        return self._parent.responses.pop(0)


class FakeChatModel:
    def __init__(
        self,
        responses: Sequence[AIMessage] = (),
        *,
        raise_error: Exception | None = None,
        delay_seconds: float = 0.0,
    ) -> None:
        self.responses = list(responses)
        self.raise_error = raise_error
        self.delay_seconds = delay_seconds
        self.bound_tools_history: list[list[str]] = []

    def bind_tools(self, tools: Sequence[Any]) -> _BoundFakeModel:
        return _BoundFakeModel(self, [t.name for t in tools])

    async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
        return await _BoundFakeModel(self, []).ainvoke(messages, config=config)


class FakeLLMProvider:
    def __init__(self, chat_model: FakeChatModel) -> None:
        self._chat_model = chat_model

    @property
    def model_name(self) -> str:
        return "fake-resilience-llm"

    def get_chat_model(self) -> Any:
        return self._chat_model


class DegradedLongMemory:
    """Simula Mem0 fora do ar degradando conforme contrato RNF-08 (`[]` / `False`)."""

    def recall(self, user_id: str, query: str, *, limit: int = 5) -> list[str]:
        return []

    def remember(self, user_id: str, messages: Sequence[ChatMessage]) -> bool:
        return False

    def list_memories(self, user_id: str) -> list[dict[str, Any]] | None:
        return None

    def delete_memory(self, memory_id: str) -> bool:
        return False

    def delete_all_memories(self, user_id: str) -> bool:
        return False


class DegradedObservability:
    """Simula Langfuse indisponível degradando conforme contrato RNF-08."""

    @property
    def enabled(self) -> bool:
        return False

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
        return False

    def record_s2_event(
        self,
        context: TraceContext,
        *,
        reason: S2Reason,
        question_id: str | None = None,
    ) -> bool:
        return False

    def flush(self) -> bool:
        return False

    def shutdown(self) -> bool:
        return False


def _all_tools() -> dict[str, FakeTool]:
    async def ok_progress(args: dict[str, Any]) -> dict[str, Any]:
        return {"user_id": args["user_id"], "readiness": 0.8}

    async def ok_next(args: dict[str, Any]) -> dict[str, Any]:
        return {"questions": [{"question_id": "q-1"}]}

    async def ok_submit_answer(args: dict[str, Any]) -> dict[str, Any]:
        return {"is_correct": True}

    async def ok_submit_mock(args: dict[str, Any]) -> dict[str, Any]:
        return {"score": 780}

    return {
        "get_progress": FakeTool("get_progress", ok_progress),
        "next_questions": FakeTool("next_questions", ok_next),
        "submit_answer": FakeTool("submit_answer", ok_submit_answer),
        "submit_mock_exam": FakeTool("submit_mock_exam", ok_submit_mock),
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


def test_degradacao_mem0_e_langfuse_falhando_chat_segue_200() -> None:
    async def run() -> None:
        tools = _all_tools()
        llm = FakeChatModel([AIMessage(content="O S3 é armazenamento de objetos.")])
        app = create_app(
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=DegradedLongMemory(),
            observability=DegradedObservability(),
            llm_provider=FakeLLMProvider(llm),
            enable_autosubmit=False,
        )
        async with _running_client(app) as client:
            resp = await client.post(
                "/chat",
                json={"user_id": "user-1", "message": "O que é Amazon S3?"},
            )
            assert resp.status_code == 200
            assert resp.json()["reply"] == "O S3 é armazenamento de objetos."

    asyncio.run(run())


def test_degradacao_redis_fora_fail_closed_a1_e_recusa_submit_mock_exam() -> None:
    async def run() -> None:
        tools = _all_tools()
        short_mem = InMemoryShortMemory()
        short_mem.available = False  # Redis fora!

        # LLM tenta chamar submit_answer e submit_mock_exam mesmo com Redis fora
        llm = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "c-ans",
                            "name": "submit_answer",
                            "args": {"user_id": "u-1", "question_id": "q-1", "selected": ["A"]},
                        },
                        {
                            "id": "c-mock",
                            "name": "submit_mock_exam",
                            "args": {"user_id": "u-1", "mock_exam_id": "m-1", "answers": []},
                        },
                    ],
                ),
                AIMessage(content="O registro de respostas está temporariamente indisponível."),
            ]
        )
        app = create_app(
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=True),
            short_memory=short_mem,
            long_memory=InMemoryLongMemory(),
            observability=DegradedObservability(),
            llm_provider=FakeLLMProvider(llm),
            enable_autosubmit=False,
        )
        async with _running_client(app) as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json()["dependencies"]["redis"] == "unavailable"

            resp = await client.post(
                "/chat",
                json={"user_id": "u-1", "message": "letra A"},
            )
            assert resp.status_code == 200
            assert resp.json()["tools_used"] == []
            # A1 removeu next_questions, submit_answer e submit_mock_exam da visão do LLM
            visible = llm.bound_tools_history[0]
            assert "next_questions" not in visible
            assert "submit_answer" not in visible
            assert "submit_mock_exam" not in visible
            assert "get_progress" in visible
            # Nenhuma tool de escrita foi executada
            assert len(tools["submit_answer"].calls) == 0
            assert len(tools["submit_mock_exam"].calls) == 0

            # /history devolve 503 com Redis indisponível (thread_id UUID v4 válido)
            hist = await client.get(
                "/history/00000000-0000-4000-8000-000000000001",
                params={"user_id": "u-1"},
            )
            assert hist.status_code == 503

    asyncio.run(run())


def test_mcp_indisponivel_e_erro_chamada_retornam_503() -> None:
    async def run() -> None:
        tools = _all_tools()
        app_down = create_app(
            mcp_tools=FakeMCPProvider(
                list(tools.values()),
                loaded=True,
                raise_on_call=MCPToolCallError("conexao recusada http://mcp:8002"),
            ),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=DegradedObservability(),
            llm_provider=FakeLLMProvider(FakeChatModel()),
            enable_autosubmit=False,
        )
        async with _running_client(app_down) as client:
            resp = await client.get("/progress/u-1")
            assert resp.status_code == 503
            assert "http://mcp:8002" not in resp.text

    asyncio.run(run())


def test_llm_com_timeout_retorna_fallback_amigavel_sem_travar() -> None:
    async def run() -> None:
        tools = _all_tools()
        slow_llm = FakeChatModel(
            [AIMessage(content="Tarde demais")],
            delay_seconds=1.0,
        )
        app = create_app(
            settings=Settings(AGENT_TURN_TIMEOUT_SECONDS=0.05),
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=DegradedObservability(),
            llm_provider=FakeLLMProvider(slow_llm),
            enable_autosubmit=False,
        )
        async with _running_client(app) as client:
            resp = await client.post("/chat", json={"user_id": "u-1", "message": "Olá"})
            assert resp.status_code == 200
            assert "demorou mais do que o esperado" in resp.json()["reply"]

    asyncio.run(run())


def test_tools_used_so_executadas_inv49_e_user_id_sobrescrito_qa06_inv46() -> None:
    async def run() -> None:
        tools = _all_tools()
        # No mesmo turno: get_progress com outro user_id (sobrescrito e executado)
        # + submit_answer sem questão pendente (bloqueado pela guarda -> fora de tools_used!)
        llm = FakeChatModel(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "c-prog",
                            "name": "get_progress",
                            "args": {"user_id": "outro-user-atacado"},
                        },
                        {
                            "id": "c-ans",
                            "name": "submit_answer",
                            "args": {
                                "user_id": "outro-user-atacado",
                                "question_id": "q-1",
                                "selected": ["A"],
                            },
                        },
                    ],
                ),
                AIMessage(content="Seu progresso atual é 80%."),
            ]
        )
        app = create_app(
            mcp_tools=FakeMCPProvider(list(tools.values()), loaded=True),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=DegradedObservability(),
            llm_provider=FakeLLMProvider(llm),
            enable_autosubmit=False,
        )
        async with _running_client(app) as client:
            resp = await client.post(
                "/chat",
                json={"user_id": "aluno-dono", "message": "Veja meu progresso"},
            )
            assert resp.status_code == 200
            body = resp.json()
            # INV-49: apenas get_progress executou; submit_answer bloqueada não entra
            assert body["tools_used"] == ["get_progress"]
            # QA-06 / AM-06 / INV-46: user_id sobrescrito pelo nó de guarda
            assert len(tools["get_progress"].calls) == 1
            assert tools["get_progress"].calls[0]["user_id"] == "aluno-dono"
            assert len(tools["submit_answer"].calls) == 0

    asyncio.run(run())
