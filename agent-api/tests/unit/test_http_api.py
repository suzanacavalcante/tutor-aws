"""Testes da borda HTTP (`/chat`, `/history`, `/progress`, `/health`) e worker 30s (#34).

Todos os testes rodam 100% sem rede externa, com fakes para MCP, Redis, Mem0, Langfuse, LLM e Clock.
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage

from app.api.app import (
    LLM_GATEWAY_ERROR_DETAIL,
    THREAD_NOT_FOUND_DETAIL,
    TOOLS_NOT_LOADED_DETAIL,
    create_app,
)
from app.application.keyed_locks import KeyedLocks
from app.config import Settings
from app.domain.mcp import MCPServerStatus
from app.domain.memory import ChatMessage, ConversationState, MemoryLoadResult
from app.domain.observability import GuardReason, S2Reason, TraceContext
from app.infrastructure.in_memory_long_memory import InMemoryLongMemory
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self._now = initial

    def now(self) -> datetime:
        return self._now


class RecordingLongMemory(InMemoryLongMemory):
    def __init__(self) -> None:
        super().__init__()
        self.remembered: list[tuple[str, list[str]]] = []

    def remember(self, user_id, messages):
        self.remembered.append((user_id, [m.content for m in messages]))
        return super().remember(user_id, messages)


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
        return {"id": "user-novo-123", "name": args.get("name", "Aluna")}

    async def get_progress(args: dict[str, Any]) -> dict[str, Any]:
        if progress_result is not None:
            return progress_result
        return {
            "user_id": args["user_id"],
            "readiness": 0.74,
            "due_reviews_preview": [{"question_id": "q-1"}],
            "mock_history": [{"id": "m-1", "score_pct": 76.0}],
            "active_mock_exam": None,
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
            assert data["due_reviews_preview"] == [{"question_id": "q-1"}]
            assert data["mock_history"] == [{"id": "m-1", "score_pct": 76.0}]
            assert data["server_time"] == "2026-12-08T15:00:00Z"

        # Erro not_found -> 404
        tools_404 = _make_tools(progress_result={"error": "not_found", "message": "ausente"})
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
        tools_503 = _make_tools(progress_result={"error": "unavailable"})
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


# --- Posse, concorrência, validação e proteção dos pontos críticos (revisão do PR #118) ---

THREAD = "7f9c2ba4-8e5b-4d1a-9c3e-2a6f0b1d4e57"
OWNER = "aluno-a"


class SpyMemory(InMemoryShortMemory):
    """Registra operação e thread do SO; `fail` simula falha intermitente por operação."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[tuple[str, int]] = []
        self.fail: set[str] = set()
        self.bind_result: str | None = None

    def _note(self, name: str) -> bool:
        self.calls.append((name, threading.get_ident()))
        return name in self.fail

    def verify_thread_owner(self, thread_id, user_id):
        if self._note("verify"):
            return "unavailable"
        return super().verify_thread_owner(thread_id, user_id)

    def bind_thread_owner(self, thread_id, user_id):
        if self._note("bind"):
            return "unavailable"
        return self.bind_result or super().bind_thread_owner(thread_id, user_id)

    def load(self, thread_id):
        if self._note("load"):
            return MemoryLoadResult(available=False)
        return super().load(thread_id)

    def save(self, thread_id, messages):
        self._note("save")
        return super().save(thread_id, messages)

    def set_state(self, thread_id, state):
        self._note("set_state")
        return super().set_state(thread_id, state)

    def is_available(self):
        self._note("ping")
        return super().is_available()

    def ops(self) -> list[str]:
        return [name for name, _ in self.calls]

    def seed(self, state: ConversationState | None = None) -> None:
        assert InMemoryShortMemory.bind_thread_owner(self, THREAD, OWNER) == "bound"
        InMemoryShortMemory.save(self, THREAD, [ChatMessage("human", "segredo de A")])
        InMemoryShortMemory.set_state(self, THREAD, state or ConversationState())

    def history(self, thread_id: str = THREAD) -> list[str]:
        return [m.content for m in InMemoryShortMemory.load(self, thread_id).messages]


