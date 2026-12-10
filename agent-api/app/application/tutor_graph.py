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
from dataclasses import dataclass, field, replace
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
    GuardDecision,
    detect_s2_answer_leak,
    evaluate_tool_call,
    matches_selection_kind,
    parse_explicit_choices,
)
from app.domain.mcp import (
    READ_ONLY_TOOLS,
    UNCERTAIN_ERROR_CODES,
    MCPToolCallError,
    parse_mcp_tool_result,
)
from app.domain.memory import (
    ChatMessage,
    ConversationState,
    MockExamDraft,
    MockQuestion,
    allowed_tools_for_state,
)
from app.domain.mock_flow import (
    Navigation,
    find_question,
    navigate,
    next_unanswered,
    parse_navigation,
    render_question,
)
from app.domain.observability import GuardReason, TraceContext
from app.domain.prompt import build_system_prompt
from app.domain.tool_trace import ToolCallRecord, record_tool_call, tool_status

logger = logging.getLogger("agent_api.graph")

_MAX_ITERATIONS_FALLBACK_REPLY = (
    "Não consegui concluir todas as etapas desta solicitação dentro do limite de passos. "
    "Pode reformular ou tentar novamente em um passo por vez?"
)
_TIMEOUT_FALLBACK_REPLY = (
    "O tutor demorou mais do que o esperado para responder. Tente novamente em instantes."
)
_LLM_ERROR_FALLBACK_REPLY = (
    "O tutor ficou indisponível no meio do atendimento. O que já foi registrado está mantido; "
    "confira antes de repetir o pedido."
)
_NOTHING_RECORDED = (
    "Nada foi registrado nesta mensagem. Se o aluno tentou responder, peça confirmação "
    "(ex.: 'letra B' ou 'A e C')."
)
_UNCERTAIN_WRITE = (
    "O resultado da chamada anterior é incerto e ela não pode ser repetida neste turno. "
    "Avise o aluno e sugira conferir o progresso."
)
#: Recusas que encerram o item no Estudo: já respondido, fora do prazo ou inexistente.
_FINAL_REFUSALS = frozenset({404, 409})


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
    tool_calls: list[ToolCallRecord]
    fallback: bool
    reply: str
    executed_nodes: list[str]
    iterations: int
    trace_context: TraceContext
    run_remember: bool
    deadline: float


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
    #: Para o eval (#38); o `/chat` só os expõe com `CHAT_EVAL_FIELDS_ENABLED`.
    tool_calls: tuple[ToolCallRecord, ...] = ()
    fallback: bool = False


@dataclass
class _Turn:
    """Dados mutáveis de um turno; nunca compartilhado entre alunos."""

    user_id: str | None
    created_user_id: str | None
    state: ConversationState
    redis_available: bool
    message: str
    trace: TraceContext
    #: Questão avulsa já pendente quando a mensagem chegou: a única que ela pode responder.
    pending_at_start: str | None
    blank_warning_given: bool
    tools_used: list[str] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    served: set[str] = field(default_factory=set)
    submitted: set[str] = field(default_factory=set)
    uncertain: set[str] = field(default_factory=set)
    calls: int = 0
    answered: bool = False
    draft: MockExamDraft | None = None
    show_mock_question: bool = False
    mock_notice: str | None = None
    recorded_notice: str | None = None
    blank_questions: int | None = None

    @property
    def has_effects(self) -> bool:
        return bool(self.tools_used or self.recorded_notice)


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
    except MCPToolCallError:
        return None


def _serialize_tool_output(raw_result: Any) -> str:
    if isinstance(raw_result, str):
        return raw_result
    return json.dumps(raw_result, ensure_ascii=False, default=str)


def _is_error(payload: Mapping[str, Any]) -> bool:
    return "error" in payload or payload.get("ok") is False


