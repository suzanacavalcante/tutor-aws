"""Tarefa periódica (30 s) de envio automático de simulados completos vencidos (ADR-0014, D-49).

Usa relógio injetável (`Clock`, RNF-15) e invoca `submit_mock_exam` pelo cliente MCP fora do
laço do LLM com `finish_mode="automatic"`.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from app.application.ports import Clock, MCPToolProvider, ShortMemory
from app.domain.mcp import MCPToolCallError, MCPToolNotFoundError, MCPToolsNotLoadedError

logger = logging.getLogger("agent_api.autosubmit")

#: Códigos de erro definitivos (simulado já finalizado ou inexistente) em que o rascunho é limpo.
_TERMINAL_ERROR_CODES = frozenset(
    {
        "mock_exam_already_submitted",
        "mock_exam_already_finished",
        "already_submitted",
        "conflict",
        "not_found",
        "mock_exam_not_found",
    }
)


class MockExamAutoSubmitWorker:
    """Verifica rascunhos completos vencidos e envia automaticamente via MCP."""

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
        self._stopped = False

    async def run_once(self) -> int:
        """Executa uma varredura de rascunhos vencidos; retorna a contagem de envios tratados."""
        if not self._mcp_tools.tools_loaded:
            return 0

        now = self._clock.now()
        available, expired_drafts = self._short_memory.list_expired_full_mock_drafts(now)
        if not available or not expired_drafts:
            return 0

        processed = 0
        for draft in expired_drafts:
            payload: dict[str, Any] = {
                "user_id": draft.user_id,
                "mock_exam_id": draft.mock_exam_id,
                "answers": [
                    {"question_id": qid, "selected": list(choices)}
                    for qid, choices in draft.answers.items()
                ],
                "finish_mode": "automatic",
            }
            try:
                result = await self._mcp_tools.call_tool("submit_mock_exam", payload)
            except (MCPToolsNotLoadedError, MCPToolCallError, MCPToolNotFoundError) as exc:
                logger.warning(
                    "mock exam autosubmit mcp failed",
                    extra={
                        "mock_exam_id": draft.mock_exam_id,
                        "error_type": type(exc).__name__,
                    },
                )
                continue

            error_code = str(result.get("error", "")).strip().lower()
            if not error_code or error_code in _TERMINAL_ERROR_CODES:
                self._short_memory.delete_mock_draft(draft.user_id, draft.mock_exam_id)
                processed += 1
                logger.info(
                    "mock exam autosubmit processed",
                    extra={
                        "mock_exam_id": draft.mock_exam_id,
                        "terminal_error": error_code or None,
                    },
                )
            else:
                logger.warning(
                    "mock exam autosubmit transient tool error",
                    extra={
                        "mock_exam_id": draft.mock_exam_id,
                        "error_code": error_code,
                    },
                )
        return processed

    def start(self) -> None:
        self._stopped = False
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(
            self._loop(),
            name="agent-api-mock-exam-autosubmit",
        )

    async def _loop(self) -> None:
        while not self._stopped:
            try:
                await asyncio.sleep(self._interval_seconds)
                if self._stopped:
                    return
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "mock exam autosubmit loop error",
                    extra={"error_type": type(exc).__name__},
                )

    async def stop(self) -> None:
        self._stopped = True
        task = self._task
        self._task = None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