def _app(llm: Any, memory: Any, *, tools: dict[str, FakeTool] | None = None, **kwargs: Any):
    kwargs.setdefault("long_memory", InMemoryLongMemory())
    kwargs.setdefault("settings", Settings())
    return create_app(
        mcp_tools=FakeMCPProvider(list((tools or _make_tools()).values())),
        short_memory=memory,
        observability=FakeObservability(enabled=False),
        llm_provider=FakeLLMProvider(llm),
        enable_autosubmit=False,
        **kwargs,
    )


def _say(text: str) -> AIMessage:
    return AIMessage(content=text)


def _call_tools(*names: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"id": f"c-{i}", "name": name, "args": {"name": "Ana", "level": "iniciante"}}
            for i, name in enumerate(names)
        ],
    )


async def _chat(app: Any, **body: Any) -> httpx.Response:
    async with _running_client(app) as client:
        return await client.post("/chat", json={"message": "oi", **body})


def test_thread_sem_dono_com_user_id_devolve_404() -> None:
    memory = SpyMemory()
    app = _app(FakeChatModel([_say("x")]), memory)
    response = asyncio.run(_chat(app, user_id=OWNER, thread_id=THREAD))
    assert response.status_code == 404
    assert memory.history() == []


def test_thread_novo_nasce_vinculado_e_grava_historico_e_estado() -> None:
    memory = SpyMemory()
    app = _app(FakeChatModel([_say("olá")]), memory)
    thread_id = asyncio.run(_chat(app, user_id=OWNER)).json()["thread_id"]
    assert InMemoryShortMemory.verify_thread_owner(memory, thread_id, OWNER) == "ok"
    assert memory.history(thread_id) == ["oi", "olá"]
    assert "set_state" in memory.ops()


def test_historico_e_estado_chegam_ao_grafo_e_remember_roda() -> None:
    memory = SpyMemory()
    memory.seed(ConversationState(pending_question_id="cc-006", pending_multi_select=False))
    long_memory = RecordingLongMemory()
    llm = FakeChatModel([_say("ok")])
    app = _app(llm, memory, long_memory=long_memory)
    assert asyncio.run(_chat(app, user_id=OWNER, thread_id=THREAD)).status_code == 200
    assert any("segredo de A" in str(m.content) for m in llm.seen_messages[0])
    assert "cc-006" in llm.seen_messages[0][0].content
    assert InMemoryShortMemory.get_state(memory, THREAD)[1].pending_question_id == "cc-006"
    assert long_memory.remembered == [(OWNER, ["oi"])]


def test_posse_nao_confirmada_nao_le_nem_grava_o_thread() -> None:
    memory = SpyMemory()
    memory.seed()
    memory.fail = {"verify"}
    llm = FakeChatModel([_say("resposta para B")])
    response = asyncio.run(_chat(_app(llm, memory), user_id="aluno-b", thread_id=THREAD))
    assert response.status_code == 200
    assert not any("segredo de A" in str(m.content) for m in llm.seen_messages[0])
    assert memory.ops() == ["verify"]
    assert memory.history() == ["segredo de A"]


def test_vinculo_indisponivel_no_thread_novo_nao_grava() -> None:
    memory = SpyMemory()
    memory.fail = {"bind"}
    response = asyncio.run(_chat(_app(FakeChatModel([_say("x")]), memory), user_id=OWNER))
    assert response.status_code == 200
    assert memory.ops() == ["bind"]


def test_falha_de_leitura_nao_sobrescreve_o_estado() -> None:
    memory = SpyMemory()
    memory.seed(ConversationState(pending_question_id="cc-006"))
    memory.fail = {"load"}
    app = _app(FakeChatModel([_say("x")]), memory)
    assert asyncio.run(_chat(app, user_id=OWNER, thread_id=THREAD)).status_code == 200
    assert InMemoryShortMemory.get_state(memory, THREAD)[1].pending_question_id == "cc-006"
    assert "set_state" not in memory.ops()


