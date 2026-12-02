"""Revisão do PR #99 (issue #22): mutantes, consultas, volume e limites do progresso.

Cada teste de regra nomeia o mutante que ele mata (aplicado à mão e revertido na revisão):
M4 desempate por id invertido, M5 limite do histórico 10 -> 11, M9 histórico por domínio sem o
filtro `scored`, M10 tempo médio incluindo simulado, M11 fila vencida sem `is_active`, M14
acerto geral sem o filtro `scored` e M15 não pontuadas inflando a prontidão.
"""

import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, insert, update

from app.domain.entities import ReviewState
from app.domain.exam_spec import DOMAIN_IDS, TOPICS_BY_ID
from app.domain.rules import INSUFFICIENT_DATA_MESSAGE
from app.infrastructure.db import create_db_engine
from app.infrastructure.models import AttemptORM, MockExamORM, QuestionORM
from app.infrastructure.repositories import SQLAlchemyProgressQueryRepository
from app.infrastructure.seed import DEFAULT_SEED_PATH
from app.main import create_app

NOW = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)


class _Clock:
    def now(self) -> datetime:
        return NOW


@dataclass
class Env:
    client: TestClient
    app: FastAPI
    question_ids: list[str]
    by_topic: dict[str, list[str]]

    def user(self, name: str = "Aluno") -> str:
        resp = self.client.post("/users", json={"name": name, "level": "iniciante"})
        assert resp.status_code == 201, resp.text
        return str(resp.json()["id"])

    def progress(self, user_id: str) -> dict[str, Any]:
        resp = self.client.get(f"/users/{user_id}/progress")
        assert resp.status_code == 200, resp.text
        data: dict[str, Any] = resp.json()
        return data

    def insert_attempts(self, rows: list[dict[str, Any]]) -> None:
        with self.app.state.session_factory() as session:
            session.execute(insert(AttemptORM), rows)
            session.commit()

    def insert_exams(self, rows: list[dict[str, Any]]) -> None:
        with self.app.state.session_factory() as session:
            session.execute(insert(MockExamORM), rows)
            session.commit()

    def answer(
        self,
        user_id: str,
        topic: str,
        correct: bool,
        *,
        count: int = 1,
        scored: bool = True,
        mock_exam_id: str | None = None,
        response_time_seconds: float | None = None,
    ) -> list[dict[str, Any]]:
        qid = self.by_topic[topic][0]
        return [
            {
                "id": f"att-{uuid4().hex}",
                "user_id": user_id,
                "question_id": qid,
                "selected": ["A"] if correct else ["Z"],
                "correct": correct,
                "answered_at": NOW,
                "mock_exam_id": mock_exam_id,
                "scored": scored,
                "response_time_seconds": response_time_seconds,
            }
            for _ in range(count)
        ]


def finished_exam(
    exam_id: str,
    user_id: str,
    *,
    kind: str = "domain",
    finished_at: datetime | None = None,
    scaled: int | None = None,
) -> dict[str, Any]:
    done = finished_at or NOW
    return {
        "id": exam_id,
        "user_id": user_id,
        "kind": kind,
        "domain": "cloud_concepts" if kind == "domain" else None,
        "status": "finished",
        "started_at": done - timedelta(minutes=30),
        "deadline_at": None,
        "finish_mode": "manual",
        "finished_at": done,
        "score_pct": 50.0,
        "estimated_scaled_score": scaled,
        "repeated_scored_count": 0 if kind == "full" else None,
    }


@pytest.fixture()
def env(tmp_path: Path) -> Iterator[Env]:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'pr99.db'}")
    app = create_app(
        engine=engine, clock=_Clock(), seed_path=DEFAULT_SEED_PATH, load_seed_on_startup=True
    )
    with TestClient(app) as client:
        with app.state.uow_factory() as uow:
            questions = uow.questions.list_active()
        by_topic: dict[str, list[str]] = {}
        for q in sorted(questions, key=lambda item: item.id):
            by_topic.setdefault(q.topic, []).append(q.id)
        yield Env(client, app, [q.id for q in questions], by_topic)


# --- Mutantes M5, M4 (histórico) -------------------------------------------------------------