def _text_id(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _to_mock_question(raw: Any) -> MockQuestion | None:
    if not isinstance(raw, Mapping) or _text_id(raw.get("id")) is None:
        return None
    options = raw.get("options")
    return MockQuestion(
        question_id=_text_id(raw.get("id")),
        text=str(raw.get("text", "")),
        options=tuple((str(k), str(v)) for k, v in options.items())
        if isinstance(options, Mapping)
        else (),
        multi_select=raw.get("multi_select") is True,
    )


def _tool_message(call_name: str, call_id: str, body: Mapping[str, Any]) -> ToolMessage:
    return ToolMessage(
        content=json.dumps(body, ensure_ascii=False), tool_call_id=call_id, name=call_name
    )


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
        max_tool_calls: int = 6,
        turn_timeout_seconds: float = 30.0,
    ) -> None:
        self._llm_provider = llm_provider
        self._mcp_tools = mcp_tools
        self._short_memory = short_memory
        self._long_memory = long_memory
        self._observability = observability
        self._recall_limit = recall_limit
        self._max_iterations = max_iterations
        self._max_tool_calls = max_tool_calls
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

    async def _load_draft(self, turn: _Turn) -> tuple[bool, MockExamDraft | None]:
        if not turn.user_id or not turn.state.active_mock_exam_id:
            return True, None
        return await asyncio.to_thread(
            self._short_memory.load_mock_draft, turn.user_id, turn.state.active_mock_exam_id
        )

    async def _handle_mock_message(self, turn: _Turn) -> None:
        """Navegação e resposta do simulado são decididas pelo código, antes do LLM (ADR-0014)."""
        if not turn.redis_available:
            return
        _, turn.draft = await self._load_draft(turn)
        draft = turn.draft
        if draft is None:
            return

        command = parse_navigation(turn.message)
        # "voltar" pedido pelo aviso de brancos é voltar à prova, não à questão anterior
        if command is not None and command.kind == "previous" and turn.blank_warning_given:
            command = Navigation("resume")
        if command is not None:
            target = navigate(draft, turn.state.mock_question_id, command)
            if target is None:
                turn.mock_notice = "Essa questão não existe no simulado; nada mudou."
                return
            turn.state = replace(
                turn.state,
                mock_question_id=target,
                pending_question_id=None,
                pending_multi_select=None,
            )
            turn.pending_at_start = None
            turn.show_mock_question = True
            turn.mock_notice = "O aluno mudou de questão; nenhuma resposta foi alterada."
            return

        current = turn.state.mock_question_id
        question = find_question(draft, current)
        if question is None:
            if turn.pending_at_start is None:
                turn.mock_notice = (
                    "Nenhuma questão do simulado está na tela: nada foi registrado. O aluno pode "
                    "dizer 'voltar ao simulado', 'questão N' ou 'entregar o simulado'."
                )
            return

        choices = parse_explicit_choices(turn.message)
        valid = (
            choices is not None
            and set(choices) <= {key for key, _ in question.options}
            and matches_selection_kind(choices, question.multi_select)
        )
        if not valid:
            turn.mock_notice = _NOTHING_RECORDED
            return
        saved = await asyncio.to_thread(
            self._short_memory.save_answer, draft, question.question_id, choices
        )
        if not saved:
            turn.mock_notice = "Não foi possível gravar a resposta; peça para repetir depois."
            return
        turn.draft = draft.with_answer(question.question_id, choices)
        number = draft.questions.index(question) + 1
        turn.recorded_notice = f"Resposta {', '.join(choices)} registrada na questão {number}."
        turn.mock_notice = turn.recorded_notice
        turn.show_mock_question = True
        turn.state = replace(turn.state, mock_question_id=next_unanswered(turn.draft, current))

    async def _on_mock_started(self, turn: _Turn, payload: Mapping[str, Any]) -> str | None:
        """Grava o rascunho e devolve ao LLM um resumo no lugar das questões."""
        mock_id = _text_id(payload.get("id"))
        raw_questions = payload.get("questions")
        if mock_id is None or not turn.user_id or not isinstance(raw_questions, list):
            return None
        questions = tuple(q for raw in raw_questions if (q := _to_mock_question(raw)) is not None)
        kind = "domain" if payload.get("kind") == "domain" else "full"
        deadline_at = _parse_iso_datetime(payload.get("deadline_at"))
        turn.state = replace(
            turn.state,
            pending_question_id=None,
            pending_multi_select=None,
            active_mock_exam_id=mock_id,
            mock_question_id=None,
        )
        if not turn.redis_available or (kind == "full" and deadline_at is None):
            return None
        draft = MockExamDraft(
            user_id=turn.user_id,
            mock_exam_id=mock_id,
            kind=kind,
            deadline_at=deadline_at,
            questions=questions,
        )
        if not await asyncio.to_thread(self._short_memory.save_mock_draft, draft):
            return None
        turn.draft = draft
        turn.show_mock_question = True
        turn.state = replace(turn.state, mock_question_id=next_unanswered(draft, None))
        summary = {key: value for key, value in payload.items() if key != "questions"}
        return json.dumps({**summary, "total_questions": len(questions)}, ensure_ascii=False)

    async def _close_mock(self, turn: _Turn, *, delete_draft: bool) -> None:
        mock_id = turn.state.active_mock_exam_id
        turn.state = replace(turn.state, active_mock_exam_id=None, mock_question_id=None)
        turn.show_mock_question = False
        turn.blank_questions = None
        turn.draft = None
        turn.recorded_notice = None
        if delete_draft and turn.user_id and mock_id and turn.redis_available:
            await asyncio.to_thread(self._short_memory.delete_mock_draft, turn.user_id, mock_id)

    async def _apply_tool_result(
        self, turn: _Turn, tool_name: str, args: Mapping[str, Any], raw_output: Any
    ) -> str:
        """Atualiza o estado pelo retorno estruturado e devolve o conteúdo para o LLM."""
        content = _serialize_tool_output(raw_output)
        payload = _extract_tool_payload(raw_output)
        failed = payload is None or _is_error(payload)
        if failed:
            code = str(payload.get("error")) if payload is not None else None
            if tool_name not in READ_ONLY_TOOLS and (code is None or code in UNCERTAIN_ERROR_CODES):
                turn.uncertain.add(tool_name)
            elif payload is not None and payload.get("status") in _FINAL_REFUSALS:
                # fora do prazo o envio automático ainda precisa do rascunho (ADR-0014)
                if tool_name == "submit_mock_exam":
                    await self._close_mock(turn, delete_draft=False)
                elif tool_name == "submit_answer":
                    turn.state = replace(
                        turn.state, pending_question_id=None, pending_multi_select=None
                    )
            return content

        # Modo cadastro (D-01, INV-58): id lido pelo código do resultado da tool
        if tool_name == "create_user":
            new_id = _text_id(payload.get("id"))
            if new_id is not None:
                turn.user_id = turn.created_user_id = new_id
        elif tool_name == "next_questions":
            question = _to_mock_question(payload)
            if question is not None:
                if question.question_id != turn.pending_at_start:
                    turn.served.add(question.question_id)
                # a letra seguinte é da avulsa: o simulado fica pausado até o aluno voltar
                turn.show_mock_question = False
                turn.state = replace(
                    turn.state,
                    pending_question_id=question.question_id,
                    pending_multi_select=question.multi_select,
                    mock_question_id=None,
                )
        elif tool_name == "submit_answer":
            turn.submitted.add(str(args.get("question_id")))
            turn.answered = True
            turn.state = replace(turn.state, pending_question_id=None, pending_multi_select=None)
        elif tool_name == "start_mock_exam":
            content = await self._on_mock_started(turn, payload) or content
        elif tool_name == "submit_mock_exam":
            await self._close_mock(turn, delete_draft=True)
        return content

    async def _guard(self, turn: _Turn, call_name: str, raw_args: Mapping) -> GuardDecision:
        if turn.calls > self._max_tool_calls:
            return GuardDecision(
                allowed=False,
                tool_name=call_name,
                sanitized_args={},
                block_message="Limite de chamadas de ferramentas deste turno atingido.",
            )
        if call_name in turn.uncertain:
            return GuardDecision(
                allowed=False,
                tool_name=call_name,
                sanitized_args={},
                block_reason=GuardReason.REPEATED_CALL,
                block_message=_UNCERTAIN_WRITE,
                question_id=turn.state.pending_question_id,
                emit_guard_event=True,
            )
        draft_available, draft = True, None
        if call_name == "submit_mock_exam":
            draft_available, draft = await self._load_draft(turn)
        return evaluate_tool_call(
            tool_name=call_name,
            raw_args=raw_args,
            session_user_id=turn.user_id,
            state=turn.state,
            redis_available=turn.redis_available,
            last_user_message=turn.message,
            submitted_question_ids=frozenset(turn.submitted),
            mock_draft=draft,
            mock_draft_available=draft_available,
            served_in_turn=frozenset(turn.served),
            blank_warning_given=turn.blank_warning_given,
        )

    async def _execute_call(
        self,
        turn: _Turn,
        call: Mapping[str, Any],
        tools_by_name: Mapping[str, Any],
        deadline: float,
    ) -> ToolMessage:
        call_name = str(call.get("name", ""))
        call_id = str(call.get("id") or f"call-{turn.calls}-{call_name}")
        raw_args = call.get("args") if isinstance(call.get("args"), Mapping) else {}
        turn.calls += 1

        decision = await self._guard(turn, call_name, raw_args)
        if not decision.allowed:
            if decision.blank_questions is not None:
                turn.blank_questions = decision.blank_questions
                turn.state = replace(turn.state, mock_submit_confirmation_pending=True)
            if decision.emit_guard_event and decision.block_reason is not None:
                self._observability.record_guard_blocked(
                    turn.trace,
                    tool_name=call_name,
                    reason=decision.block_reason,
                    question_id=decision.question_id,
                )
            turn.tool_calls.append(record_tool_call(call_name, "blocked"))
            return _tool_message(
                call_name,
                call_id,
                {
                    "blocked": True,
                    "reason": str(decision.block_reason or "disallowed_by_state"),
                    "message": decision.block_message,
                },
            )

        tool_obj = tools_by_name.get(call_name)
        remaining = deadline - asyncio.get_running_loop().time()
        if tool_obj is None or remaining <= 0:
            turn.tool_calls.append(record_tool_call(call_name, "failed"))
            return _tool_message(
                call_name, call_id, {"error": "Ferramenta indisponível neste turno."}
            )

        try:
            raw_output = await asyncio.wait_for(
                tool_obj.ainvoke(decision.sanitized_args), timeout=remaining
            )
        except Exception as exc:
            logger.warning(
                "agent mcp tool execution failed",
                extra={"tool_name": call_name, "error_type": type(exc).__name__},
            )
            raw_output = {
                "error": "unavailable",
                "message": "Falha temporária ao executar a ferramenta de estudo.",
            }

        # `tools_used` derivado exclusivamente de ToolMessages realmente executados
        turn.tools_used.append(call_name)
        payload = _extract_tool_payload(raw_output)
        turn.tool_calls.append(
            record_tool_call(
                call_name, tool_status(payload), args=decision.sanitized_args, payload=payload
            )
        )
        content = await self._apply_tool_result(
            turn, call_name, decision.sanitized_args, raw_output
        )
        return ToolMessage(content=content, tool_call_id=call_id, name=call_name)

    def _mock_footer(self, turn: _Turn) -> str | None:
        """Texto do próprio código: o aluno sempre vê a questão que vai receber a letra."""
        parts: list[str] = []
        draft = turn.draft
        if turn.recorded_notice:
            parts.append(turn.recorded_notice)
        if draft is not None and turn.show_mock_question:
            question_id = turn.state.mock_question_id
            rendered = render_question(draft, question_id) if question_id else None
            parts.append(
                rendered
                or f"Todas as {len(draft.questions)} questões têm resposta. Diga 'entregar o "
                "simulado' para enviar ou 'questão N' para rever."
            )
        if turn.blank_questions is not None:
            count = turn.blank_questions
            missing = "Falta 1 questão" if count == 1 else f"Faltam {count} questões"
            parts.append(
                f"{missing} sem resposta. Quer entregar assim mesmo? "
                'Responda "sim" para enviar ou "voltar" para revisar.'
            )
        return "\n\n".join(parts) or None

    async def _agent_node(self, state: TutorGraphState) -> dict[str, Any]:
        nodes = [*state.get("executed_nodes", []), "agent"]
        conv_state = state.get("conversation_state", ConversationState())
        turn = _Turn(
            user_id=state.get("user_id"),
            created_user_id=state.get("created_user_id"),
            state=replace(conv_state, mock_submit_confirmation_pending=False),
            redis_available=state.get("redis_available", True),
            message=state.get("last_user_message", ""),
            trace=state["trace_context"],
            pending_at_start=conv_state.pending_question_id,
            blank_warning_given=conv_state.mock_submit_confirmation_pending,
        )
        deadline = state["deadline"]
        await self._handle_mock_message(turn)

        callbacks = self._observability.build_langchain_callbacks(turn.trace)
        invoke_config: dict[str, Any] = {"callbacks": callbacks} if callbacks else {}
        tools_by_name = {tool.name: tool for tool in self._mcp_tools.get_tools()}
        chat_model = self._llm_provider.get_chat_model()
        loop_messages: list[BaseMessage] = [
            *_to_langchain_history(state.get("history", ())),
            HumanMessage(content=turn.message),
        ]
        reply_text = ""
        fallback = False
        iterations = 0

        for iteration in range(1, self._max_iterations + 1):
            iterations = iteration
            allowed_names = allowed_tools_for_state(
                has_user_id=bool(turn.user_id),
                redis_available=turn.redis_available,
                state=turn.state,
            )
            # Modo cadastro (D-01, INV-58): sem user_id, expõe apenas create_user.
            if not turn.user_id:
                allowed_names = ("create_user",)

            visible_tools = [tools_by_name[name] for name in allowed_names if name in tools_by_name]
            mock_question = None
            if turn.draft is not None and turn.state.mock_question_id:
                mock_question = render_question(turn.draft, turn.state.mock_question_id)
            system_prompt = build_system_prompt(
                user_id=turn.user_id,
                recalled_memories=state.get("recalled_memories", ()),
                state=turn.state,
                redis_available=turn.redis_available,
                mock_question=mock_question,
                mock_notice=turn.mock_notice,
            )
            runnable = chat_model.bind_tools(visible_tools) if visible_tools else chat_model

            try:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError
                ai_message = await asyncio.wait_for(
                    runnable.ainvoke(
                        [SystemMessage(content=system_prompt), *loop_messages],
                        config=invoke_config,
                    ),
                    timeout=remaining,
                )
            except TimeoutError:
                logger.warning("agent turn timeout", extra={"iteration": iteration})
                reply_text, fallback = _TIMEOUT_FALLBACK_REPLY, True
                break
            except Exception as exc:
                # sem nada gravado, a borda responde com erro (QA-08); com escrita feita, o
                # turno precisa terminar para o `user_id` e o estado não se perderem
                if not turn.has_effects:
                    raise
                logger.warning("agent llm failed", extra={"error_type": type(exc).__name__})
                reply_text, fallback = _LLM_ERROR_FALLBACK_REPLY, True
                break

            loop_messages.append(ai_message)
            tool_calls = getattr(ai_message, "tool_calls", None) or []

            if not tool_calls:
                reply_text = _message_text(ai_message).strip()
                break

            if iteration >= self._max_iterations:
                logger.warning("agent max iterations reached", extra={"iterations": iteration})
                reply_text, fallback = _MAX_ITERATIONS_FALLBACK_REPLY, True
                break

            for call in tool_calls:
                loop_messages.append(await self._execute_call(turn, call, tools_by_name, deadline))

        # questão avulsa servida mas não apresentada não pode receber a próxima letra
        if fallback and turn.state.pending_question_id in turn.served:
            turn.state = replace(turn.state, pending_question_id=None, pending_multi_select=None)

        # Detector S2 em modo de registro (ADR-0013): só observa, nunca bloqueia.
        pending = None if turn.answered else turn.state.pending_question_id
        watched = pending or turn.state.mock_question_id
        s2_reason = detect_s2_answer_leak(reply_text, has_pending_question=bool(watched))
        if s2_reason is not None:
            self._observability.record_s2_event(turn.trace, reason=s2_reason, question_id=watched)

        footer = self._mock_footer(turn)
        if footer:
            reply_text = f"{reply_text}\n\n{footer}".strip()

        return {
            "user_id": turn.user_id,
            "created_user_id": turn.created_user_id,
            "conversation_state": turn.state,
            "tools_used": turn.tools_used,
            "tool_calls": turn.tool_calls,
            "fallback": fallback,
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
            "tool_calls": [],
            "fallback": False,
            "reply": "",
            "executed_nodes": [],
            "iterations": 0,
            "trace_context": resolved_trace,
            "run_remember": run_remember,
            # prazo único do turno (RNF-14): recall, LLM e tools consomem o mesmo orçamento
            "deadline": asyncio.get_running_loop().time() + self._turn_timeout_seconds,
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
            tool_calls=tuple(final_state.get("tool_calls", [])),
            fallback=final_state.get("fallback", False),
        )
