"""Testes do servidor FastMCP, das 11 tools, descrições, RF-31, RF-32 e /health (issue #27).

Executa totalmente sem rede usando `httpx.MockTransport` para a Study API e
`httpx.ASGITransport` + cliente MCP real para o transporte `streamable-http`.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.application.use_cases import StudyApiGateway
from app.config import Settings
from app.infrastructure.study_api_client import HttpxStudyApiClient
from app.mcp.server import EXPECTED_TOOL_NAMES, create_mcp_server


def _build_mocked_server(
    handler: Any,
) -> tuple[Any, list[httpx.Request]]:
    """Monta `FastMCP` real com `HttpxStudyApiClient` sobre `MockTransport` (sem rede)."""
    recorded: list[httpx.Request] = []

    def _wrapped(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        return handler(request)

    settings = Settings(study_api_url="http://study-api.test:8001", study_api_max_retries=0)
    api_client = HttpxStudyApiClient(settings, transport=httpx.MockTransport(_wrapped))
    gateway = StudyApiGateway(api_client)
    server = create_mcp_server(gateway, settings=settings)
    return server, recorded


def _parse_tool_result(raw_result: Any) -> Any:
    """Extrai o payload JSON retornado por `FastMCP.call_tool`."""
    if isinstance(raw_result, tuple):
        content_blocks, structured = raw_result
        if isinstance(structured, dict) and "result" in structured and len(structured) == 1:
            return structured["result"]
        if isinstance(structured, (dict, list)):
            return structured
        raw_result = content_blocks
    if isinstance(raw_result, list) and raw_result:
        text = getattr(raw_result[0], "text", None)
        if isinstance(text, str):
            return json.loads(text)
    return raw_result


def test_lista_exatamente_11_tools_com_descricoes_de_seguranca_em_portugues() -> None:
    server, _ = _build_mocked_server(lambda _r: httpx.Response(200, json={"status": "ok"}))
    tools = asyncio.run(server.list_tools())
    names = [t.name for t in tools]

    assert len(tools) == 11
    assert tuple(names) == EXPECTED_TOOL_NAMES
    # PD-23: sem get_mock_exam_result; D-61/ADR-0017: com report_question (11ª tool)
    assert "get_mock_exam_result" not in names
    assert "report_question" in names

    by_name = {t.name: t.description or "" for t in tools}
    assert (
        "Use SEMPRE esta tool para aplicar questões; NUNCA invente questões nem alternativas."
        in by_name["next_questions"]
    )
    assert (
        "Use SEMPRE para corrigir; NUNCA diga se a resposta está certa sem chamar esta tool."
        in by_name["submit_answer"]
    )
    assert "ESTIMATIVA" in by_name["start_mock_exam"]
    assert "percentual e faixa" in by_name["start_mock_exam"]
    assert "bank_too_small" in by_name["start_mock_exam"]
    assert "domain_short" in by_name["start_mock_exam"]
    assert "NUNCA invente" in by_name["start_mock_exam"]
    assert "ESTIMATIVA" in by_name["submit_mock_exam"]
    assert "50 questões pontuadas" in by_name["submit_mock_exam"]
    assert "percentual de acerto e faixa" in by_name["submit_mock_exam"]


def test_executa_todas_as_11_tools_contra_study_api_mockada_sem_reescrever_campos() -> None:
    fixtures: dict[tuple[str, str], dict[str, Any] | list[dict[str, Any]]] = {
        ("POST", "/users"): {
            "id": "u-1",
            "name": "Suzana",
            "level": "iniciante",
            "exam_date": "2027-01-20",
        },
        ("PATCH", "/users/u-1"): {
            "id": "u-1",
            "name": "Suzana C.",
            "level": "intermediario",
            "exam_date": "2027-02-10",
        },
        ("GET", "/users/u-1"): {
            "id": "u-1",
            "name": "Suzana C.",
            "level": "intermediario",
            "exam_date": "2027-02-10",
        },
        ("GET", "/topics"): {
            "exam_code": "CLF-C02",
            "exam_name": "AWS Certified Cloud Practitioner",
            "domains": [{"id": "cloud_concepts", "question_count": 32, "topics": []}],
        },
        ("POST", "/users/u-1/questions/next"): [
            {
                "id": "cc-001",
                "domain": "cloud_concepts",
                "topic": "cloud_benefits",
                "difficulty": "easy",
                "text": "Sample?",
                "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                "multi_select": False,
            }
        ],
        ("POST", "/users/u-1/answers"): {
            "attempt_id": "att-1",
            "question_id": "cc-001",
            "correct": True,
            "correct_keys": ["A"],
            "explanation": "Explicação.",
            "why_wrong": {"B": "x", "C": "y", "D": "z"},
            "source_ref": "https://docs.aws.amazon.com/",
            "next_review_box": 2,
            "next_review_due_at": "2026-12-07T12:00:00Z",
        },
        ("POST", "/users/u-1/mock-exams"): {
            "id": "m-1",
            "kind": "full",
            "domain": None,
            "deadline_at": "2026-12-04T21:30:00Z",
            "questions": [],
        },
        ("POST", "/users/u-1/mock-exams/m-1/submit"): {
            "id": "m-1",
            "kind": "full",
            "score_pct": 80.0,
            "estimated_scaled_score": 820,
            "passed": True,
            "repeated_scored_count": 20,
            "repeated_warning": "estimativa menos confiável: questões repetidas",
            "by_domain": [],
            "questions": [],
        },
        ("GET", "/users/u-1/review-queue"): {
            "total_due": 2,
            "items": [{"question_id": "cc-001", "domain": "cloud_concepts", "box": 1}],
        },
        ("GET", "/users/u-1/progress"): {
            "user_id": "u-1",
            "total_answered": 10,
            "overall_accuracy_pct": 80.0,
            "readiness": "em_progresso",
            "mock_history": [
                {
                    "id": "m-1",
                    "kind": "full",
                    "estimated_scaled_score": 820,
                    "repeated_scored_count": 20,
                    "repeated_warning": "estimativa menos confiável: questões repetidas",
                }
            ],
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        key = (request.method, request.url.path)
        assert key in fixtures, f"Rota inesperada: {key}"
        status = 201 if key in (("POST", "/users"), ("POST", "/users/u-1/mock-exams")) else 200
        return httpx.Response(status, json=fixtures[key])

    server, _ = _build_mocked_server(handler)

    async def _run_all() -> None:
        calls: list[tuple[str, dict[str, Any], tuple[str, str]]] = [
            (
                "create_user",
                {"name": "Suzana", "level": "iniciante", "exam_date": "2027-01-20"},
                ("POST", "/users"),
            ),
            (
                "update_user",
                {
                    "user_id": "u-1",
                    "name": "Suzana C.",
                    "level": "intermediario",
                    "exam_date": "2027-02-10",
                },
                ("PATCH", "/users/u-1"),
            ),
            ("get_user_profile", {"user_id": "u-1"}, ("GET", "/users/u-1")),
            ("list_topics", {}, ("GET", "/topics")),
            (
                "next_questions",
                {"user_id": "u-1", "n": 1, "domain": "cloud_concepts"},
                ("POST", "/users/u-1/questions/next"),
            ),
            (
                "submit_answer",
                {"user_id": "u-1", "question_id": "cc-001", "selected": ["A"]},
                ("POST", "/users/u-1/answers"),
            ),
            (
                "start_mock_exam",
                {"user_id": "u-1", "kind": "full"},
                ("POST", "/users/u-1/mock-exams"),
            ),
            (
                "submit_mock_exam",
                {
                    "user_id": "u-1",
                    "mock_exam_id": "m-1",
                    "answers": {"cc-001": ["A"]},
                    "finish_mode": "manual",
                },
                ("POST", "/users/u-1/mock-exams/m-1/submit"),
            ),
            ("get_review_queue", {"user_id": "u-1"}, ("GET", "/users/u-1/review-queue")),
            ("get_progress", {"user_id": "u-1"}, ("GET", "/users/u-1/progress")),
        ]
        for tool_name, arguments, fixture_key in calls:
            raw = await server.call_tool(tool_name, arguments)
            parsed = _parse_tool_result(raw)
            assert parsed == fixtures[fixture_key], tool_name

    asyncio.run(_run_all())


@pytest.mark.parametrize(
    ("reason", "shortages"),
    [
        ("bank_too_small", [{"domain": "cloud_concepts", "missing": 4}]),
        (
            "domain_short",
            [
                {"domain": "security_compliance", "missing": 3},
                {"domain": "billing_pricing_support", "missing": 2},
            ],
        ),
    ],
)
def test_start_mock_exam_409_rf31_repassa_reason_e_shortages_inteiros(
    reason: str,
    shortages: list[dict[str, Any]],
) -> None:
    """RF-31 / INV-71 (sem questions_locked): 409 chega inteiro com reason e shortages."""
    payload = {
        "detail": "Banco insuficiente para montar o simulado completo.",
        "reason": reason,
        "shortages": shortages,
    }
    server, _ = _build_mocked_server(lambda _r: httpx.Response(409, json=payload))

    raw = asyncio.run(server.call_tool("start_mock_exam", {"user_id": "u-1", "kind": "full"}))
    result = _parse_tool_result(raw)

    assert result["ok"] is False
    assert result["error"] == "conflict"
    assert result["status"] == 409
    assert result["reason"] == reason
    assert result["shortages"] == shortages


def test_validacao_local_retorna_validation_error_sem_chamar_study_api() -> None:
    server, recorded = _build_mocked_server(lambda _r: httpx.Response(200, json={}))

    async def _run_invalid() -> None:
        r1 = _parse_tool_result(
            await server.call_tool("next_questions", {"user_id": "u-1", "n": 11})
        )
        assert r1["ok"] is False and r1["error"] == "validation_error" and r1["status"] == 422

        r2 = _parse_tool_result(
            await server.call_tool("start_mock_exam", {"user_id": "u-1", "kind": "domain"})
        )
        assert r2["ok"] is False and r2["error"] == "validation_error"

        r3 = _parse_tool_result(await server.call_tool("get_user_profile", {"user_id": ".."}))
        assert r3["ok"] is False and r3["error"] == "validation_error"

    asyncio.run(_run_invalid())
    assert recorded == []


def test_streamable_http_protocol_e_endpoint_health_sobre_asgi() -> None:
    """Valida transporte streamable-http (`/mcp`) e `/health` (200 e 503) sem rede."""
    healthy = {"ok": True}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            if healthy["ok"]:
                return httpx.Response(200, json={"status": "ok", "database": "ok"})
            return httpx.Response(503, json={"detail": "down"})
        if request.url.path == "/topics":
            return httpx.Response(200, json={"exam_code": "CLF-C02", "domains": []})
        return httpx.Response(404, json={"detail": "not found"})

    server, _ = _build_mocked_server(handler)
    asgi_app = server.streamable_http_app()

    async def _exercise_http() -> None:
        async with server.session_manager.run():
            transport = httpx.ASGITransport(app=asgi_app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1:8002"
            ) as client:
                # 1) /health com Study API ok -> 200
                resp_ok = await client.get("/health")
                assert resp_ok.status_code == 200
                assert resp_ok.json() == {
                    "status": "ok",
                    "service": "mcp-server",
                    "study_api": "ok",
                }

                # 2) /health com Study API fora -> 503
                healthy["ok"] = False
                resp_down = await client.get("/health")
                assert resp_down.status_code == 503
                assert resp_down.json()["status"] == "degraded"

                # 3) Protocolo MCP streamable-http em POST /mcp: tools/list + tools/call
                headers = {"Accept": "application/json, text/event-stream"}
                list_resp = await client.post(
                    "/mcp",
                    headers=headers,
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
                assert list_resp.status_code == 200
                list_body = list_resp.json()
                listed_names = [t["name"] for t in list_body["result"]["tools"]]
                assert tuple(listed_names) == EXPECTED_TOOL_NAMES

                call_resp = await client.post(
                    "/mcp",
                    headers=headers,
                    json={
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": "list_topics", "arguments": {}},
                    },
                )
                assert call_resp.status_code == 200
                call_body = call_resp.json()
                assert call_body["result"]["isError"] is False
                payload = json.loads(call_body["result"]["content"][0]["text"])
                assert payload == {"exam_code": "CLF-C02", "domains": []}

    asyncio.run(_exercise_http())
