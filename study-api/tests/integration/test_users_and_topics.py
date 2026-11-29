"""Testes de integração de `/users` e `/topics` (issue #19; RF-01, RF-02, INV-01 a 03)."""

from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Settings
from app.domain.exam_spec import DOMAIN_IDS, TOPIC_IDS
from app.main import create_app


class _FakeClock:
    def __init__(self, fixed_now: datetime) -> None:
        self._fixed_now = fixed_now

    def now(self) -> datetime:
        return self._fixed_now


def _client_with_clock(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    fixed_date: date,
    *,
    load_seed_on_startup: bool = False,
) -> TestClient:
    fixed_now = datetime(fixed_date.year, fixed_date.month, fixed_date.day, 15, 0, tzinfo=UTC)
    monkeypatch.setattr("app.api.schemas.today_sao_paulo", lambda: fixed_date)
    app = create_app(
        settings=settings,
        engine=db_engine,
        clock=_FakeClock(fixed_now),
        load_seed_on_startup=load_seed_on_startup,
    )
    return TestClient(app)


def test_users_criar_ler_e_alterar_perfil_com_now_injetado(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = date(2026, 12, 10)
    with _client_with_clock(settings, db_engine, monkeypatch, today) as client:
        # Criar com data = hoje (INV-03, D-02)
        resp_create = client.post(
            "/users",
            json={"name": "  Suzana  ", "level": "iniciante", "exam_date": "2026-12-10"},
        )
        assert resp_create.status_code == 201
        created = resp_create.json()
        assert created["id"]
        assert created["name"] == "Suzana"
        assert created["level"] == "iniciante"
        assert created["exam_date"] == "2026-12-10"

        # Ler pelo id
        resp_get = client.get(f"/users/{created['id']}")
        assert resp_get.status_code == 200
        assert resp_get.json() == created

        # Criar sem data da prova
        resp_no_date = client.post("/users", json={"name": "Carlos", "level": "intermediario"})
        assert resp_no_date.status_code == 201
        assert resp_no_date.json()["exam_date"] is None

        # Alterar nome, nível e data futura (D-47)
        resp_patch = client.patch(
            f"/users/{created['id']}",
            json={"name": "Suzana C.", "level": "intermediario", "exam_date": "2027-01-20"},
        )
        assert resp_patch.status_code == 200
        assert resp_patch.json()["name"] == "Suzana C."
        assert resp_patch.json()["level"] == "intermediario"
        assert resp_patch.json()["exam_date"] == "2027-01-20"

        # Sem listagem de alunos (critério de aceite / RA-01)
        assert client.get("/users").status_code == 405


def test_users_404_para_id_inexistente(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _client_with_clock(settings, db_engine, monkeypatch, date(2026, 12, 10)) as client:
        assert client.get("/users/nao-existe").status_code == 404
        assert client.patch("/users/nao-existe", json={"name": "Outro"}).status_code == 404


def test_inv_01_02_03_validacoes_422_no_cadastro_e_na_alteracao(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = date(2026, 12, 10)
    with _client_with_clock(settings, db_engine, monkeypatch, today) as client:
        # INV-01: nível inválido
        assert client.post("/users", json={"name": "Ana", "level": "avancado"}).status_code == 422

        # INV-02: nome vazio, só espaços ou 51 caracteres (inclusive acentuados)
        for bad_name in ("", "   ", "a" * 51, "á" * 51):
            assert (
                client.post("/users", json={"name": bad_name, "level": "iniciante"}).status_code
                == 422
            )

        # Nome com exatamente 50 caracteres acentuados é aceito
        ok_resp = client.post("/users", json={"name": "á" * 50, "level": "iniciante"})
        assert ok_resp.status_code == 201
        uid = ok_resp.json()["id"]

        # INV-03: data passada ou malformada no cadastro
        assert (
            client.post(
                "/users",
                json={"name": "Ana", "level": "iniciante", "exam_date": "2026-12-09"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/users",
                json={"name": "Ana", "level": "iniciante", "exam_date": "data-invalida"},
            ).status_code
            == 422
        )

        # INV-03 na alteração: data passada retorna 422 e não altera o cadastro
        patch_past = client.patch(f"/users/{uid}", json={"exam_date": "2026-12-09"})
        assert patch_past.status_code == 422
        assert client.get(f"/users/{uid}").json()["exam_date"] is None

        # INV-01 / INV-02 na alteração
        assert client.patch(f"/users/{uid}", json={"level": "expert"}).status_code == 422
        assert client.patch(f"/users/{uid}", json={"name": "   "}).status_code == 422


def test_topics_lista_fechada_com_banco_vazio_e_com_seed(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Banco vazio: todos os 4 domínios e 19 tópicos aparecem com contagem 0 (RF-02, D-12)
    with _client_with_clock(
        settings,
        db_engine,
        monkeypatch,
        date(2026, 12, 10),
        load_seed_on_startup=False,
    ) as client:
        resp_empty = client.get("/topics")
        assert resp_empty.status_code == 200
        body = resp_empty.json()
        assert [d["id"] for d in body["domains"]] == list(DOMAIN_IDS)
        all_topics = [t for d in body["domains"] for t in d["topics"]]
        assert [t["id"] for t in all_topics] == list(TOPIC_IDS)
        assert all(d["question_count"] == 0 for d in body["domains"])
        assert all(t["question_count"] == 0 for t in all_topics)

    # Com seed carregado: contagens 16, 19, 22, 8 e todos os 19 tópicos com >= 2
    with _client_with_clock(
        settings,
        db_engine,
        monkeypatch,
        date(2026, 12, 10),
        load_seed_on_startup=True,
    ) as client_seeded:
        resp_seeded = client_seeded.get("/topics")
        assert resp_seeded.status_code == 200
        seeded_body = resp_seeded.json()
        assert [d["question_count"] for d in seeded_body["domains"]] == [16, 19, 22, 8]
        for dom in seeded_body["domains"]:
            assert sum(t["question_count"] for t in dom["topics"]) == dom["question_count"]
            assert all(t["question_count"] >= 2 for t in dom["topics"])
