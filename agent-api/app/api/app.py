"""Aplicação FastAPI da agent-api: `/chat`, `/history`, `/progress`, `/health` e worker 30s (#34).

Orquestra na camada HTTP:
- Memória curta e vínculo `thread_id ↔ user_id` (`INV-65`, `D-44`, `DS-03`);
- Grafo LangGraph (`TutorGraph`) com `remember` em segundo plano;
- `GET /progress/{user_id}` pela tool MCP `get_progress` fora do laço do LLM (`ADR-0012`);
- Tarefa periódica (30 s, `Clock` injetável) enviando simulados completos vencidos (`ADR-0014`);
- Política explícita de CORS (sem origens externas por padrão; acesso via proxy do Next);
- Erros padronizados (`404`, `422`, `502`, `503`) sem vazar detalhes internos.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Annotated, Any
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import AfterValidator

from app.api.errors import register_exception_handlers
from app.api.middleware import REQUEST_ID_HEADER, request_id_middleware
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    HistoryMessage,
    HistoryResponse,
    normalize_thread_id,
    normalize_user_id,
)
from app.application.autosubmit import MockExamAutoSubmitWorker, reconcile_closed_mock
from app.application.keyed_locks import KeyedLocks
from app.application.ports import (
    Clock,
    LLMProvider,
    LongMemory,
    MCPToolProvider,
    Observability,
    ShortMemory,
)
from app.application.tutor_graph import TutorGraph
from app.config import Settings, get_settings
from app.domain.mcp import MCPToolCallError, MCPToolNotFoundError, MCPToolsNotLoadedError
from app.domain.memory import ChatMessage, MemoryLoadResult
from app.domain.observability import TraceContext
from app.infrastructure.clock import SystemClock
from app.infrastructure.langfuse_observability import create_observability
from app.infrastructure.mcp_client import MCPToolManager
from app.infrastructure.mem0_long_memory import Mem0LongMemory
from app.infrastructure.ollama_llm import OllamaLLMProvider
from app.infrastructure.redis_short_memory import RedisShortMemory
from app.logging import configure_logging

logger = logging.getLogger("agent_api.http")

TOOLS_NOT_LOADED_DETAIL = (
    "Ferramentas do tutor ainda estão sendo carregadas. Tente novamente em instantes."
)
MCP_UNAVAILABLE_DETAIL = (
    "Serviço de ferramentas de estudo temporariamente indisponível. Tente novamente em instantes."
)
THREAD_NOT_FOUND_DETAIL = "Conversa não encontrada."
LLM_GATEWAY_ERROR_DETAIL = (
    "Não foi possível obter resposta do modelo no momento. Tente novamente em instantes."
)
SHORT_MEMORY_UNAVAILABLE_DETAIL = (
    "Histórico de conversas temporariamente indisponível. Tente novamente em instantes."
)


def _parse_cors_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _translate_mcp_progress_error(payload: dict[str, Any]) -> HTTPException:
    error_code = str(payload.get("error", "")).strip().lower()
    if error_code == "not_found":
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aluno não encontrado.",
        )
    if error_code == "validation_error":
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Identificador de aluno inválido.",
        )
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=MCP_UNAVAILABLE_DETAIL,
    )


def create_app(
    *,
    settings: Settings | None = None,
    mcp_tools: MCPToolProvider | None = None,
    short_memory: ShortMemory | None = None,
    long_memory: LongMemory | None = None,
    observability: Observability | None = None,
    llm_provider: LLMProvider | None = None,
    clock: Clock | None = None,
    tutor_graph: TutorGraph | None = None,
    enable_autosubmit: bool = True,
    configure_logs: bool = False,
) -> FastAPI:
    """Fábrica da aplicação FastAPI com todas as dependências injetáveis para testes sem rede."""
    resolved_settings = settings or get_settings()
    if configure_logs:
        configure_logging(resolved_settings.log_level)

    resolved_clock: Clock = clock or SystemClock()
    resolved_mcp: MCPToolProvider = mcp_tools or MCPToolManager(resolved_settings)
    resolved_short: ShortMemory = short_memory or RedisShortMemory(
        resolved_settings, clock=resolved_clock
    )
    resolved_long: LongMemory = long_memory or Mem0LongMemory(resolved_settings)
    resolved_obs: Observability = observability or create_observability(resolved_settings)
    resolved_llm: LLMProvider = llm_provider or OllamaLLMProvider(resolved_settings)
    resolved_graph = tutor_graph or TutorGraph(
        llm_provider=resolved_llm,
        mcp_tools=resolved_mcp,
        short_memory=resolved_short,
        long_memory=resolved_long,
        observability=resolved_obs,
        recall_limit=resolved_settings.long_memory_recall_limit,
        max_iterations=resolved_settings.agent_max_iterations,
        max_tool_calls=resolved_settings.agent_max_tool_calls,
        turn_timeout_seconds=resolved_settings.agent_turn_timeout_seconds,
    )
    autosubmit_worker = MockExamAutoSubmitWorker(
        short_memory=resolved_short,
        mcp_tools=resolved_mcp,
        clock=resolved_clock,
        interval_seconds=resolved_settings.mock_exam_autosubmit_interval_seconds,
    )
    background_tasks: set[asyncio.Task[Any]] = set()
    thread_locks = KeyedLocks()

    def _schedule_remember(user_id: str, message: ChatMessage) -> None:
        async def _run() -> None:
            try:
                await asyncio.to_thread(resolved_long.remember, user_id, [message])
            except Exception as exc:
                logger.warning(
                    "background remember failed",
                    extra={"error_type": type(exc).__name__},
                )

        task = asyncio.create_task(_run(), name="agent-api-remember")
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resolved_settings
        app.state.mcp_tools = resolved_mcp
        app.state.autosubmit_worker = autosubmit_worker
        resolved_mcp.start()
        if enable_autosubmit:
            autosubmit_worker.start()
        try:
            yield
        finally:
            await autosubmit_worker.stop()
            await resolved_mcp.stop()
            if background_tasks:
                await asyncio.gather(*list(background_tasks), return_exceptions=True)
            resolved_obs.shutdown()

    app = FastAPI(title="Tutor AWS — Agent API", version="0.1.0", lifespan=lifespan)

    # Política explícita de CORS: acesso vem do proxy do Next (vazio por padrão, RNF-07).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_parse_cors_origins(resolved_settings.cors_allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", REQUEST_ID_HEADER, "X-User-Id"],
    )
    app.middleware("http")(request_id_middleware)
    register_exception_handlers(app)

    app.state.settings = resolved_settings
    app.state.mcp_tools = resolved_mcp
    app.state.autosubmit_worker = autosubmit_worker

    @app.get("/health")
    async def health() -> dict[str, Any]:
        mcp_status = resolved_mcp.status
        redis_up = await asyncio.to_thread(resolved_short.is_available)
        redis_status = "available" if redis_up else "unavailable"
        long_mem_status = "enabled" if resolved_settings.long_memory_enabled else "disabled"
        langfuse_status = "enabled" if resolved_obs.enabled else "disabled"
        return {
            "status": "ok" if mcp_status.tools_loaded else "degraded",
            "tools_loaded": mcp_status.tools_loaded,
            "tools_count": len(mcp_status.tool_names),
            "dependencies": {
                "redis": redis_status,
                "long_memory": long_mem_status,
                "langfuse": langfuse_status,
            },
        }

    @app.get("/progress/{user_id}")
    async def get_progress(
        user_id: Annotated[str, AfterValidator(normalize_user_id)],
    ) -> dict[str, Any]:
        if not resolved_mcp.tools_loaded:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            )
        try:
            result = await resolved_mcp.call_tool("get_progress", {"user_id": user_id})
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

        if "error" in result:
            raise _translate_mcp_progress_error(result)
        return result

    @app.get("/history/{thread_id}", response_model=HistoryResponse)
    async def get_history(
        thread_id: Annotated[str, AfterValidator(normalize_thread_id)],
        user_id_query: str | None = Query(default=None, alias="user_id"),
        user_id_header: str | None = Header(default=None, alias="X-User-Id"),
    ) -> HistoryResponse:
        user_id = (user_id_query or user_id_header or "").strip()
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="user_id é obrigatório para consultar o histórico.",
            )

        try:
            user_id = normalize_user_id(user_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc

        ownership = await asyncio.to_thread(resolved_short.verify_thread_owner, thread_id, user_id)
        if ownership == "unavailable":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=SHORT_MEMORY_UNAVAILABLE_DETAIL,
            )
        if ownership != "ok":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=THREAD_NOT_FOUND_DETAIL,
            )

        loaded = await asyncio.to_thread(resolved_short.load, thread_id)
        if not loaded.available:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=SHORT_MEMORY_UNAVAILABLE_DETAIL,
            )

        return HistoryResponse(
            thread_id=thread_id,
            user_id=user_id,
            messages=[
                HistoryMessage(
                    role=m.role,
                    content=m.content,
                    created_at=m.created_at.isoformat() if m.created_at else None,
                )
                for m in loaded.messages
            ],
        )

    @app.post("/chat", response_model=ChatResponse, response_model_exclude_unset=True)
    async def chat(request: ChatRequest) -> ChatResponse:
        if not resolved_mcp.tools_loaded:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            )

        if len(request.message) > resolved_settings.max_message_chars:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"Mensagem excede o limite máximo de {resolved_settings.max_message_chars} "
                    "caracteres."
                ),
            )

        thread_id = request.thread_id or str(uuid4())
        # ler, rodar o grafo e gravar não pode se intercalar no mesmo thread (INV-65)
        async with thread_locks.hold(thread_id):
            return await _run_turn(request, thread_id)

    async def _bind_owner(thread_id: str, user_id: str) -> bool:
        bound = await asyncio.to_thread(resolved_short.bind_thread_owner, thread_id, user_id)
        return bound in ("bound", "ok")

    async def _run_turn(request: ChatRequest, thread_id: str) -> ChatResponse:
        # 1) Posse da thread (INV-65, D-01, D-44). Sem posse confirmada, o thread não é lido
        # nem gravado: o turno segue sem histórico, como com o Redis fora (DS-03)
        owned = True
        if request.thread_id is None:
            if request.user_id is not None:
                owned = await _bind_owner(thread_id, request.user_id)
        else:
            ownership = await asyncio.to_thread(
                resolved_short.verify_thread_owner, thread_id, request.user_id
            )
            if ownership == "mismatch" or (ownership == "unowned" and request.user_id):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=THREAD_NOT_FOUND_DETAIL,
                )
            owned = ownership != "unavailable"

        # 2) Memória curta carregada na camada HTTP antes do grafo
        loaded = (
            await asyncio.to_thread(resolved_short.load, thread_id)
            if owned
            else MemoryLoadResult(available=False)
        )
        state, notice = loaded.state, None
        if request.user_id is not None and loaded.available:
            state, notice = await reconcile_closed_mock(
                request.user_id, state, short_memory=resolved_short, mcp_tools=resolved_mcp
            )

        trace_context = TraceContext(
            thread_id=thread_id,
            user_id=request.user_id,
            model=resolved_llm.model_name,
            environment=resolved_settings.app_environment,
        )

        # 3) Invoca o grafo LangGraph (`remember` disparado em segundo plano após responder)
        try:
            turn = await resolved_graph.invoke_turn(
                thread_id=thread_id,
                user_id=request.user_id,
                message=request.message,
                history=loaded.messages,
                state=state,
                redis_available=loaded.available,
                trace_context=trace_context,
                run_remember=False,
            )
        except MCPToolsNotLoadedError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=TOOLS_NOT_LOADED_DETAIL,
            ) from exc
        except Exception as exc:
            logger.warning(
                "chat llm/graph execution failed",
                extra={"error_type": type(exc).__name__},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=LLM_GATEWAY_ERROR_DETAIL,
            ) from exc

        # 4) Modo cadastro: vincula thread_id uma única vez ao user_id retornado por create_user
        effective_user_id = turn.user_id
        if request.user_id is None and turn.created_user_id is not None and owned:
            owned = await _bind_owner(thread_id, turn.created_user_id)

        # 5) Salva memória curta e estado na camada HTTP
        reply = f"{notice}\n\n{turn.reply}" if notice else turn.reply
        now = resolved_clock.now()
        human_msg = ChatMessage(role="human", content=request.message, created_at=now)
        ai_msg = ChatMessage(role="ai", content=reply, created_at=now)
        if owned:
            await asyncio.to_thread(resolved_short.save, thread_id, [human_msg, ai_msg])
            # estado que não foi lido não pode ser sobrescrito por um estado em branco
            if loaded.available:
                await asyncio.to_thread(resolved_short.set_state, thread_id, turn.state)

        # 6) Agenda memória longa fora do caminho crítico da resposta
        if effective_user_id:
            _schedule_remember(effective_user_id, human_msg)

        eval_fields: dict[str, Any] = {}
        if resolved_settings.chat_eval_fields_enabled:
            eval_fields = {
                "tool_calls": [asdict(call) for call in turn.tool_calls],
                "fallback": turn.fallback,
                # sem Langfuse o trace não existe e um score nele ficaria órfão
                "trace_id": trace_context.trace_id if resolved_obs.enabled else None,
            }
        return ChatResponse(
            thread_id=thread_id,
            reply=reply,
            tools_used=list(turn.tools_used),
            user_id=effective_user_id,
            **eval_fields,
        )

    return app