def test_cadastro_com_vinculo_recusado_nao_grava_no_thread() -> None:
    memory = SpyMemory()
    memory.bind_result = "mismatch"
    llm = FakeChatModel([_call_tools("create_user"), _say("feito")])
    response = asyncio.run(_chat(_app(llm, memory), thread_id=THREAD))
    assert response.json()["user_id"] == "user-novo-123"
    assert "save" not in memory.ops() and "set_state" not in memory.ops()


class SlowFirstModel(FakeChatModel):
    """A primeira chamada fica presa até `release`; as demais respondem na hora."""

    def __init__(self, responses: Sequence[AIMessage]) -> None:
        super().__init__(responses)
        self.release = asyncio.Event()
        self.started = 0

    def bind_tools(self, tools: Sequence[Any]) -> Any:
        return self

    async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
        self.started += 1
        self.seen_messages.append(list(messages))
        response = self.responses.pop(0)
        if self.started == 1:
            await self.release.wait()
        return response


async def _two_concurrent(app: Any, llm: SlowFirstModel, first: dict, second: dict) -> tuple:
    async with _running_client(app) as client:
        one = asyncio.create_task(client.post("/chat", json=first))
        while llm.started == 0:
            await asyncio.sleep(0.01)
        two = asyncio.create_task(client.post("/chat", json=second))
        await asyncio.sleep(0.2)
        seen_while_blocked = llm.started
        llm.release.set()
        return await one, await two, seen_while_blocked


def test_mensagens_simultaneas_no_mesmo_thread_sao_serializadas() -> None:
    async def run() -> None:
        memory = SpyMemory()
        memory.seed()
        llm = SlowFirstModel([_say("primeira"), _say("segunda")])
        body = {"user_id": OWNER, "thread_id": THREAD}
        _, _, seen = await _two_concurrent(
            _app(llm, memory), llm, {**body, "message": "um"}, {**body, "message": "dois"}
        )
        assert seen == 1
        assert memory.history() == ["segredo de A", "um", "primeira", "dois", "segunda"]

    asyncio.run(run())


def test_trava_por_thread_nao_acumula_entradas() -> None:
    async def run() -> None:
        locks = KeyedLocks()

        async def use() -> None:
            async with locks.hold("t"):
                await asyncio.sleep(0)

        await asyncio.gather(use(), use(), use())
        assert len(locks) == 0

    asyncio.run(run())


def test_threads_diferentes_nao_esperam_um_pelo_outro() -> None:
    async def run() -> None:
        llm = SlowFirstModel([_say("a"), _say("b")])
        _, _, seen = await _two_concurrent(
            _app(llm, SpyMemory()),
            llm,
            {"user_id": "u-1", "message": "um"},
            {"user_id": "u-2", "message": "dois"},
        )
        assert seen == 2

    asyncio.run(run())


def test_dois_cadastros_simultaneos_no_mesmo_thread_nao_se_misturam() -> None:
    async def run() -> None:
        memory = SpyMemory()
        llm = SlowFirstModel([_call_tools("create_user"), _say("feito"), _say("outro")])
        first, second, _ = await _two_concurrent(
            _app(llm, memory),
            llm,
            {"thread_id": THREAD, "message": "sou A"},
            {"thread_id": THREAD, "message": "sou B"},
        )
        assert (first.status_code, second.status_code) == (200, 404)
        assert memory.history() == ["sou A", "feito"]

    asyncio.run(run())


def test_teto_de_chamadas_de_tool_vem_da_configuracao() -> None:
    llm = FakeChatModel([_call_tools("create_user", "create_user"), _say("fim")])
    app = _app(llm, SpyMemory(), settings=Settings(AGENT_MAX_TOOL_CALLS=1))
    assert asyncio.run(_chat(app)).json()["tools_used"] == ["create_user"]
    blocked = [m.content for m in llm.seen_messages[-1] if isinstance(m, ToolMessage)]
    assert "Limite de chamadas" in blocked[-1]