def test_historico_corta_em_10_simulados_do_mais_recente_ao_mais_antigo(env: Env) -> None:  # M5
    user = env.user()
    exams = [
        finished_exam(f"m-{i:02d}", user, finished_at=NOW - timedelta(days=12 - i))
        for i in range(12)
    ]
    env.insert_exams(exams)

    history = env.progress(user)["mock_history"]

    assert [h["id"] for h in history] == [f"m-{i:02d}" for i in range(11, 1, -1)]


def test_historico_desempata_por_id_decrescente_quando_finished_at_empata(env: Env) -> None:  # M4
    user = env.user()
    env.insert_exams([finished_exam(f"m-{c}", user) for c in "acb"])

    history = env.progress(user)["mock_history"]

    assert [h["id"] for h in history] == ["m-c", "m-b", "m-a"]


# --- Mutante M9 e lacuna "by_domain do histórico = by_domain do resultado" -------------------


def test_historico_por_dominio_ignora_nao_pontuadas_e_iguala_o_resultado_da_submissao(
    env: Env,
) -> None:  # M9
    user = env.user()
    with env.app.state.uow_factory() as uow:
        correct_map = {q.id: list(q.correct_keys) for q in uow.questions.list_active()}
    exam = env.client.post(f"/users/{user}/mock-exams", json={"kind": "full"}).json()
    resp = env.client.post(
        f"/users/{user}/mock-exams/{exam['id']}/submit",
        json={
            "answers": {q["id"]: correct_map[q["id"]] for q in exam["questions"]},
            "finish_mode": "manual",
        },
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()

    data = env.progress(user)

    # Os dados têm as 15 não pontuadas (65 tentativas), mas o domínio só conta as 50 pontuadas.
    assert data["total_answered"] == 65
    history_by_domain = data["mock_history"][0]["by_domain"]
    assert sum(d["total"] for d in history_by_domain) == 50
    assert history_by_domain == result["by_domain"]


# --- Mutante M10 -----------------------------------------------------------------------------


def test_tempo_medio_do_topico_so_considera_estudo_avulso(env: Env) -> None:  # M10
    user = env.user()
    env.insert_exams([finished_exam("m-time", user)])
    rows = env.answer(user, "cloud_benefits", True, response_time_seconds=10.0)
    rows += env.answer(user, "cloud_benefits", True, response_time_seconds=30.0)
    rows += env.answer(
        user, "cloud_benefits", True, mock_exam_id="m-time", response_time_seconds=500.0
    )
    env.insert_attempts(rows)

    topic = next(t for t in env.progress(user)["by_topic"] if t["topic"] == "cloud_benefits")

    assert topic["answered"] == 3
    assert topic["avg_response_time_seconds"] == 20.0


# --- Mutante M11 e desempate da prévia (M4) ---------------------------------------------------


def _due(env: Env, user: str, question_ids: list[str]) -> None:
    with env.app.state.uow_factory() as uow:
        for qid in question_ids:
            uow.review_states.upsert(
                ReviewState(user_id=user, question_id=qid, box=1, due_at=NOW - timedelta(hours=1))
            )
        uow.commit()


def test_fila_vencida_ignora_questao_inativa(env: Env) -> None:  # M11
    user = env.user()
    ids = sorted(env.question_ids)[:4]
    _due(env, user, ids)
    with env.app.state.session_factory() as session:
        session.execute(update(QuestionORM).where(QuestionORM.id == ids[0]).values(is_active=False))
        session.commit()

    data = env.progress(user)

    assert data["due_reviews_count"] == 3
    assert [i["question_id"] for i in data["due_reviews_preview"]] == ids[1:]


def test_previa_da_fila_desempata_por_question_id_crescente(env: Env) -> None:  # M4
    user = env.user()
    ids = sorted(env.question_ids)[:8]
    _due(env, user, list(reversed(ids)))

    data = env.progress(user)

    assert data["due_reviews_count"] == 8
    assert [i["question_id"] for i in data["due_reviews_preview"]] == ids[:5]


# --- Mutantes M14 e M15 (não pontuadas) --------------------------------------------------------


def test_acerto_geral_e_prontidao_ignoram_nao_pontuadas(env: Env) -> None:  # M14, M15
    user = env.user()
    env.insert_exams([finished_exam("m-full", user, kind="full", scaled=800)])
    rows = env.answer(user, "cloud_benefits", True, count=2)
    rows += env.answer(user, "cloud_benefits", False, count=2)
    # 15 não pontuadas certas num simulado: não podem puxar acerto nem prontidão.
    rows += env.answer(
        user, "access_management", True, count=15, scored=False, mock_exam_id="m-full"
    )
    env.insert_attempts(rows)

    data = env.progress(user)

    assert data["total_answered"] == 19
    assert data["overall_accuracy_pct"] == 50.0  # 2 de 4 pontuadas
    assert data["readiness"] == "inicial"  # só 4 pontuadas (< 10), embora haja 19 tentativas
    dom = next(d for d in data["by_domain"] if d["domain"] == "security_compliance")
    assert dom["answered"] == 0
    # D-52 item 2: o tópico, ao contrário do domínio, inclui as não pontuadas.
    top = next(t for t in data["by_topic"] if t["topic"] == "access_management")
    assert (top["answered"], top["correct"]) == (15, 15)


# --- Limites dos pontos fracos ------------------------------------------------------------------


def test_limite_de_70_por_cento_em_topico_e_dominio(env: Env) -> None:
    user_69, user_70, user_dom = env.user("69"), env.user("70"), env.user("dominio")
    rows = env.answer(user_69, "cloud_benefits", True, count=69)
    rows += env.answer(user_69, "cloud_benefits", False, count=31)
    rows += env.answer(user_70, "cloud_benefits", True, count=70)
    rows += env.answer(user_70, "cloud_benefits", False, count=30)
    # Domínio com exatamente 70% em 10 respostas, 2 por tópico (nenhum tópico chega a 3).
    tech = ("deploy_operate_methods", "global_infrastructure", "compute_services")
    flags = [True, True, True, True, False, False, True, True, True, False]
    for idx, ok in enumerate(flags):
        topic = (*tech, "database_services", "network_services")[idx // 2]
        rows += env.answer(user_dom, topic, ok)
    env.insert_attempts(rows)

    weak_69 = env.progress(user_69)["weak_points"]
    assert [(w["kind"], w["id"], w["accuracy_pct"]) for w in weak_69] == [
        ("domain", "cloud_concepts", 69.0),
        ("topic", "cloud_benefits", 69.0),
    ]
    data_70 = env.progress(user_70)
    assert (data_70["weak_points"], data_70["weak_points_message"]) == ([], None)
    data_dom = env.progress(user_dom)
    assert (data_dom["weak_points"], data_dom["weak_points_message"]) == ([], None)
    dom = next(d for d in data_dom["by_domain"] if d["domain"] == "cloud_technology_services")
    assert (dom["answered"], dom["accuracy_pct"]) == (10, 70.0)


def test_empate_em_ponto_fraco_desempata_por_id_e_corta_em_tres(env: Env) -> None:  # M4
    user = env.user()
    topics = ["cloud_benefits", "shared_responsibility", "compute_services", "pricing_models"]
    rows: list[dict[str, Any]] = []
    for topic in reversed(topics):  # ordem de inserção oposta à esperada
        rows += env.answer(user, topic, True, count=2)
        rows += env.answer(user, topic, False, count=2)
    env.insert_attempts(rows)

    data = env.progress(user)

    assert data["weak_points_message"] is None
    assert [(w["kind"], w["id"], w["accuracy_pct"]) for w in data["weak_points"]] == [
        ("topic", "cloud_benefits", 50.0),
        ("topic", "compute_services", 50.0),
        ("topic", "pricing_models", 50.0),
    ]


def test_sem_amostra_suficiente_devolve_mensagem(env: Env) -> None:
    user = env.user()
    env.insert_attempts(env.answer(user, "cloud_benefits", False, count=2))

    data = env.progress(user)

    assert (data["weak_points"], data["weak_points_message"]) == ([], INSUFFICIENT_DATA_MESSAGE)


# --- Volume ------------------------------------------------------------------------------------


def test_volume_de_3000_tentativas_bate_com_o_calculo_em_python(env: Env) -> None:
    user = env.user()
    env.insert_exams([finished_exam("m-vol", user, kind="full", scaled=700)])
    rng = random.Random(99)
    rows: list[dict[str, Any]] = []
    for _ in range(3000):
        qid = rng.choice(env.question_ids)
        in_mock = rng.random() < 0.25
        rows.append(
            {
                "id": f"att-{uuid4().hex}",
                "user_id": user,
                "question_id": qid,
                "selected": ["A"],
                "correct": rng.random() < 0.6,
                "answered_at": NOW,
                "mock_exam_id": "m-vol" if in_mock else None,
                "scored": (rng.random() < 0.7) if in_mock else True,
                "response_time_seconds": None,
            }
        )
    env.insert_attempts(rows)
    with env.app.state.uow_factory() as uow:
        meta = {q.id: (q.domain, q.topic) for q in uow.questions.list_active()}

    expected_topic: dict[str, list[int]] = {}
    expected_domain: dict[str, list[int]] = {}
    for row in rows:
        domain, topic = meta[row["question_id"]]
        t = expected_topic.setdefault(topic, [0, 0])
        t[0] += 1
        t[1] += int(row["correct"])
        if row["scored"]:
            d = expected_domain.setdefault(domain, [0, 0])
            d[0] += 1
            d[1] += int(row["correct"])
    scored_rows = [r for r in rows if r["scored"]]

    data = env.progress(user)

    assert data["total_answered"] == 3000
    assert data["overall_accuracy_pct"] == round(
        100.0 * sum(r["correct"] for r in scored_rows) / len(scored_rows), 2
    )
    assert {t["topic"]: [t["answered"], t["correct"]] for t in data["by_topic"]} == {
        topic: expected_topic.get(topic, [0, 0]) for topic in TOPICS_BY_ID
    }
    assert {d["domain"]: [d["answered"], d["correct"]] for d in data["by_domain"]} == {
        domain: expected_domain.get(domain, [0, 0]) for domain in DOMAIN_IDS
    }


# --- Sem N+1 e snapshot --------------------------------------------------------------------------


def _count_statements(env: Env, user: str) -> list[str]:
    statements: list[str] = []

    def _record(_conn: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        if statement.strip().upper() != "BEGIN":
            statements.append(statement)

    engine = env.app.state.engine
    event.listen(engine, "before_cursor_execute", _record)
    try:
        env.progress(user)
    finally:
        event.remove(engine, "before_cursor_execute", _record)
    return statements


def test_numero_de_consultas_nao_cresce_com_tentativas_nem_simulados(env: Env) -> None:
    small, big = env.user("pequeno"), env.user("grande")
    for user in (small, big):
        _due(env, user, sorted(env.question_ids)[:8])
    env.insert_exams([finished_exam("m-small", small, finished_at=NOW)])
    env.insert_attempts(env.answer(small, "cloud_benefits", True))
    exams = [
        finished_exam(f"m-big-{i:02d}", big, finished_at=NOW - timedelta(days=i)) for i in range(15)
    ]
    env.insert_exams(exams)
    rows: list[dict[str, Any]] = []
    for i, exam in enumerate(exams):
        rows += env.answer(big, "cloud_benefits", i % 2 == 0, count=20, mock_exam_id=exam["id"])
    rows += env.answer(big, "access_management", True, count=500)
    env.insert_attempts(rows)

    few = _count_statements(env, small)
    many = _count_statements(env, big)

    assert len(few) == len(many) == 10
    assert not [s for s in many if "FROM mock_exam_items" in s]  # sem consulta por simulado


def test_leitura_comeca_o_snapshot_antes_das_consultas_agregadas(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    for name in (
        "begin_snapshot",
        "get_attempt_totals",
        "get_scored_domain_stats",
        "get_topic_stats",
        "get_due_reviews_summary",
        "get_full_mock_pass_stats",
        "list_recent_finished_mock_exams",
    ):
        original = getattr(SQLAlchemyProgressQueryRepository, name)

        def _spy(self: Any, *args: Any, _name: str = name, _orig: Any = original, **kw: Any) -> Any:
            calls.append(_name)
            return _orig(self, *args, **kw)

        monkeypatch.setattr(SQLAlchemyProgressQueryRepository, name, _spy)

    env.progress(env.user())

    assert calls[0] == "begin_snapshot"
    assert calls.count("begin_snapshot") == 1
    assert len(calls) == 7


def test_begin_snapshot_usa_repeatable_read_somente_leitura_no_postgres() -> None:
    session = MagicMock()
    session.get_bind.return_value.dialect.name = "postgresql"

    SQLAlchemyProgressQueryRepository(session).begin_snapshot()

    (statement,) = session.execute.call_args.args
    assert str(statement) == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"


def test_begin_snapshot_nao_faz_nada_no_sqlite() -> None:
    session = MagicMock()
    session.get_bind.return_value.dialect.name = "sqlite"

    SQLAlchemyProgressQueryRepository(session).begin_snapshot()

    session.execute.assert_not_called()
