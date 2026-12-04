"""Testes de integração de `/users` e `/topics` (issue #19; RF-01, RF-02, INV-01 a 03)."""

from datetime import UTC, datetime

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
    fixed_now: datetime,
    *,
    load_seed_on_startup: bool = False,
) -> TestClient:
    app = create_app(
        settings=settings,
        engine=db_engine,
        clock=_FakeClock(fixed_now),
        load_seed_on_startup=load_seed_on_startup,
    )
    return TestClient(app)


NOW = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)  # 12:00 em America/Sao_Paulo
PAST_DATE_DETAIL = "A data da prova deve ser hoje ou uma data futura (America/Sao_Paulo)."


def test_users_criar_ler_e_alterar_perfil_com_now_injetado(
    settings: Settings,
    db_engine: Engine,
) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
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
) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        assert client.get("/users/nao-existe").status_code == 404
        assert client.patch("/users/nao-existe", json={"name": "Outro"}).status_code == 404


def test_inv_01_02_03_validacoes_422_no_cadastro_e_na_alteracao(
    settings: Settings,
    db_engine: Engine,
) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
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
) -> None:
    # Banco vazio: todos os 4 domínios e 19 tópicos aparecem com contagem 0 (RF-02, D-12)
    with _client_with_clock(
        settings,
        db_engine,
        NOW,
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

    # Com seed carregado (lote 2): contagens 32, 38, 44, 16 e todos os 19 tópicos com >= 4
    with _client_with_clock(
        settings,
        db_engine,
        NOW,
        load_seed_on_startup=True,
    ) as client_seeded:
        resp_seeded = client_seeded.get("/topics")
        assert resp_seeded.status_code == 200
        seeded_body = resp_seeded.json()
        assert [d["question_count"] for d in seeded_body["domains"]] == [32, 38, 44, 16]
        for dom in seeded_body["domains"]:
            assert sum(t["question_count"] for t in dom["topics"]) == dom["question_count"]
            assert all(t["question_count"] >= 4 for t in dom["topics"])


# --- Data da prova: fonte única no caso de uso, com Clock injetado (RNF-15, INV-03) -----


@pytest.mark.parametrize(
    ("now_utc", "accepted", "rejected"),
    [
        # 12:00 em SP: mesmo dia em UTC e em SP.
        (datetime(2026, 12, 10, 15, 0, tzinfo=UTC), "2026-12-10", "2026-12-09"),
        # 02:00 UTC de 10/12 ainda é 23:00 de 09/12 em SP: hoje em SP é 09/12.
        (datetime(2026, 12, 10, 2, 0, tzinfo=UTC), "2026-12-09", "2026-12-08"),
        # 21:00 em SP (00:00 UTC do dia seguinte): hoje em SP continua 10/12.
        (datetime(2026, 12, 11, 0, 0, tzinfo=UTC), "2026-12-10", "2026-12-09"),
        # 23:59 em SP (02:59 UTC do dia seguinte).
        (datetime(2026, 12, 11, 2, 59, tzinfo=UTC), "2026-12-10", "2026-12-09"),
        # 00:00 em SP (03:00 UTC): vira o dia.
        (datetime(2026, 12, 11, 3, 0, tzinfo=UTC), "2026-12-11", "2026-12-10"),
    ],
)
def test_data_da_prova_usa_o_dia_de_sao_paulo_do_clock_no_post_e_no_patch(
    settings: Settings,
    db_engine: Engine,
    now_utc: datetime,
    accepted: str,
    rejected: str,
) -> None:
    with _client_with_clock(settings, db_engine, now_utc) as client:
        ok = client.post(
            "/users", json={"name": "Ana", "level": "iniciante", "exam_date": accepted}
        )
        assert ok.status_code == 201
        assert ok.json()["exam_date"] == accepted

        bad = client.post(
            "/users", json={"name": "Ana", "level": "iniciante", "exam_date": rejected}
        )
        assert bad.status_code == 422
        assert bad.json() == {"detail": PAST_DATE_DETAIL}

        uid = ok.json()["id"]
        patch_ok = client.patch(f"/users/{uid}", json={"exam_date": accepted})
        assert patch_ok.status_code == 200
        patch_bad = client.patch(f"/users/{uid}", json={"exam_date": rejected})
        assert patch_bad.status_code == 422
        assert patch_bad.json() == {"detail": PAST_DATE_DETAIL}
        assert client.get(f"/users/{uid}").json()["exam_date"] == accepted


# --- Caracteres de controle no nome ----------------------------------------------------


@pytest.mark.parametrize("bad_name", ["a\u0000b", "a\nb", "a\tb", "a\x7fb", "a\x1bb"])
def test_nome_com_caractere_de_controle_vira_422_padronizado_no_post_e_no_patch(
    settings: Settings, db_engine: Engine, bad_name: str
) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        resp = client.post("/users", json={"name": bad_name, "level": "iniciante"})
        assert resp.status_code == 422
        assert resp.headers["content-type"].startswith("application/json")
        assert resp.json() == {
            "detail": "Campo `name`: O nome do aluno não pode conter caracteres de controle."
        }

        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        resp_patch = client.patch(f"/users/{uid}", json={"name": bad_name})
        assert resp_patch.status_code == 422
        assert resp_patch.headers["content-type"].startswith("application/json")
        assert "caracteres de controle" in resp_patch.json()["detail"]
        assert client.get(f"/users/{uid}").json()["name"] == "Ana"


# --- 404 padronizado, PATCH parcial, null e campos extras -------------------------------


def test_404_tem_corpo_padronizado_sem_stack_trace(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        for resp in (
            client.get("/users/nao-existe"),
            client.patch("/users/nao-existe", json={"name": "Outro"}),
        ):
            assert resp.status_code == 404
            assert resp.headers["content-type"].startswith("application/json")
            assert resp.json() == {"detail": "Aluno não encontrado: nao-existe"}
            assert "Traceback" not in resp.text


def _create(client: TestClient, **extra: object) -> dict[str, object]:
    payload = {"name": "Ana", "level": "iniciante", **extra}
    resp = client.post("/users", json=payload)
    assert resp.status_code == 201
    return dict(resp.json())


def test_patch_vazio_devolve_200_sem_alterar(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        created = _create(client, exam_date="2026-12-20")
        resp = client.patch(f"/users/{created['id']}", json={})
        assert resp.status_code == 200
        assert resp.json() == created
        assert client.get(f"/users/{created['id']}").json() == created


def test_patch_so_nome_mantem_data_e_nivel(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        created = _create(client, exam_date="2026-12-20")
        resp = client.patch(f"/users/{created['id']}", json={"name": "x"})
        assert resp.status_code == 200
        assert resp.json() == {**created, "name": "x"}
        assert client.get(f"/users/{created['id']}").json()["exam_date"] == "2026-12-20"


def test_patch_so_data_mantem_nome_e_nivel(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        created = _create(client, exam_date="2026-12-20")
        resp = client.patch(f"/users/{created['id']}", json={"exam_date": "2027-02-01"})
        assert resp.status_code == 200
        assert resp.json() == {**created, "exam_date": "2027-02-01"}
        assert client.get(f"/users/{created['id']}").json()["name"] == "Ana"


def test_patch_exam_date_null_remove_a_data(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        created = _create(client, exam_date="2026-12-20")
        resp = client.patch(f"/users/{created['id']}", json={"exam_date": None})
        assert resp.status_code == 200
        assert resp.json() == {**created, "exam_date": None}
        assert client.get(f"/users/{created['id']}").json()["exam_date"] is None


def test_patch_name_null_e_campo_extra_dao_422(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        created = _create(client)
        uid = created["id"]
        null_name = client.patch(f"/users/{uid}", json={"name": None})
        assert null_name.status_code == 422
        assert "detail" in null_name.json()
        extra_patch = client.patch(f"/users/{uid}", json={"id": "outro"})
        assert extra_patch.status_code == 422
        assert extra_patch.json() == {"detail": "Campo `id`: campo não permitido."}
        extra_post = client.post("/users", json={"name": "Ana", "level": "iniciante", "x": 1})
        assert extra_post.status_code == 422
        assert client.get(f"/users/{uid}").json() == created


def test_get_health_responde_ok(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok", "database": "ok"}


# --- Anti-vazamento em GET /topics (INV-10) ---------------------------------------------

_TOPICS_KEYS = {"exam_code", "exam_name", "domains"}
_DOMAIN_KEYS = {"id", "name_pt", "name_en", "weight", "question_count", "topics"}
_TOPIC_KEYS = {"id", "domain_id", "task_statement", "name_pt", "name_en", "question_count"}


def _all_keys(node: object) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _all_keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _all_keys(v)}
    return set()


def test_topics_nao_vaza_gabarito_nem_alternativas(settings: Settings, db_engine: Engine) -> None:
    with _client_with_clock(settings, db_engine, NOW, load_seed_on_startup=True) as client:
        body = client.get("/topics").json()
    assert set(body) == _TOPICS_KEYS
    for domain in body["domains"]:
        assert set(domain) == _DOMAIN_KEYS
        for topic in domain["topics"]:
            assert set(topic) == _TOPIC_KEYS
    leaked = {"correct_keys", "explanation", "why_wrong", "options"}
    assert not leaked & _all_keys(body)