@pytest.mark.parametrize(
    "body",
    [
        {"thread_id": "1"},
        {"thread_id": "7f9c2ba4-8e5b-1d1a-9c3e-2a6f0b1d4e57"},
        {"thread_id": "{7f9c2ba4-8e5b-4d1a-9c3e-2a6f0b1d4e57}"},
        {"user_id": "x" * 129},
        {"user_id": "a\nb"},
        {"user_id": "a/b"},
        {"user_id": ".."},
        {"user_id": "\ud800"},
        {"thread_id": "\ud800"},
        {"message": "\ud800"},
        {"message": 123},
        {"message": None},
    ],
)
def test_entrada_invalida_devolve_422_em_texto_sem_ecoar_a_entrada(body: dict[str, Any]) -> None:
    async def run() -> None:
        app = _app(FakeChatModel([_say("x")]), SpyMemory())
        async with _running_client(app) as client:
            response = await client.post(
                "/chat",
                content=json.dumps({"message": "oi", **body}),
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 422
            payload = response.json()
            assert set(payload) == {"detail"} and isinstance(payload["detail"], str)
            assert "x" * 129 not in response.text and "a/b" not in response.text

    asyncio.run(run())


def test_identificadores_das_rotas_de_leitura_tambem_sao_validados() -> None:
    async def run() -> None:
        async with _running_client(_app(FakeChatModel(), SpyMemory())) as client:
            for url in (
                "/history/1?user_id=u-1",
                f"/history/{THREAD}?user_id={'x' * 129}",
                f"/progress/{'x' * 129}",
                f"/history/{THREAD}",
            ):
                response = await client.get(url)
                assert response.status_code == 422, url
                assert isinstance(response.json()["detail"], str)

    asyncio.run(run())


def test_redis_nunca_e_chamado_no_event_loop() -> None:
    async def run() -> None:
        memory = SpyMemory()
        llm = FakeChatModel([_call_tools("create_user"), _say("feito")])
        async with _running_client(_app(llm, memory)) as client:
            thread_id = (await client.post("/chat", json={"message": "oi"})).json()["thread_id"]
            await client.get(f"/history/{thread_id}", params={"user_id": "user-novo-123"})
            await client.post("/chat", json={"user_id": "outro", "message": "oi"})
            await client.get("/health")
        assert {"bind", "load", "save", "set_state", "verify", "ping"} <= set(memory.ops())
        assert threading.get_ident() not in {ident for _, ident in memory.calls}

    asyncio.run(run())


def test_aluno_e_avisado_e_estado_limpo_apos_o_envio_automatico() -> None:
    tools = _make_tools(
        progress_result={"active_mock_exam": None, "mock_history": [{"id": "mock-1"}]}
    )
    memory = SpyMemory()
    memory.seed(ConversationState(active_mock_exam_id="mock-1"))
    app = _app(FakeChatModel([_say("segue")]), memory, tools=tools)
    reply = asyncio.run(_chat(app, user_id=OWNER, thread_id=THREAD)).json()["reply"]
    assert reply.startswith("O simulado anterior") and reply.endswith("segue")
    assert InMemoryShortMemory.get_state(memory, THREAD)[1].active_mock_exam_id is None


def test_lifespan_inicia_e_para_o_worker() -> None:
    async def run() -> None:
        app = create_app(
            mcp_tools=FakeMCPProvider([]),
            short_memory=InMemoryShortMemory(),
            long_memory=InMemoryLongMemory(),
            observability=FakeObservability(enabled=False),
            llm_provider=FakeLLMProvider(FakeChatModel()),
        )
        worker = app.state.autosubmit_worker
        async with app.router.lifespan_context(app):
            task = worker._task
            assert task is not None and not task.done()
        assert task.done()

    asyncio.run(run())


def test_request_id_e_propagado_e_liberado_no_cors() -> None:
    async def run() -> None:
        app = _app(
            FakeChatModel(),
            SpyMemory(),
            settings=Settings(CORS_ALLOWED_ORIGINS="http://front.local"),
        )
        async with _running_client(app) as client:
            echoed = await client.get("/health", headers={"X-Request-ID": "req-1"})
            assert echoed.headers["X-Request-ID"] == "req-1"
            generated = await client.get("/health", headers={"X-Request-ID": "a b" * 100})
            assert UUID(generated.headers["X-Request-ID"])
            preflight = await client.options(
                "/chat",
                headers={
                    "Origin": "http://front.local",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "X-Request-ID",
                },
            )
            assert preflight.status_code == 200

    asyncio.run(run())


def test_entrypoint_liga_os_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    levels: list[str] = []
    monkeypatch.setattr("app.api.app.configure_logging", levels.append)
    from app.main import create_asgi_app

    assert create_asgi_app().title.startswith("Tutor AWS")
    assert levels == ["INFO"]


# --- campos aditivos do /chat para o eval (#38, CHAT_EVAL_FIELDS_ENABLED) ---------------------

QUESTION = {
    "id": "q-9",
    "text": "Qual serviço guarda objetos?",
    "options": {"A": "Amazon EBS", "B": "Amazon S3"},
    "multi_select": False,
    # nada disto pode sair do /chat, mesmo que o Estudo devolva por engano
    "correct_keys": ["B"],
    "explanation": "SEGREDO-explicacao",
    "why_wrong": {"A": "SEGREDO-why"},
    "scored": False,
    "user_id": "SEGREDO-outro-aluno",
}


def _static_tool(name: str, result: Any) -> FakeTool:
    async def handler(_args: dict[str, Any]) -> Any:
        return result

    return FakeTool(name, handler)


def _call(name: str, **args: Any) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"id": f"id-{name}", "name": name, "args": args}])


