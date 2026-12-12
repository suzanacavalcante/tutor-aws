"""Testes de contrato, matriz de erros e defesa em profundidade anti-vazamento (issue #28).

Cobre:
- Todas as 11 tools com sucesso, 404, 409, 422, 500 e API fora do ar (ConnectError).
- Garantia de que nenhuma resposta de erro de nenhuma tool vaza traceback, caminho ou URL interna.
- Defesa em profundidade no ACL: `next_questions`, `start_mock_exam`, `get_review_queue`,
  `get_progress` e `list_topics` removem `correct_keys`, `explanation`, `why_wrong` e `scored`
  mesmo que a `study-api` (mockada) os devolva por engano (RNF-01, INV-10, INV-69, AM-12).
- Descrições das tools com regras obrigatórias ("SEMPRE"/"NUNCA", "ESTIMATIVA").
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from app.application.use_cases import StudyApiGateway
from app.config import Settings
from app.domain.validators import TOPIC_TO_DOMAIN, validate_next_questions_args
from app.infrastructure.study_api_client import HttpxStudyApiClient
from app.mcp.server import EXPECTED_TOOL_NAMES, create_mcp_server

VALID_CALLS: dict[str, tuple[dict[str, Any], Any]] = {
    "create_user": (
        {"name": "Suzana", "level": "iniciante"},
        {"id": "u1", "name": "Suzana", "level": "iniciante", "exam_date": None},
    ),
    "update_user": (
        {"user_id": "u1", "name": "Suzana C."},
        {"id": "u1", "name": "Suzana C.", "level": "iniciante", "exam_date": None},
    ),
    "get_user_profile": (
        {"user_id": "u1"},
        {"id": "u1", "name": "Suzana", "level": "iniciante", "exam_date": None},
    ),
    "list_topics": (
        {},
        {"exam_code": "CLF-C02", "domains": []},
    ),
    "next_questions": (
        {"user_id": "u1", "n": 1},
        [{"id": "cc-001", "text": "Question?", "options": {"A": "1", "B": "2"}}],
    ),
    "submit_answer": (
        {"user_id": "u1", "question_id": "cc-001", "selected": ["A"]},
        {
            "correct": True,
            "correct_keys": ["A"],
            "explanation": "Explicação.",
            "why_wrong": {"B": "Errada."},
            "source_ref": "https://docs.aws.amazon.com/x",
        },
    ),
    "start_mock_exam": (
        {"user_id": "u1", "kind": "full"},
        {"id": "m1", "kind": "full", "questions": [{"id": "cc-001", "text": "Q?"}]},
    ),
    "submit_mock_exam": (
        {"user_id": "u1", "mock_exam_id": "m1", "answers": {"cc-001": ["A"]}},
        {
            "id": "m1",
            "estimated_scaled_score": 820,
            "questions": [
                {
                    "id": "cc-001",
                    "correct": True,
                    "correct_keys": ["A"],
                    "explanation": "Ok",
                    "why_wrong": {"B": "x"},
                    "scored": True,
                }
            ],
        },
    ),
    "get_review_queue": (
        {"user_id": "u1"},
        {"total_due": 0, "items": []},
    ),
    "get_progress": (
        {"user_id": "u1"},
        {"user_id": "u1", "total_answered": 0, "readiness": "inicial"},
    ),
    "report_question": (
        {"user_id": "u1", "question_id": "cc-001", "category": "ambiguous"},
        {
            "id": "r1",
            "question_id": "cc-001",
            "category": "ambiguous",
            "reported_at": "2026-12-05T15:00:00Z",
            "message": "Reporte registrado para revisão humana. A questão não foi alterada.",
        },
    ),
}


def _make_server(handler: Any) -> Any:
    settings = Settings(
        study_api_url="http://study-api.internal:8001",
        study_api_timeout_seconds=1.5,
        study_api_max_retries=0,
        study_api_retry_backoff_seconds=0.0,
    )
    api_client = HttpxStudyApiClient(settings, transport=httpx.MockTransport(handler))
    return create_mcp_server(StudyApiGateway(api_client), settings=settings)


def _call_tool_sync(server: Any, name: str, arguments: dict[str, Any]) -> Any:
    async def _run() -> Any:
        raw = await server.call_tool(name, arguments)
        if isinstance(raw, tuple):
            _blocks, structured = raw
            return (
                structured["result"]
                if isinstance(structured, dict) and "result" in structured
                else structured
            )
        return json.loads(raw[0].text)

    return asyncio.run(_run())


def _collect_all_keys(obj: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys.update(_collect_all_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_all_keys(item))
    return keys


@pytest.mark.parametrize("tool_name", EXPECTED_TOOL_NAMES)
def test_matriz_todas_as_11_tools_sucesso_404_409_422_500_e_api_fora_sem_traceback(
    tool_name: str,
) -> None:
    """Cada uma das 11 tools trata sucesso, 404, 409, 422, 500 e API fora sem traceback."""
    args, success_payload = VALID_CALLS[tool_name]

    # 1) Sucesso
    srv_ok = _make_server(lambda _req: httpx.Response(200, json=success_payload))
    res_ok = _call_tool_sync(srv_ok, tool_name, args)
    assert res_ok == success_payload

    # 2) Erros HTTP 404, 409, 422, 500 (com detail tentando vazar traceback/URL)
    for status_code, expected_error in (
        (404, "not_found"),
        (409, "conflict"),
        (422, "validation_error"),
        (500, "upstream_error"),
    ):
        leaky_detail = (
            "Traceback (most recent call last): File '/app/main.py', line 10 "
            "http://study-api.internal:8001/secret"
        )
        srv_err = _make_server(
            lambda _req, sc=status_code, det=leaky_detail: httpx.Response(sc, json={"detail": det})
        )
        res_err = _call_tool_sync(srv_err, tool_name, args)
        assert res_err["ok"] is False
        assert res_err["error"] == expected_error
        assert res_err["status"] == status_code
        serialized = json.dumps(res_err, ensure_ascii=False)
        assert "Traceback" not in serialized
        assert "study-api.internal" not in serialized
        assert "/app/main.py" not in serialized

    # 3) API fora do ar (ConnectError)
    def _down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "Connection refused to http://study-api.internal:8001", request=request
        )

    srv_down = _make_server(_down)
    res_down = _call_tool_sync(srv_down, tool_name, args)
    assert res_down["ok"] is False
    assert res_down["error"] == "unavailable"
    assert res_down["status"] is None
    serialized_down = json.dumps(res_down, ensure_ascii=False)
    assert "Traceback" not in serialized_down
    assert "study-api.internal" not in serialized_down


@pytest.mark.parametrize(
    ("tool_name", "args", "leaky_response"),
    [
        (
            "next_questions",
            {"user_id": "u1", "n": 1},
            [
                {
                    "id": "cc-001",
                    "text": "Question?",
                    "options": {"A": "1", "B": "2"},
                    "correct_keys": ["A"],
                    "explanation": "Vazou explicação!",
                    "why_wrong": {"B": "Vazou why_wrong!"},
                    "scored": False,
                }
            ],
        ),
        (
            "start_mock_exam",
            {"user_id": "u1", "kind": "full"},
            {
                "id": "m1",
                "kind": "full",
                "questions": [
                    {
                        "id": "cc-001",
                        "text": "Question?",
                        "correct_keys": ["A"],
                        "explanation": "Vazou!",
                        "why_wrong": {"B": "Vazou!"},
                        "scored": False,
                    }
                ],
            },
        ),
        (
            "get_review_queue",
            {"user_id": "u1"},
            {
                "total_due": 1,
                "items": [
                    {
                        "question_id": "cc-001",
                        "correct_keys": ["A"],
                        "explanation": "Vazou!",
                        "why_wrong": {"B": "Vazou!"},
                    }
                ],
            },
        ),
        (
            "get_progress",
            {"user_id": "u1"},
            {
                "user_id": "u1",
                "active_mock_exam": {"id": "m1", "scored": True},
                "due_reviews_preview": [
                    {"question_id": "cc-001", "correct_keys": ["A"], "explanation": "Vazou!"}
                ],
            },
        ),
        (
            "list_topics",
            {},
            {
                "exam_code": "CLF-C02",
                "domains": [{"id": "cloud_concepts", "correct_keys": ["A"]}],
            },
        ),
        (
            "report_question",
            {"user_id": "u1", "question_id": "cc-001", "category": "wrong_key"},
            {
                "id": "r1",
                "question_id": "cc-001",
                "category": "wrong_key",
                "correct_keys": ["A"],
                "explanation": "Vazou!",
            },
        ),
    ],
)
def test_defesa_em_profundidade_acl_filtra_campos_proibidos_mesmo_se_api_vazar(
    tool_name: str,
    args: dict[str, Any],
    leaky_response: Any,
) -> None:
    """Contrato anti-vazamento (RNF-01, INV-10, INV-69, AM-12): ACL limpa campos proibidos."""
    srv = _make_server(lambda _req: httpx.Response(200, json=leaky_response))
    result = _call_tool_sync(srv, tool_name, args)
    # Conjunto literal (nao importado) para o teste nao ser tautologico com a constante de producao.
    forbidden = {"correct_keys", "explanation", "why_wrong", "scored"}
    leaked = _collect_all_keys(result) & forbidden
    assert not leaked, f"{tool_name} vazou campos proibidos: {leaked}"


def test_submit_answer_e_submit_mock_exam_preservam_feedback_oficial_apos_correcao() -> None:
    """Depois da resposta/submissão, os campos de correção oficial DEVEM ser devolvidos."""
    for tool_name in ("submit_answer", "submit_mock_exam"):
        args, payload = VALID_CALLS[tool_name]
        srv = _make_server(lambda _req, p=payload: httpx.Response(200, json=p))
        result = _call_tool_sync(srv, tool_name, args)
        keys = _collect_all_keys(result)
        assert {"correct_keys", "explanation", "why_wrong"}.issubset(keys)


def test_descricoes_das_11_tools_contem_regras_sempre_nunca_e_estimativa() -> None:
    srv = _make_server(lambda _req: httpx.Response(200, json={}))
    tools = {t.name: t.description or "" for t in asyncio.run(srv.list_tools())}
    assert tuple(tools.keys()) == EXPECTED_TOOL_NAMES
    assert "SEMPRE" in tools["submit_answer"] and "NUNCA" in tools["submit_answer"]
    assert "ESTIMATIVA" in tools["start_mock_exam"]
    assert "ESTIMATIVA" in tools["submit_mock_exam"]
    assert "NUNCA" in tools["next_questions"]
    assert "NUNCA" in tools["report_question"]
    assert len(tools) == 11


def test_create_asgi_app_factory_compoe_aplicacao_uvicorn() -> None:
    from app.main import create_asgi_app

    app = create_asgi_app()
    paths = {getattr(route, "path", "") for route in app.routes}
    assert "/health" in paths
    assert "/mcp" in paths


def test_next_questions_orienta_o_topico_iam_e_remete_a_list_topics() -> None:
    """#124: sem a lista o modelo inventa o tópico (ex.: "IAM") e nenhuma questão sai."""
    srv = create_mcp_server(StudyApiGateway(MagicMock()))
    tool = next(t for t in asyncio.run(srv.list_tools()) if t.name == "next_questions")
    topic_help = tool.inputSchema["properties"]["topic"]["description"]
    # Curta de propósito (a lista completa piorou o cenário 02); o resto vem de list_topics.
    assert "access_management" in topic_help
    assert "IAM" in topic_help
    assert "list_topics" in topic_help
    assert len(topic_help) < 200


def test_topico_invalido_devolve_os_valores_aceitos() -> None:
    message = validate_next_questions_args("u-1", 1, None, "IAM")
    assert message is not None
    assert "'IAM'" in message
    for topic_id in TOPIC_TO_DOMAIN:
        assert topic_id in message
