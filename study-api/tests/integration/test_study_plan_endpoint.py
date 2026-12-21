"""Contrato do cronograma em `GET /users/{id}/progress` (issue #133, RF-37, ADR-0018)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.api.schemas import FORBIDDEN_PUBLIC_FIELDS, FORBIDDEN_UNSCORED_FIELDS
from app.domain.entities import Attempt, ReviewState
from app.domain.exam_spec import TOPICS
from app.infrastructure.db import create_db_engine
from app.infrastructure.seed import DEFAULT_SEED_PATH
from app.main import create_app


class FixedClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


NOW = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)  # 2026-11-29 12:00 em America/Sao_Paulo


def _client(tmp_path: Path, name: str, clock: FixedClock | None = None) -> tuple[TestClient, Any]:
    engine = create_db_engine(f"sqlite:///{tmp_path / name}")
    app = create_app(
        engine=engine,
        clock=clock or FixedClock(NOW),
        seed_path=DEFAULT_SEED_PATH,
        load_seed_on_startup=True,
    )
    return TestClient(app), app


def _user(client: TestClient, exam_date: str | None = None) -> str:
    payload: dict[str, Any] = {"name": "Aluna Plano", "level": "iniciante"}
    if exam_date:
        payload["exam_date"] = exam_date
    resp = client.post("/users", json=payload)
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _answer(app: Any, user_id: str, topic: str, *, correct: int, wrong: int, tag: str) -> None:
    with app.state.uow_factory() as uow:
        question_id = next(q.id for q in uow.questions.list_active() if q.topic == topic)
        for i in range(correct + wrong):
            ok = i < correct
            uow.attempts.add(
                Attempt(
                    id=f"{tag}-{i}",
                    user_id=user_id,
                    question_id=question_id,
                    selected=("A",) if ok else ("Z",),
                    correct=ok,
                    answered_at=NOW,
                    scored=True,
                )
            )
        uow.commit()


def _keys(obj: Any) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def _scheduled(plan: dict[str, Any]) -> list[str]:
    return [i["topic"] for p in plan["periods"] for i in p["items"]]


def test_aluno_novo_sem_data_recebe_ritmo_fixo_com_todos_os_topicos(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, "novo.db")
    with client:
        plan = client.get(f"/users/{_user(client)}/progress").json()["study_plan"]
    assert plan["mode"] == "sem_data"
    assert plan["summary"] == {
        "total": len(TOPICS),
        "seen": 0,
        "to_review": 0,
        "to_study": len(TOPICS),
        "unscheduled": 0,
    }
    assert sorted(_scheduled(plan)) == sorted(t.id for t in TOPICS)
    assert plan["covered"] == []
    assert plan["notice"]


def test_plano_muda_com_o_progresso_e_e_deterministico(tmp_path: Path) -> None:
    client, app = _client(tmp_path, "muda.db")
    with client:
        user_id = _user(client, exam_date="2026-12-20")  # 21 dias -> 3 semanas
        first = client.get(f"/users/{user_id}/progress").json()["study_plan"]
        assert first["mode"] == "semanal" and first["horizon_weeks"] == 3
        assert client.get(f"/users/{user_id}/progress").json()["study_plan"] == first

        _answer(app, user_id, "cloud_benefits", correct=9, wrong=1, tag="ok")
        _answer(app, user_id, "storage_services", correct=3, wrong=7, tag="ruim")
        second = client.get(f"/users/{user_id}/progress").json()["study_plan"]

    assert [i["topic"] for i in second["covered"]] == ["cloud_benefits"]
    assert second["covered"][0]["status"] == "visto"
    assert "cloud_benefits" not in _scheduled(second)
    assert _scheduled(second)[0] == "storage_services"  # fraco primeiro
    item = second["periods"][0]["items"][0]
    assert (item["status"], item["reason"]) == ("revisar", "acuracia_baixa")
    assert second["summary"]["seen"] == 1 and second["summary"]["to_review"] == 1
    assert second != first


def test_poucos_dias_deixa_o_excedente_fora_do_prazo(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, "poucos.db")
    with client:
        plan = client.get(f"/users/{_user(client, '2026-12-01')}/progress").json()["study_plan"]
    assert plan["mode"] == "diario"
    assert [p["kind"] for p in plan["periods"]] == ["dia", "dia"]
    assert len(plan["unscheduled"]) == len(TOPICS) - 4
    assert plan["summary"]["unscheduled"] == len(plan["unscheduled"])


def test_prova_passada_so_traz_o_resumo(tmp_path: Path) -> None:
    clock = FixedClock(NOW)
    client, _ = _client(tmp_path, "passada.db", clock)
    with client:
        user_id = _user(client, "2026-11-29")
        clock.current = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
        data = client.get(f"/users/{user_id}/progress").json()
    assert data["exam_date_passed"] is True
    plan = data["study_plan"]
    assert plan["mode"] == "prova_passada"
    assert plan["periods"] == [] and plan["unscheduled"] == []
    assert plan["notice"]


def test_plano_nao_expoe_campos_proibidos(tmp_path: Path) -> None:
    client, app = _client(tmp_path, "proibidos.db")
    with client:
        user_id = _user(client, "2026-12-20")
        _answer(app, user_id, "cloud_benefits", correct=2, wrong=6, tag="x")
        plan = client.get(f"/users/{user_id}/progress").json()["study_plan"]
    assert not _keys(plan) & (set(FORBIDDEN_PUBLIC_FIELDS) | set(FORBIDDEN_UNSCORED_FIELDS))
    assert "question_id" not in _keys(plan)


def _items(plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    every = [i for p in plan["periods"] for i in p["items"]] + plan["covered"] + plan["unscheduled"]
    return {i["topic"]: i for i in every}


def test_revisao_vencida_da_previa_chega_ao_plano(tmp_path: Path) -> None:
    """Liga a fila de revisão do caso de uso à regra: dominado + vencido vira `revisar`."""
    client, app = _client(tmp_path, "vencida.db")
    with client:
        user_id = _user(client, "2026-12-20")
        _answer(app, user_id, "cloud_benefits", correct=10, wrong=0, tag="dom")
        before = _items(client.get(f"/users/{user_id}/progress").json()["study_plan"])
        assert before["cloud_benefits"]["status"] == "visto"

        with app.state.uow_factory() as uow:
            question_id = next(
                q.id for q in uow.questions.list_active() if q.topic == "cloud_benefits"
            )
            uow.review_states.upsert(
                ReviewState(
                    user_id=user_id, question_id=question_id, box=1, due_at=NOW - timedelta(hours=1)
                )
            )
            uow.commit()
        data = client.get(f"/users/{user_id}/progress").json()

    assert [r["topic"] for r in data["due_reviews_preview"]] == ["cloud_benefits"]
    item = _items(data["study_plan"])["cloud_benefits"]
    assert (item["status"], item["reason"]) == ("revisar", "revisao_vencida")
    assert data["study_plan"]["covered"] == []


def test_pontos_fracos_do_progresso_guiam_a_prioridade_do_plano(tmp_path: Path) -> None:
    """Liga os pontos fracos do caso de uso à regra (tópico e domínio)."""
    client, app = _client(tmp_path, "fracos.db")
    with client:
        user_id = _user(client, "2027-02-01")  # 64 dias: semanas, tudo cabe
        _answer(
            app, user_id, "access_management", correct=3, wrong=7, tag="a"
        )  # 30%; domínio fraco
        _answer(app, user_id, "storage_services", correct=0, wrong=3, tag="b")  # 0%
        _answer(
            app, user_id, "cloud_economics", correct=2, wrong=1, tag="c"
        )  # 66,7%, fora da lista
        data = client.get(f"/users/{user_id}/progress").json()

    kinds = {(w["kind"], w["id"]) for w in data["weak_points"]}
    assert kinds == {
        ("domain", "security_compliance"),
        ("topic", "access_management"),
        ("topic", "storage_services"),
    }
    order = _scheduled(data["study_plan"])
    # fraco com domínio fraco antes do 0% (que só é fraco como tópico), e o fora da lista por último
    assert order[:3] == ["access_management", "storage_services", "cloud_economics"]
    # entre os novos, o domínio fraco (segurança) passa na frente do de maior peso (tecnologia)
    new_topics = [t for t in order[3:] if _items(data["study_plan"])[t]["status"] == "a_estudar"]
    assert new_topics[0] in {
        "shared_responsibility",
        "security_governance_compliance",
        "security_components",
    }


def test_ponto_fraco_listado_passa_na_frente_em_empate_de_acerto(tmp_path: Path) -> None:
    """Só 3 pontos fracos entram na lista (empate de acerto desempata por id): o 4º, mesmo igual
    em acerto, vem depois, embora o guia o ponha antes do `access_management`."""
    client, app = _client(tmp_path, "empate.db")
    with client:
        user_id = _user(client, "2027-02-01")
        for n, topic in enumerate(
            ("shared_responsibility", "access_management", "cloud_economics", "cloud_migration")
        ):
            _answer(app, user_id, topic, correct=0, wrong=3, tag=f"t{n}")
        data = client.get(f"/users/{user_id}/progress").json()

    listed = {w["id"] for w in data["weak_points"]}
    assert listed == {"access_management", "cloud_economics", "cloud_migration"}
    assert _scheduled(data["study_plan"])[:4] == [
        "cloud_migration",
        "cloud_economics",
        "access_management",
        "shared_responsibility",
    ]