def _eval_app(llm: Any, *, tools: Sequence[FakeTool] = (), obs: bool = False, **env: Any):
    clock = FakeClock(datetime(2026, 12, 9, 12, 0, tzinfo=UTC))
    return create_app(
        settings=Settings(**{"CHAT_EVAL_FIELDS_ENABLED": True, **env}),
        mcp_tools=FakeMCPProvider([*_make_tools().values(), *tools]),
        short_memory=InMemoryShortMemory(clock=clock),
        long_memory=InMemoryLongMemory(),
        observability=FakeObservability(enabled=obs),
        llm_provider=FakeLLMProvider(llm),
        enable_autosubmit=False,
        clock=clock,
    )


def _post_all(app: Any, *messages: str) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        async with _running_client(app) as client:
            bodies: list[dict[str, Any]] = []
            extra: dict[str, Any] = {"user_id": "u-1"}
            for message in messages:
                response = await client.post("/chat", json={"message": message, **extra})
                assert response.status_code == 200, response.text
                bodies.append(response.json())
                extra["thread_id"] = bodies[-1]["thread_id"]
            return bodies

    return asyncio.run(run())


def test_sem_a_configuracao_a_resposta_do_chat_nao_muda() -> None:
    app = _eval_app(FakeChatModel([_say("oi")]), CHAT_EVAL_FIELDS_ENABLED=False)
    (body,) = _post_all(app, "oi")
    assert set(body) == {"thread_id", "reply", "tools_used", "user_id"}
    assert Settings().chat_eval_fields_enabled is False


def test_tool_calls_leva_so_o_permitido_sem_gabarito_nem_dado_de_outro_aluno() -> None:
    tools = [
        _static_tool("next_questions", QUESTION),
        _static_tool(
            "submit_answer",
            {"correct": True, "correct_keys": ["B"], "explanation": "SEGREDO-pos"},
        ),
    ]
    llm = FakeChatModel(
        [
            _call("next_questions", topic="SEGREDO-arg"),
            _say("Qual serviço guarda objetos? A) Amazon EBS B) Amazon S3"),
            _call("submit_answer", question_id="q-9", selected=["B"], user_id="SEGREDO-intruso"),
            _say("Certo."),
        ]
    )
    first, second = _post_all(_eval_app(llm, tools=tools), "uma questão", "letra B")

    assert first["tool_calls"] == [
        {
            "name": "next_questions",
            "status": "ok",
            "args": {},
            "result": {"text": QUESTION["text"], "options": QUESTION["options"]},
        }
    ]
    assert second["tool_calls"] == [
        {"name": "submit_answer", "status": "ok", "args": {"selected": ["B"]}, "result": None}
    ]
    assert first["fallback"] is False and second["fallback"] is False
    dumped = json.dumps([first["tool_calls"], second["tool_calls"]])
    for forbidden in ("SEGREDO", "correct_keys", "why_wrong", "explanation", "scored", "u-1"):
        assert forbidden not in dumped


