"""Envio automático de simulados contra o `create_mcp_server` real do `mcp-server` (#34).

Só a Study API atrás do servidor é fake: o contrato das tools (formato de `answers`, dicts de erro
e `get_progress`) é o de produção.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from test_mcp_tools_loader import (
    SwitchableASGITransport,
    _make_httpx_factory,
    _test_settings,
    create_real_mcp_server,
)

from app.application.autosubmit import MockExamAutoSubmitWorker, reconcile_closed_mock
from app.domain.memory import ConversationState, MockExamDraft
from app.infrastructure.in_memory_short_memory import InMemoryShortMemory
from app.infrastructure.mcp_client import MCPToolManager

T0 = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)
DEADLINE = T0 + timedelta(minutes=90)


class FakeClock:
    def __init__(self, current: datetime = T0) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


class ExamStudyGateway:
    """Estados de simulado da Study API; os erros usam o dict do `mcp-server`."""

    def __init__(self) -> None:
        self.status: dict[str, str] = {"exam-1": "in_progress"}
        self.submissions: list[dict[str, Any]] = []
        self.progress_calls = 0
        #: erros dos próximos envios: (código, status HTTP, o envio chegou a ser aplicado)
        self.submit_errors: list[tuple[str, int | None, bool]] = []
        self.progress_error: str | None = None
        self.on_submit: Any = None

    def get_progress(self, user_id: str) -> dict[str, Any]:
        self.progress_calls += 1
        if self.progress_error:
            return {"ok": False, "error": self.progress_error, "message": "x", "status": None}
        active = [i for i, state in self.status.items() if state == "in_progress"]
        return {
            "user_id": user_id,
            "active_mock_exam": {"id": active[0], "kind": "full"} if active else None,
            "mock_history": [{"id": i} for i, state in self.status.items() if state == "finished"],
        }

    def submit_mock_exam(
        self, user_id: str, mock_exam_id: str, *, answers: Any, finish_mode: str
    ) -> dict[str, Any]:
        self.submissions.append(
            {
                "user_id": user_id,
                "mock_exam_id": mock_exam_id,
                "answers": answers,
                "finish_mode": finish_mode,
            }
        )
        if self.on_submit:
            self.on_submit()
        if self.submit_errors:
            error, status, applied = self.submit_errors.pop(0)
            if applied:
                self.status[mock_exam_id] = "finished"
            return {"ok": False, "error": error, "message": "falhou", "status": status}
        self.status[mock_exam_id] = "finished"
        return {"id": mock_exam_id, "score_pct": 50.0}


def _draft(mock_exam_id: str = "exam-1", user_id: str = "u-1") -> MockExamDraft:
    return MockExamDraft(
        user_id=user_id,
        mock_exam_id=mock_exam_id,
        kind="full",
        deadline_at=DEADLINE,
        answers={"q-1": ("A",), "q-2": ("B", "D")},
    )


def _run(scenario: Any) -> None:
    gateway = ExamStudyGateway()

    async def run() -> None:
        server = create_real_mcp_server(gateway)
        transport = SwitchableASGITransport(server.streamable_http_app())
        manager = MCPToolManager(
            _test_settings(), httpx_client_factory=_make_httpx_factory(transport)
        )
        async with server.session_manager.run():
            assert await manager.reload()
            clock = FakeClock()
            memory = InMemoryShortMemory(clock=clock)
            assert memory.save_mock_draft(_draft())
            clock.current = DEADLINE + timedelta(minutes=1)
            worker = MockExamAutoSubmitWorker(short_memory=memory, mcp_tools=manager, clock=clock)
            try:
                await scenario(worker, gateway, memory, manager, transport)
            finally:
                await manager.stop()

    asyncio.run(run())


def _has_draft(memory: InMemoryShortMemory) -> bool:
    return memory.load_mock_draft("u-1", "exam-1")[1] is not None


def test_envia_o_mapa_de_respostas_ao_mcp_server_real_e_remove_o_rascunho() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        assert await worker.run_once() == 1
        assert gateway.submissions == [
            {
                "user_id": "u-1",
                "mock_exam_id": "exam-1",
                "answers": {"q-1": ["A"], "q-2": ["B", "D"]},
                "finish_mode": "automatic",
            }
        ]
        assert not _has_draft(memory)
        assert await worker.run_once() == 0
        assert len(gateway.submissions) == 1

    _run(scenario)


def test_antes_do_prazo_nada_e_enviado() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        worker._clock.current = DEADLINE - timedelta(seconds=1)
        assert await worker.run_once() == 0
        assert gateway.submissions == [] and gateway.progress_calls == 0

    _run(scenario)


@pytest.mark.parametrize("error", ["timeout", "unavailable", "upstream_error", "unexpected_error"])
def test_envio_incerto_ja_aplicado_nao_e_repetido(error: str) -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [(error, None, True)]
        assert await worker.run_once() == 0
        assert _has_draft(memory)
        for _ in range(4):
            await worker.run_once()
        assert len(gateway.submissions) == 1
        assert not _has_draft(memory)

    _run(scenario)


def test_resposta_perdida_no_transporte_nao_repete_o_envio() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        def lose_response() -> None:
            transport.lose_tool_responses = 1

        gateway.on_submit = lose_response
        for _ in range(5):
            await worker.run_once()
        assert len(gateway.submissions) == 1
        assert not _has_draft(memory)

    _run(scenario)


def test_envio_que_nao_saiu_so_se_repete_depois_de_conferir_que_segue_ativo() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [("unavailable", None, False)]
        assert await worker.run_once() == 0
        gateway.progress_error = "upstream_error"
        assert await worker.run_once() == 0
        assert len(gateway.submissions) == 1 and _has_draft(memory)
        gateway.progress_error = None
        assert await worker.run_once() == 1
        assert len(gateway.submissions) == 2 and not _has_draft(memory)

    _run(scenario)


def test_not_found_remove_o_rascunho() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [("not_found", 404, False)]
        assert await worker.run_once() == 1
        assert not _has_draft(memory)

    _run(scenario)


def test_conflito_transitorio_preserva_o_rascunho_do_simulado_ativo() -> None:
    """A Study API também dá 409 ao esgotar repetições, com o simulado ainda em andamento."""

    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [("conflict", 409, False)]
        assert await worker.run_once() == 0
        assert _has_draft(memory)
        assert await worker.run_once() == 1
        assert len(gateway.submissions) == 2 and not _has_draft(memory)

    _run(scenario)


def test_conflito_com_simulado_encerrado_nao_reenvia() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [("conflict", 409, True)]
        assert await worker.run_once() == 0
        assert await worker.run_once() == 1
        assert len(gateway.submissions) == 1 and not _has_draft(memory)

    _run(scenario)


@pytest.mark.parametrize(
    ("error", "status"), [("validation_error", 422), ("request_rejected", 400)]
)
def test_recusa_de_conteudo_nao_e_reenviada_e_preserva_o_rascunho(error: str, status: int) -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.submit_errors = [(error, status, False)]
        for _ in range(4):
            await worker.run_once()
        assert len(gateway.submissions) == 1
        assert _has_draft(memory)

    _run(scenario)


def test_simulado_ja_encerrado_no_estudo_limpa_o_rascunho_sem_enviar() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        gateway.status["exam-1"] = "abandoned"
        assert await worker.run_once() == 1
        assert gateway.submissions == []
        assert not _has_draft(memory)

    _run(scenario)


def test_falha_inesperada_em_um_rascunho_nao_impede_os_demais() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        assert memory.save_mock_draft(_draft("exam-0", "u-quebrado"))
        original = manager.call_tool

        async def flaky(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            if arguments["user_id"] == "u-quebrado":
                raise RuntimeError("inesperado")
            return await original(name, arguments)

        manager.call_tool = flaky
        # o rascunho que falha vem primeiro na varredura
        memory._drafts = dict(reversed(list(memory._drafts.items())))
        assert await worker.run_once() == 1
        assert [s["user_id"] for s in gateway.submissions] == ["u-1"]

    _run(scenario)


def test_laco_periodico_envia_sozinho_e_para() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        worker._interval_seconds = 0.01
        worker.start()
        task = worker._task
        async with asyncio.timeout(5):
            while _has_draft(memory):
                await asyncio.sleep(0.01)
        await worker.stop()
        assert task is not None and task.done()
        assert len(gateway.submissions) == 1

    _run(scenario)


@pytest.mark.parametrize(
    ("study_status", "expected"), [("finished", "enviado"), ("abandoned", "encerrado")]
)
def test_estado_do_chat_e_limpo_quando_o_estudo_confirma_o_encerramento(
    study_status: str, expected: str
) -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        state = ConversationState(active_mock_exam_id="exam-1", mock_question_id="q-1")
        kwargs = {"short_memory": memory, "mcp_tools": manager}
        # rascunho ainda existe: nada muda, nem se consulta o Estudo
        assert await reconcile_closed_mock("u-1", state, **kwargs) == (state, None)
        assert gateway.progress_calls == 0
        memory.delete_mock_draft("u-1", "exam-1")
        # Estudo ainda diz em andamento: nada muda
        assert await reconcile_closed_mock("u-1", state, **kwargs) == (state, None)
        gateway.status["exam-1"] = study_status
        new_state, notice = await reconcile_closed_mock("u-1", state, **kwargs)
        assert new_state == ConversationState()
        assert notice is not None and expected in notice

    _run(scenario)


def test_estado_do_chat_fica_como_esta_sem_confirmacao_do_estudo() -> None:
    async def scenario(worker, gateway, memory, manager, transport) -> None:
        state = ConversationState(active_mock_exam_id="exam-1")
        memory.delete_mock_draft("u-1", "exam-1")
        gateway.progress_error = "upstream_error"
        kwargs = {"short_memory": memory, "mcp_tools": manager}
        assert await reconcile_closed_mock("u-1", state, **kwargs) == (state, None)
        gateway.progress_error = None
        gateway.status = {"outro": "in_progress"}
        # outro simulado ativo: o Estudo não mostra se o de domínio antigo segue aberto
        assert await reconcile_closed_mock("u-1", state, **kwargs) == (state, None)

    _run(scenario)
