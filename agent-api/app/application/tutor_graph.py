"""Grafo LangGraph `recall → agent → remember` com nó de guarda A1/A2/S2 (ADR-0006, ADR-0013).

Exceção arquitetural documentada (D-38, #33): este módulo em `app/application/` importa
`langgraph` e `langchain_core` para orquestrar o `StateGraph` sem acoplar `app/domain/`
a bibliotecas externas.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app.application.ports import (
    LLMProvider,
    LongMemory,
    MCPToolProvider,
    Observability,
    ShortMemory,
)
from app.domain.guards import (
    detect_s2_answer_leak,
    evaluate_tool_call,
    parse_explicit_choices,
)
from app.domain.mcp import parse_mcp_tool_result
from app.domain.memory import (
    ChatMessage,
    ConversationState,
    MockExamDraft,
    allowed_tools_for_state,
)
from app.domain.observability import TraceContext
from app.domain.prompt import build_system_prompt

logger = logging.getLogger("agent_api.graph")

_MAX_ITERATIONS_FALLBACK_REPLY = (
    "Não consegui concluir todas as etapas desta solicitação dentro do limite de passos. "
    "Pode reformular ou tentar novamente em um passo por vez?"
)
_TIMEOUT_FALLBACK_REPLY = (
    "O tutor demorou mais do que o esperado para responder. Tente novamente em instantes."
)


class TutorGraphState(TypedDict, total=False):
    """Estado trafegado entre os 3 nós (`recall`, `agent`, `remember`) do `StateGraph`."""

    thread_id: str
    user_id: str | None
    created_user_id: str | None
    last_user_message: str
    history: tuple[ChatMessage, ...]
    recalled_memories: tuple[str, ...]
    conversation_state: ConversationState
    redis_available: bool
    tools_used: list[str]
    reply: str
    executed_nodes: list[str]
    iterations: int
    trace_context: TraceContext
    run_remember: bool


@dataclass(frozen=True)
class TutorTurnResult:
    """Resultado estruturado devolvido após a execução de um turno do grafo."""

    reply: str
    user_id: str | None
    created_user_id: str | None
    tools_used: tuple[str, ...]
    state: ConversationState
    recalled_memories: tuple[str, ...]
    executed_nodes: tuple[str, ...]
    iterations: int


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return str(content)


def _to_langchain_history(history: Sequence[ChatMessage]) -> list[BaseMessage]:
    converted: list[BaseMessage] = []
    for msg in history:
        if msg.role == "human":
            converted.append(HumanMessage(content=msg.content))
        else:
            converted.append(AIMessage(content=msg.content))
    return converted


def _parse_iso_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _extract_tool_payload(raw_result: Any) -> dict[str, Any] | None:
    try:
        return parse_mcp_tool_result(raw_result)
    except Exception:
        return None


def _serialize_tool_output(raw_result: Any) -> str:
    if isinstance(raw_result, str):
        return raw_result
    return json.dumps(raw_result, ensure_ascii=False, default=str)


class TutorGraph:
    """Orquestra o turno de conversa via LangGraph `StateGraph` (`recall → agent → remember`)."""

    def __init__(
        self,
        *,
        llm_provider: LLMProvider,
        mcp_tools: MCPToolProvider,
        short_memory: ShortMemory,
        long_memory: LongMemory,
        observability: Observability,
        recall_limit: int = 5,
        max_iterations: int = 6,
        turn_timeout_seconds: float = 30.0,
    ) -> None:
        self._llm_provider = llm_provider
        self._mcp_tools = mcp_tools
        self._short_memory = short_memory
        self._long_memory = long_memory
        self._observability = observability
        self._recall_limit = recall_limit
        self._max_iterations = max_iterations
        self._turn_timeout_seconds = turn_timeout_seconds
        self._compiled = self._build_graph()

    def _build_graph(self) -> Any:
        builder: StateGraph = StateGraph(TutorGraphState)
        builder.add_node("recall", self._recall_node)
        builder.add_node("agent", self._agent_node)
        builder.add_node("remember", self._remember_node)

        builder.add_edge(START, "recall")
        builder.add_edge("recall", "agent")
        builder.add_edge("agent", "remember")
        builder.add_edge("remember", END)
        return builder.compile()

    async def _recall_node(self, state: TutorGraphState) -> dict[str, Any]:
        nodes = [*state.get("executed_nodes", []), "recall"]
        user_id = state.get("user_id")
        last_msg = state.get("last_user_message", "")
        if not user_id or not last_msg.strip():
            return {"recalled_memories": (), "executed_nodes": nodes}

        recalled = await asyncio.to_thread(
            self._long_memory.recall,
            user_id,
            last_msg,
            limit=self._recall_limit,
        )
        return {"recalled_memories": tuple(recalled), "executed_nodes": nodes}

    def _record_mock_partial_answer(
        self,
        *,
        user_id: str | None,
        conv_state: ConversationState,
        redis_available: bool,
        last_user_message: str,
    ) -> None:
        """Registra resposta parcial explícita no rascunho do simulado pelo parser da A2."""
        if (
            not user_id
            or not redis_available
            or not conv_state.active_mock_exam_id
            or not conv_state.pending_question_id
        ):
            return
        choices = parse_explicit_choices(last_user_message)
        if not choices:
            return
        ok, draft = self._short_memory.load_mock_draft(user_id, conv_state.active_mock_exam_id)
        if ok and draft is not None:
            self._short_memory.save_answer(draft, conv_state.pending_question_id, choices)

    def _apply_tool_state_updates(
        self,
        *,
        tool_name: str,
        payload: dict[str, Any] | None,
        user_id: str | None,
        created_user_id: str | None,
        conv_state: ConversationState,
        redis_available: bool,
        submitted_question_ids: set[str],
    ) -> tuple[str | None, str | None, ConversationState, bool]:
        """Atualiza `user_id` e `ConversationState` a partir do retorno estruturado da tool."""
        answered_in_turn = False
        if not payload or "error" in payload:
            return user_id, created_user_id, conv_state, answered_in_turn

        # Modo cadastro (D-01, INV-58): id lido pelo código do resultado da tool
        if tool_name == "create_user":
            new_id = payload.get("user_id") or payload.get("id")
            if isinstance(new_id, str) and new_id.strip():
                cleaned_id = new_id.strip()
                return cleaned_id, cleaned_id, conv_state, answered_in_turn

        if tool_name == "next_questions":
            questions = payload.get("questions")
            if isinstance(questions, list) and questions and isinstance(questions[0], Mapping):
                qid = questions[0].get("question_id") or questions[0].get("id")
                if isinstance(qid, str) and qid.strip():
                    conv_state = ConversationState(
                        pending_question_id=qid.strip(),
                        active_mock_exam_id=conv_state.active_mock_exam_id,
                    )

        elif tool_name == "submit_answer":
            if conv_state.pending_question_id:
                submitted_question_ids.add(conv_state.pending_question_id)
            conv_state = ConversationState(
                pending_question_id=None,
                active_mock_exam_id=conv_state.active_mock_exam_id,
            )
            answered_in_turn = True

        elif tool_name == "start_mock_exam":
            mock_id = payload.get("mock_exam_id") or payload.get("id")
            if isinstance(mock_id, str) and mock_id.strip() and user_id:
                cleaned_mock_id = mock_id.strip()
                kind = "domain" if payload.get("kind") == "domain" else "full"
                deadline_at = _parse_iso_datetime(payload.get("deadline_at"))
                first_qid: str | None = None
                questions = payload.get("questions")
                if isinstance(questions, list) and questions and isinstance(questions[0], Mapping):
                    raw_qid = questions[0].get("question_id") or questions[0].get("id")
                    if isinstance(raw_qid, str) and raw_qid.strip():
                        first_qid = raw_qid.strip()
                conv_state = ConversationState(
                    pending_question_id=first_qid,
                    active_mock_exam_id=cleaned_mock_id,
                )
                if redis_available and (kind == "domain" or deadline_at is not None):
                    draft = MockExamDraft(
                        user_id=user_id,
                        mock_exam_id=cleaned_mock_id,
                        kind=kind,
                        deadline_at=deadline_at,
                    )
                    self._short_memory.save_mock_draft(draft)

        elif tool_name == "submit_mock_exam":
            finished_id = conv_state.active_mock_exam_id
            conv_state = ConversationState(
                pending_question_id=None,
                active_mock_exam_id=None,
            )
            if user_id and finished_id and redis_available:
                self._short_memory.delete_mock_draft(user_id, finished_id)

        return user_id, created_user_id, conv_state, answered_in_turn

    async def _agent_node(self, state: TutorGraphState) -> dict[str, Any]:
        nodes = [*state.get("executed_nodes", []), "agent"]
        user_id = state.get("user_id")
        created_user_id = state.get("created_user_id")
        last_user_message = state.get("last_user_message", "")
        history = state.get("history", ())
        recalled = state.get("recalled_memories", ())
        conv_state = state.get("conversation_state", ConversationState())
        redis_available = state.get("redis_available", True)
        trace_context = state["trace_context"]

        self._record_mock_partial_answer(
            user_id=user_id,
            conv_state=conv_state,
            redis_available=redis_available,
            last_user_message=last_user_message,
        )

        callbacks = self._observability.build_langchain_callbacks(trace_context)
        invoke_config: dict[str, Any] = {"callbacks": callbacks} if callbacks else {}

        all_tools = self._mcp_tools.get_tools()
        tools_by_name = {tool.name: tool for tool in all_tools}
        chat_model = self._llm_provider.get_chat_model()

        loop_messages: list[BaseMessage] = [
            *_to_langchain_history(history),
            HumanMessage(content=last_user_message),
        ]
        tools_used: list[str] = []
        submitted_question_ids: set[str] = set()
        answered_in_turn = False
        reply_text = ""
        iterations = 0

        for iteration in range(1, self._max_iterations + 1):
            iterations = iteration
            allowed_names = allowed_tools_for_state(
                has_user_id=bool(user_id),
                redis_available=redis_available,
                state=conv_state,
            )
            # Modo cadastro (D-01, INV-58): sem user_id, expõe apenas create_user.
            if not user_id:
                allowed_names = ("create_user",)

            visible_tools = [tools_by_name[name] for name in allowed_names if name in tools_by_name]
            system_prompt = build_system_prompt(
                user_id=user_id,
                recalled_memories=recalled,
                state=conv_state,
                redis_available=redis_available,
            )
            messages_for_llm: list[BaseMessage] = [
                SystemMessage(content=system_prompt),
                *loop_messages,
            ]
            runnable = chat_model.bind_tools(visible_tools) if visible_tools else chat_model

            try:
                ai_message = await asyncio.wait_for(
                    runnable.ainvoke(messages_for_llm, config=invoke_config),
                    timeout=self._turn_timeout_seconds,
                )
            except TimeoutError:
                logger.warning("agent turn llm timeout", extra={"iteration": iteration})
                reply_text = _TIMEOUT_FALLBACK_REPLY
                break

            loop_messages.append(ai_message)
            tool_calls = getattr(ai_message, "tool_calls", None) or []

            if not tool_calls:
                reply_text = _message_text(ai_message).strip()
                break

            if iteration >= self._max_iterations:
                logger.warning("agent max iterations reached", extra={"iterations": iteration})
                reply_text = _MAX_ITERATIONS_FALLBACK_REPLY
                break

            for call in tool_calls:
                call_name = str(call.get("name", ""))
                call_id = str(call.get("id", f"call-{iteration}-{call_name}"))
                raw_args = call.get("args") if isinstance(call.get("args"), Mapping) else {}

                mock_draft: MockExamDraft | None = None
                mock_draft_available = True
                if call_name == "submit_mock_exam" and user_id and conv_state.active_mock_exam_id:
                    mock_draft_available, mock_draft = self._short_memory.load_mock_draft(
                        user_id, conv_state.active_mock_exam_id
                    )

                decision = evaluate_tool_call(
                    tool_name=call_name,
                    raw_args=raw_args,
                    session_user_id=user_id,
                    state=conv_state,
                    redis_available=redis_available,
                    last_user_message=last_user_message,
                    submitted_question_ids=frozenset(submitted_question_ids),
                    mock_draft=mock_draft,
                    mock_draft_available=mock_draft_available,
                )

                if not decision.allowed:
                    if decision.emit_guard_event and decision.block_reason is not None:
                        self._observability.record_guard_blocked(
                            trace_context,
                            tool_name=call_name,
                            reason=decision.block_reason,
                            question_id=decision.question_id,
                        )
                    loop_messages.append(
                        ToolMessage(
                            content=json.dumps(
                                {
                                    "blocked": True,
                                    "reason": str(decision.block_reason or "disallowed_by_state"),
                                    "message": decision.block_message,
                                },
                                ensure_ascii=False,
                            ),
                            tool_call_id=call_id,
                            name=call_name,
                        )
                    )
                    continue

                tool_obj = tools_by_name.get(call_name)
                if tool_obj is None:
                    loop_messages.append(
                        ToolMessage(
                            content=json.dumps(
                                {"error": f"Tool '{call_name}' não encontrada."},
                                ensure_ascii=False,
                            ),
                            tool_call_id=call_id,
                            name=call_name,
                        )
                    )
                    continue

                try:
                    raw_output = await asyncio.wait_for(
                        tool_obj.ainvoke(decision.sanitized_args),
                        timeout=self._turn_timeout_seconds,
                    )
                except Exception as exc:
                    logger.warning(
                        "agent mcp tool execution failed",
                        extra={"tool_name": call_name, "error_type": type(exc).__name__},
                    )
                    raw_output = {
                        "error": "tool_execution_failed",
                        "message": "Falha temporária ao executar a ferramenta de estudo.",
                    }

                # `tools_used` derivado exclusivamente de ToolMessages realmente executados
                tools_used.append(call_name)
                loop_messages.append(
                    ToolMessage(
                        content=_serialize_tool_output(raw_output),
                        tool_call_id=call_id,
                        name=call_name,
                    )
                )

                payload = _extract_tool_payload(raw_output)
                user_id, created_user_id, conv_state, answered_now = self._apply_tool_state_updates(
                    tool_name=call_name,
                    payload=payload,
                    user_id=user_id,
                    created_user_id=created_user_id,
                    conv_state=conv_state,
                    redis_available=redis_available,
                    submitted_question_ids=submitted_question_ids,
                )
                if answered_now:
                    answered_in_turn = True

        # Detector S2 em modo de registro (ADR-0013): só observa, nunca bloqueia.
        s2_reason = detect_s2_answer_leak(
            reply_text,
            has_pending_question=bool(conv_state.pending_question_id and not answered_in_turn),
        )
        if s2_reason is not None:
            self._observability.record_s2_event(
                trace_context,
                reason=s2_reason,
                question_id=conv_state.pending_question_id,
            )

        return {
            "user_id": user_id,
            "created_user_id": created_user_id,
            "conversation_state": conv_state,
            "tools_used": tools_used,
            "reply": reply_text,
            "executed_nodes": nodes,
            "iterations": iterations,
        }

    async def _remember_node(self, state: TutorGraphState) -> dict[str, Any]:
        nodes = [*state.get("executed_nodes", []), "remember"]
        if not state.get("run_remember", True):
            return {"executed_nodes": nodes}
        user_id = state.get("user_id")
        last_msg = state.get("last_user_message", "")
        if not user_id or not last_msg.strip():
            return {"executed_nodes": nodes}

        await asyncio.to_thread(
            self._long_memory.remember,
            user_id,
            [ChatMessage(role="human", content=last_msg)],
        )
        return {"executed_nodes": nodes}

    async def invoke_turn(
        self,
        *,
        thread_id: str,
        user_id: str | None,
        message: str,
        history: Sequence[ChatMessage] = (),
        state: ConversationState | None = None,
        redis_available: bool = True,
        trace_context: TraceContext | None = None,
        run_remember: bool = True,
    ) -> TutorTurnResult:
        """Executa um turno completo (`recall → agent → remember`) com rastreabilidade."""
        resolved_trace = trace_context or TraceContext(
            thread_id=thread_id,
            user_id=user_id,
            model=self._llm_provider.model_name,
        )
        initial_state: TutorGraphState = {
            "thread_id": thread_id,
            "user_id": user_id,
            "created_user_id": None,
            "last_user_message": message,
            "history": tuple(history),
            "recalled_memories": (),
            "conversation_state": state or ConversationState(),
            "redis_available": redis_available,
            "tools_used": [],
            "reply": "",
            "executed_nodes": [],
            "iterations": 0,
            "trace_context": resolved_trace,
            "run_remember": run_remember,
        }
        final_state: TutorGraphState = await self._compiled.ainvoke(initial_state)
        return TutorTurnResult(
            reply=final_state.get("reply", ""),
            user_id=final_state.get("user_id"),
            created_user_id=final_state.get("created_user_id"),
            tools_used=tuple(final_state.get("tools_used", [])),
            state=final_state.get("conversation_state", ConversationState()),
            recalled_memories=tuple(final_state.get("recalled_memories", ())),
            executed_nodes=tuple(final_state.get("executed_nodes", [])),
            iterations=final_state.get("iterations", 0),
        )
