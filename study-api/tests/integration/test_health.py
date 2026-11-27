"""Testes de smoke e integração de `/health`, middleware de correlation id e config (issue #12)."""

import json
import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import get_health_checker
from app.config import Settings
from app.logging import JsonLogFormatter


class _BrokenHealthChecker:
    def is_healthy(self) -> bool:
        return False


def test_health_retorna_200_e_banco_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "ok"}


def test_health_gera_x_request_id_quando_ausente(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    request_id = resp.headers.get("X-Request-ID")
    assert request_id
    assert len(request_id) >= 32


def test_health_propaga_x_request_id_recebido(client: TestClient) -> None:
    resp = client.get("/health", headers={"X-Request-ID": "req-abc-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-abc-123"


def test_health_retorna_503_quando_banco_indisponivel(app: FastAPI) -> None:
    app.dependency_overrides[get_health_checker] = lambda: _BrokenHealthChecker()
    try:
        with TestClient(app) as test_client:
            resp = test_client.get("/health")
        assert resp.status_code == 503
        assert resp.json() == {"status": "error", "database": "error"}
    finally:
        app.dependency_overrides.clear()


def test_middleware_emite_log_json_com_correlation_id(
    client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger = logging.getLogger("study_api")
    previous_propagate = logger.propagate
    logger.propagate = True
    try:
        with caplog.at_level(logging.INFO, logger="study_api.http"):
            resp = client.get("/health", headers={"X-Request-ID": "corr-teste-01"})
        assert resp.status_code == 200
        http_records = [r for r in caplog.records if r.name == "study_api.http"]
        assert http_records
        formatted = JsonLogFormatter().format(http_records[-1])
        payload = json.loads(formatted)
        assert payload["correlation_id"] == "corr-teste-01"
        assert payload["message"] == "request completed"
        assert payload["method"] == "GET"
        assert payload["path"] == "/health"
        assert payload["status_code"] == 200
        assert "duration_ms" in payload
    finally:
        logger.propagate = previous_propagate


def test_config_carrega_variaveis_de_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://study_app:x@postgres:5432/study")
    monkeypatch.setenv("QUESTION_LANG", "en")
    monkeypatch.setenv("TUTOR_LANG", "pt-BR")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    cfg = Settings(_env_file=None)
    assert cfg.database_url == "postgresql+psycopg://study_app:x@postgres:5432/study"
    assert cfg.question_lang == "en"
    assert cfg.tutor_lang == "pt-BR"
    assert cfg.log_level == "DEBUG"
