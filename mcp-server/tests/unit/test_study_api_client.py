"""Testes unitários do cliente HTTP resiliente da Study API (issue #26).

Usa `httpx.MockTransport` sem rede (RNF-17), cobrindo:
- todos os endpoints (inclusive PATCH /users/{id} e POST /users/{id}/mock-exams/{mid}/submit);
- retry com backoff só em GET e na exceção explícita POST /questions/next (P-03, D-26);
- zero retry em POST /users, PATCH /users/{id}, POST /answers, POST /mock-exams e submit;
- tradução de 404 (incl. simulado de outro aluno, D-10), 409 (incl. RF-31), 422, 5xx,
  timeout, conexão recusada e erro inesperado sem exceção não tratada;
- ausência de vazamento de URL interna, headers ou traceback;
- propagação de X-Request-ID e logs estruturados em JSON.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from app.application.use_cases import StudyApiGateway
from app.config import Settings
from app.domain.errors import sanitize_message
from app.infrastructure.study_api_client import HttpxStudyApiClient
from app.logging import JsonFormatter, configure_logging, set_correlation_id


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "study_api_url": "http://study-api.internal:8001/",
        "study_api_timeout_seconds": 1.5,
        "study_api_max_retries": 1,
        "study_api_retry_backoff_seconds": 0.2,
        "port": 8002,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _make_client(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    sleeps: list[float] | None = None,
    **settings_overrides: Any,
) -> HttpxStudyApiClient:
    recorded_sleeps = sleeps if sleeps is not None else []
    return HttpxStudyApiClient(
        _make_settings(**settings_overrides),
        transport=httpx.MockTransport(handler),
        sleep=recorded_sleeps.append,
    )


# --- Configuração ---------------------------------------------------------------------


def test_config_padroes_p03_e_validacao_url() -> None:
    cfg = Settings()
    assert cfg.port == 8002
    assert cfg.study_api_timeout_seconds == 1.5
    assert cfg.study_api_max_retries == 1
    # #124: no Windows `localhost` tenta ::1 antes e estoura o timeout de 1,5 s
    assert cfg.study_api_url == "http://127.0.0.1:8001"

    trimmed = _make_settings(study_api_url="http://study-api:8001///")
    assert trimmed.study_api_url == "http://study-api:8001"

    with pytest.raises(ValidationError):
        Settings(study_api_url="ftp://invalido")


# --- Todos os endpoints (sucesso + StudyApiGateway) -----------------------------------


def test_todos_os_endpoints_via_gateway_mapeiam_rota_metodo_e_payload() -> None:
    seen: list[tuple[str, str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else None
        seen.append((request.method, request.url.path, body))
        if request.url.path.endswith("/questions/next"):
            return httpx.Response(200, json=[{"id": "cc-001"}])
        return httpx.Response(200, json={"ok": True, "path": request.url.path})

    with _make_client(handler) as client:
        gw = StudyApiGateway(client)
        assert gw.health()["ok"] is True
        assert gw.list_topics()["ok"] is True
        assert gw.create_user(name="Ana", level="iniciante", exam_date="2026-12-30")["ok"] is True
        assert gw.get_user("u1")["ok"] is True
        assert gw.update_user("u1", name="Ana Silva", level="intermediario")["ok"] is True
        assert gw.update_user("u1", clear_exam_date=True)["ok"] is True
        assert gw.next_questions("u1", n=3, domain="cloud_concepts", topic="cloud_benefits") == [
            {"id": "cc-001"}
        ]
        assert gw.submit_answer("u1", question_id="cc-001", selected=["A"])["ok"] is True
        assert gw.get_review_queue("u1")["ok"] is True
        assert gw.start_mock_exam("u1", kind="domain", domain="cloud_concepts")["ok"] is True
        assert (
            gw.submit_mock_exam("u1", "m1", answers={"cc-001": ["A"]}, finish_mode="manual")["ok"]
            is True
        )
        assert gw.get_mock_exam_result("u1", "m1")["ok"] is True
        assert gw.get_progress("u1")["ok"] is True

    assert seen == [
        ("GET", "/health", None),
        ("GET", "/topics", None),
        ("POST", "/users", {"name": "Ana", "level": "iniciante", "exam_date": "2026-12-30"}),
        ("GET", "/users/u1", None),
        ("PATCH", "/users/u1", {"name": "Ana Silva", "level": "intermediario"}),
        ("PATCH", "/users/u1", {"exam_date": None}),
        (
            "POST",
            "/users/u1/questions/next",
            {"n": 3, "domain": "cloud_concepts", "topic": "cloud_benefits"},
        ),
        ("POST", "/users/u1/answers", {"question_id": "cc-001", "selected": ["A"]}),
        ("GET", "/users/u1/review-queue", None),
        ("POST", "/users/u1/mock-exams", {"kind": "domain", "domain": "cloud_concepts"}),
        (
            "POST",
            "/users/u1/mock-exams/m1/submit",
            {"answers": {"cc-001": ["A"]}, "finish_mode": "manual"},
        ),
        ("GET", "/users/u1/mock-exams/m1", None),
        ("GET", "/users/u1/progress", None),
    ]


# --- Política de retry e backoff (P-03, Q-02, D-26) -----------------------------------


def test_retry_com_backoff_em_get_e_questions_next_recupera_apos_erro_transitorio() -> None:
    calls = 0
    sleeps: list[float] = []

    def handler_503_then_200(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"detail": "Service unavailable"})
        return httpx.Response(200, json={"domains": []})

    with _make_client(handler_503_then_200, sleeps=sleeps) as client:
        res = client.list_topics()
    assert res == {"domains": []}
    assert calls == 2
    assert sleeps == [0.2]

    # Exceção explícita P-03/D-26: POST /users/{id}/questions/next faz retry em erro de conexão
    q_calls = 0
    q_sleeps: list[float] = []

    def handler_connect_then_200(request: httpx.Request) -> httpx.Response:
        nonlocal q_calls
        q_calls += 1
        if q_calls == 1:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json=[{"id": "cc-002"}])

    with _make_client(handler_connect_then_200, sleeps=q_sleeps) as client:
        res_q = client.next_questions("u1", n=1)
    assert res_q == [{"id": "cc-002"}]
    assert q_calls == 2
    assert q_sleeps == [0.2]


def test_sem_retry_em_escritas_nao_idempotentes_e_em_erros_4xx() -> None:
    calls = 0
    sleeps: list[float] = []

    def always_timeout(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timed out")

    with _make_client(always_timeout, sleeps=sleeps) as client:
        r_create = client.create_user(name="Ana", level="iniciante")
        r_update = client.update_user("u1", name="Ana 2")
        r_ans = client.submit_answer("u1", question_id="cc-001", selected=["A"])
        r_start = client.start_mock_exam("u1", kind="full")
        r_sub = client.submit_mock_exam("u1", "m1", answers={"cc-001": ["A"]})

    # 5 chamadas de escrita = exatamente 5 tentativas (0 retries, 0 sleeps)
    assert calls == 5
    assert sleeps == []
    for res in (r_create, r_update, r_ans, r_start, r_sub):
        assert res["ok"] is False
        assert res["error"] == "timeout"
        assert res["status"] is None

    # GET com 404 NÃO faz retry
    calls_404 = 0
    sleeps_404: list[float] = []

    def always_404(request: httpx.Request) -> httpx.Response:
        nonlocal calls_404
        calls_404 += 1
        return httpx.Response(404, json={"detail": "Aluno não encontrado."})

    with _make_client(always_404, sleeps=sleeps_404) as client:
        r_404 = client.get_user("inexistente")
    assert calls_404 == 1
    assert sleeps_404 == []
    assert r_404 == {
        "ok": False,
        "error": "not_found",
        "message": "Aluno não encontrado.",
        "status": 404,
    }


# --- Tradução de todos os erros (incl. 404 D-10 e 409 RF-31) --------------------------


def test_traducao_erros_404_d10_409_rf31_422_5xx_timeout_e_indisponivel() -> None:
    # 1) 404 na submissão de simulado de outro aluno (D-10)
    with _make_client(
        lambda req: httpx.Response(404, json={"detail": "Simulado não encontrado para este aluno."})
    ) as client:
        r_other = client.submit_mock_exam("aluno-b", "simulado-do-a", answers={})
    assert r_other == {
        "ok": False,
        "error": "not_found",
        "message": "Simulado não encontrado para este aluno.",
        "status": 404,
    }

    # 2) 409 do RF-31 preserva `reason` e `shortages`
    rf31_body = {
        "detail": "Banco insuficiente para simulado completo.",
        "reason": "domain_short",
        "shortages": [{"domain": "billing_pricing_support", "missing": 2}],
    }
    with _make_client(lambda req: httpx.Response(409, json=rf31_body)) as client:
        r_rf31 = client.start_mock_exam("u1", kind="full")
    assert r_rf31 == {
        "ok": False,
        "error": "conflict",
        "message": "Banco insuficiente para simulado completo.",
        "status": 409,
        "reason": "domain_short",
        "shortages": [{"domain": "billing_pricing_support", "missing": 2}],
    }

    # 3) 422 validação
    with _make_client(
        lambda req: httpx.Response(422, json={"detail": "Alternativa fora das opções."})
    ) as client:
        r_422 = client.submit_answer("u1", question_id="cc-001", selected=["Z"])
    assert r_422 == {
        "ok": False,
        "error": "validation_error",
        "message": "Alternativa fora das opções.",
        "status": 422,
    }

    # 4) 500 após esgotar retry
    with _make_client(
        lambda req: httpx.Response(500, text="Internal Server Error at http://study-api:8001")
    ) as client:
        r_500 = client.get_progress("u1")
    assert r_500["ok"] is False
    assert r_500["error"] == "upstream_error"
    assert r_500["status"] == 500
    assert "http://" not in r_500["message"]

    # 5) Conexão recusada (API fora do ar)
    def refuse(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused to http://study-api.internal:8001")

    with _make_client(refuse) as client:
        r_down = client.health()
    assert r_down["ok"] is False
    assert r_down["error"] == "unavailable"
    assert r_down["status"] is None
    assert "study-api.internal" not in r_down["message"]

    # 6) JSON inválido em resposta 200 e exceção inesperada não levantam exceção
    with _make_client(lambda req: httpx.Response(200, text="not-json")) as client:
        r_bad_json = client.health()
    assert r_bad_json["ok"] is False
    assert r_bad_json["error"] == "unexpected_error"
    assert r_bad_json["status"] == 200

    def boom(req: httpx.Request) -> httpx.Response:
        raise RuntimeError("Traceback (most recent call last): internal boom")

    with _make_client(boom) as client:
        r_boom = client.health()
    assert r_boom["ok"] is False
    assert r_boom["error"] == "unexpected_error"
    assert "Traceback" not in r_boom["message"]


# --- Anti-vazamento operacional e propagação de X-Request-ID --------------------------


def test_nunca_vaza_url_interna_headers_ou_traceback_na_mensagem() -> None:
    assert sanitize_message("Erro em http://study-api:8001/users", "fallback") == "fallback"
    assert sanitize_message("Traceback (most recent call last): ...", "fallback") == "fallback"
    assert sanitize_message("Header Authorization inválido", "fallback") == "fallback"
    assert sanitize_message("   ", "fallback") == "fallback"
    assert sanitize_message("Aluno não encontrado.", "fallback") == "Aluno não encontrado."


def test_propaga_correlation_id_no_header_e_no_log_json(
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_logging("INFO")
    seen_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("X-Request-ID"))
        return httpx.Response(200, json={"status": "ok", "database": "ok"})

    token = set_correlation_id("corr-test-999")
    mcp_logger = logging.getLogger("mcp_server")
    prev_prop = mcp_logger.propagate
    mcp_logger.propagate = True
    try:
        with caplog.at_level(logging.INFO, logger="mcp_server.study_api_client"):
            with _make_client(handler) as client:
                res = client.health()
    finally:
        mcp_logger.propagate = prev_prop
        set_correlation_id(None)
        _ = token

    assert res["status"] == "ok"
    assert seen_headers == ["corr-test-999"]
    assert caplog.records
    formatted = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert formatted["message"] == "study_api request succeeded"
    assert formatted["request_id"] == "corr-test-999"
