"""422 de entrada inválida no formato `ErrorResponse`, em pt-BR e sem eco de dados (RF-13, #14)."""

from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.errors import register_exception_handlers
from app.api.schemas import UserCreate, UserUpdate


@pytest.fixture()
def error_client() -> TestClient:
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/users")
    def create(payload: UserCreate) -> dict[str, str]:
        return {"name": payload.name}

    @app.patch("/users/u1")
    def update(payload: UserUpdate) -> dict[str, str]:
        return {"ok": "sim"}

    return TestClient(app)


@pytest.mark.parametrize(
    ("method", "payload", "expected"),
    [
        (
            "post",
            {"name": "a" * 51, "level": "iniciante"},
            "Campo `name`: O nome do aluno deve ter no máximo 50 caracteres.",
        ),
        (
            "post",
            {"name": "   ", "level": "iniciante"},
            "Campo `name`: O nome do aluno não pode ser vazio ou conter apenas espaços.",
        ),
        (
            "post",
            {"name": "Ana", "level": "avancado"},
            "Campo `level`: valor inválido; valores aceitos: 'iniciante' ou 'intermediario'.",
        ),
        (
            "post",
            {"name": "Ana", "level": "iniciante", "exam_date": "2000-01-01"},
            "Campo `exam_date`: A data da prova deve ser hoje ou uma data futura "
            "(America/Sao_Paulo).",
        ),
        (
            "post",
            {"name": "Ana", "level": "iniciante", "correct_keys": ["A"]},
            "Campo `correct_keys`: campo não permitido.",
        ),
        (
            "patch",
            {"name": None},
            "Campo `name`: O campo `name` não aceita null; omita-o para manter.",
        ),
        (
            "patch",
            {"level": None},
            "Campo `level`: O campo `level` não aceita null; omita-o para manter.",
        ),
    ],
)
def test_rf_13_entrada_invalida_vira_422_em_pt_br_sem_input_nem_ctx(
    error_client: TestClient, method: str, payload: dict[str, object], expected: str
) -> None:
    path = "/users" if method == "post" else "/users/u1"
    resp = getattr(error_client, method)(path, json=payload)

    assert resp.status_code == 422
    body = resp.json()
    assert body == {"detail": expected}
    assert "Value error" not in body["detail"]
    assert "a" * 51 not in body["detail"]


def test_rf_13_patch_com_exam_date_null_continua_valido(error_client: TestClient) -> None:
    resp = error_client.patch("/users/u1", json={"exam_date": None})
    assert resp.status_code == 200


def test_rf_13_json_malformado_e_campo_ausente(error_client: TestClient) -> None:
    resp = error_client.post(
        "/users", content=b"{nao json", headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 422
    assert resp.json() == {"detail": "JSON inválido."}

    resp = error_client.post("/users", json={"name": "Ana"})
    assert resp.status_code == 422
    assert resp.json() == {"detail": "Campo `level`: campo obrigatório."}


def test_rf_13_data_futura_passa(error_client: TestClient) -> None:
    resp = error_client.post(
        "/users",
        json={"name": "Ana", "level": "iniciante", "exam_date": date(2999, 1, 1).isoformat()},
    )
    assert resp.status_code == 200
