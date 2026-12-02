"""Ids de caminho inválidos viram 404 padronizado, sem tocar no banco (revisão do PR #99).

Um `NUL` em `user_id` chegava ao driver do PostgreSQL e virava 500 `text/plain`. A rejeição é
central (dependência compartilhada pelos routers) e acontece antes de qualquer acesso ao banco.
"""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import MAX_PATH_ID_LENGTH, is_valid_path_id

BAD_IDS = ["%00", "a%00b", "%0A", "a%1Fb", "%7F", "x" * (MAX_PATH_ID_LENGTH + 1)]

ROUTES: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", "/users/{bad}", None),
    ("PATCH", "/users/{bad}", {"name": "Ana"}),
    ("GET", "/users/{bad}/progress", None),
    ("GET", "/users/{bad}/review-queue", None),
    ("POST", "/users/{bad}/questions/next", {"n": 1}),
    ("POST", "/users/{bad}/answers", {"question_id": "q1", "selected": ["A"]}),
    ("POST", "/users/{bad}/mock-exams", {"kind": "full"}),
    ("POST", "/users/ok/mock-exams/{bad}/submit", {"answers": {}, "finish_mode": "manual"}),
    ("GET", "/users/ok/mock-exams/{bad}", None),
]


def _forbid_database(app: FastAPI) -> None:
    def _boom() -> Any:
        raise AssertionError("o banco não pode ser acessado com id de caminho inválido")

    app.state.uow_factory = _boom


@pytest.mark.parametrize("bad_id", BAD_IDS)
@pytest.mark.parametrize(("method", "template", "body"), ROUTES)
def test_id_de_caminho_invalido_devolve_404_padronizado(
    app: FastAPI,
    method: str,
    template: str,
    body: dict[str, Any] | None,
    bad_id: str,
) -> None:
    _forbid_database(app)
    with TestClient(app) as client:
        resp = client.request(method, template.format(bad=bad_id), json=body)

    assert resp.status_code == 404, resp.text
    assert resp.headers["content-type"].startswith("application/json")
    assert set(resp.json()) == {"detail"}
    assert "Traceback" not in resp.text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0b1f6e52-6d6a-4c35-9e1e-2a5f3b6f1c11", True),
        ("nao-existe", True),
        ("m-unscored", True),
        ("", False),
        ("a\x00b", False),
        ("a\nb", False),
        ("a\x7fb", False),
        ("x" * MAX_PATH_ID_LENGTH, True),
        ("x" * (MAX_PATH_ID_LENGTH + 1), False),
    ],
)
def test_is_valid_path_id(value: str, expected: bool) -> None:
    check: Callable[[str], bool] = is_valid_path_id
    assert check(value) is expected
