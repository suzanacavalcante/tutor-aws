"""Envio automático de simulados completos vencidos e acerto do estado do chat (ADR-0014, D-49).

Usa relógio injetável (`Clock`, RNF-15) e chama as tools pelo cliente MCP fora do laço do LLM.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import replace

from app.application.ports import Clock, MCPToolProvider, ShortMemory
from app.domain.memory import ConversationState, MockExamDraft
from app.domain.mock_flow import mock_exam_status

logger = logging.getLogger("agent_api.autosubmit")

#: O Estudo recusou o conteúdo: reenviar o mesmo envio daria a mesma recusa.
_REFUSED_ERRORS = frozenset({"validation_error", "request_rejected"})

# Textos ao aluno: premissa da #34, não aprovada.
_CLOSED_MOCK_NOTICES = {
    "finished": (
        "O simulado anterior já foi enviado e corrigido. Peça seu progresso para ver o resultado."
    ),
    "closed": "O simulado anterior foi encerrado e não aceita mais respostas.",
}


class MockExamAutoSubmitWorker:
    """Verifica rascunhos completos vencidos e envia automaticamente via MCP.

    Todo envio é precedido de `get_progress` (P-03): um envio de resultado incerto só se repete
    se o Estudo ainda mostrar o simulado em andamento. Não depende de memória do processo, então
    vale também depois de um reinício.
    """

    def __init__(
        self,
        *,
        short_memory: ShortMemory,
        mcp_tools: MCPToolProvider,
        clock: Clock,
        interval_seconds: float = 30.0,
    ) -> None:
        self._short_memory = short_memory
        self._mcp_tools = mcp_tools
        self._clock = clock
        self._interval_seconds = interval_seconds
        self._task: asyncio.Task[None] | None = None

    async def run_once(self) -> int:
        """Uma varredura; devolve quantos rascunhos saíram da fila de envio."""
        if not self._mcp_tools.tools_loaded:
            return 0

        available, drafts = await asyncio.to_thread(
            self._short_memory.list_expired_full_mock_drafts, self._clock.now()
        )
        if not available:
            return 0

        processed = 0
        for draft in drafts:
            try:
                processed += await self._handle(draft)
            except Exception as exc:
                logger.warning(
                    "mock exam autosubmit failed",
                    extra={
                        "mock_exam_id": draft.mock_exam_id,
                        "error_type": type(exc).__name__,
                    },
                )
        return processed

    async def _handle(self, draft: MockExamDraft) -> bool:
        progress = await self._mcp_tools.call_tool("get_progress", {"user_id": draft.user_id})
        status = mock_exam_status(progress, draft.mock_exam_id, kind=draft.kind)
        if status in ("finished", "closed") or progress.get("error") == "not_found":
            return await self._discard(draft, status)
        if status != "in_progress":
            return False

        result = await self._mcp_tools.call_tool(
            "submit_mock_exam",
            {
                "user_id": draft.user_id,
                "mock_exam_id": draft.mock_exam_id,
                "answers": {qid: list(choices) for qid, choices in draft.answers.items()},
                "finish_mode": "automatic",
            },
        )
        error = result.get("error")
        # `conflict` não entra: a Study API também o devolve com o simulado ainda em andamento; o
        # `get_progress` do ciclo seguinte decide
        if error is None or error == "not_found":
            return await self._discard(draft, error or "submitted")

        logger.warning(
            "mock exam autosubmit tool error",
            extra={"mock_exam_id": draft.mock_exam_id, "error_code": str(error)},
        )
        if error in _REFUSED_ERRORS:
            # o rascunho fica até o TTL: são as respostas do aluno
            return await asyncio.to_thread(
                self._short_memory.unschedule_mock_draft, draft.user_id, draft.mock_exam_id
            )
        return False

    async def _discard(self, draft: MockExamDraft, outcome: str) -> bool:
        await asyncio.to_thread(
            self._short_memory.delete_mock_draft, draft.user_id, draft.mock_exam_id
        )
        logger.info(
            "mock exam autosubmit processed",
            extra={"mock_exam_id": draft.mock_exam_id, "outcome": outcome},
        )
        return True

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(
            self._loop(),
            name="agent-api-mock-exam-autosubmit",
        )

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self._interval_seconds)
            try:
                await self.run_once()
            except Exception as exc:
                logger.warning(
                    "mock exam autosubmit loop error",
                    extra={"error_type": type(exc).__name__},
                )

    async def stop(self) -> None:
        task = self._task
        self._task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def reconcile_closed_mock(
    user_id: str,
    state: ConversationState,
    *,
    short_memory: ShortMemory,
    mcp_tools: MCPToolProvider,
) -> tuple[ConversationState, str | None]:
    """Tira da conversa o simulado que o Estudo já encerrou e devolve o aviso ao aluno.

    Só consulta o Estudo quando o rascunho do simulado ativo não existe mais; sem confirmação
    (Redis ou MCP fora, ou resposta que não permite concluir), o estado fica como está.
    """
    mock_id = state.active_mock_exam_id
    if not mock_id:
        return state, None
    available, draft = await asyncio.to_thread(short_memory.load_mock_draft, user_id, mock_id)
    if not available or draft is not None:
        return state, None
    try:
        progress = await mcp_tools.call_tool("get_progress", {"user_id": user_id})
    except Exception as exc:
        logger.warning("mock exam state check failed", extra={"error_type": type(exc).__name__})
        return state, None
    notice = _CLOSED_MOCK_NOTICES.get(mock_exam_status(progress, mock_id))
    if notice is None:
        return state, None
    cleared = replace(
        state,
        active_mock_exam_id=None,
        mock_question_id=None,
        mock_submit_confirmation_pending=False,
    )
    return cleared, notice