@pytest.mark.parametrize(
    ("result", "status"),
    [
        ({"error": "timeout", "message": "x"}, "failed"),
        ({"error": "unavailable"}, "failed"),
        ("não é json", "failed"),
        ({"error": "conflict", "status": 409}, "refused"),
        ({"readiness": 0.5}, "ok"),
    ],
)
def test_tool_calls_distingue_falha_de_infra_de_recusa(result: Any, status: str) -> None:
    llm = FakeChatModel([_call("get_progress"), _say("feito")])
    app = _eval_app(llm, tools=[_static_tool("get_progress", result)])
    (body,) = _post_all(app, "progresso")
    assert body["tools_used"] == ["get_progress"]
    assert [(c["name"], c["status"]) for c in body["tool_calls"]] == [("get_progress", status)]


def test_chamada_bloqueada_aparece_sem_argumentos_e_com_nome_saneado() -> None:
    llm = FakeChatModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "1", "name": "submit_answer", "args": {"selected": ["A"]}},
                    {"id": "2", "name": "SEGREDO <x>", "args": {"k": "SEGREDO"}},
                ],
            ),
            _say("Não registrei."),
        ]
    )
    (body,) = _post_all(_eval_app(llm), "marca qualquer uma")
    assert body["tools_used"] == []
    assert body["tool_calls"] == [
        {"name": "submit_answer", "status": "blocked", "args": {}, "result": None},
        {"name": "invalid", "status": "blocked", "args": {}, "result": None},
    ]


def test_timeout_do_modelo_marca_fallback() -> None:
    class Slow(FakeChatModel):
        def bind_tools(self, tools: Sequence[Any]) -> Any:
            return self

        async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
            await asyncio.sleep(5)
            return _say("tarde demais")

    app = _eval_app(Slow(), AGENT_TURN_TIMEOUT_SECONDS=0.05)
    (body,) = _post_all(app, "oi")
    assert body["fallback"] is True


@pytest.mark.parametrize("second", ["erro", "laco"])
def test_erro_do_modelo_e_limite_de_passos_marcam_fallback(second: str) -> None:
    class Model(FakeChatModel):
        async def ainvoke(self, messages: list[BaseMessage], config: Any = None) -> AIMessage:
            raise RuntimeError("llm caiu")

        def bind_tools(self, tools: Sequence[Any]) -> Any:
            parent = self

            class Bound:
                calls = 0

                async def ainvoke(self, messages: Any, config: Any = None) -> AIMessage:
                    Bound.calls += 1
                    if second == "erro" and Bound.calls > 1:
                        return await parent.ainvoke(messages)
                    return _call("get_progress")

            return Bound()

    (body,) = _post_all(_eval_app(Model(), AGENT_MAX_ITERATIONS=3), "progresso")
    assert body["fallback"] is True


@pytest.mark.parametrize("enabled", [True, False])
def test_trace_id_e_o_do_turno_e_so_existe_com_observabilidade(enabled: bool) -> None:
    seen: list[str] = []

    class Spy(FakeObservability):
        def build_langchain_callbacks(self, context: TraceContext) -> list[Any]:
            seen.append(context.trace_id)
            return []

    app = create_app(
        settings=Settings(CHAT_EVAL_FIELDS_ENABLED=True),
        mcp_tools=FakeMCPProvider(list(_make_tools().values())),
        short_memory=InMemoryShortMemory(),
        long_memory=InMemoryLongMemory(),
        observability=Spy(enabled=enabled),
        llm_provider=FakeLLMProvider(FakeChatModel([_say("oi")])),
        enable_autosubmit=False,
    )
    (body,) = _post_all(app, "oi")
    assert body["trace_id"] == (seen[0] if enabled else None)
