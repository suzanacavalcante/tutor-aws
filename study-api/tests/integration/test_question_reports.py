"""Testes de integração de reporte de questão (RF-35, INV-75, D-61, AM-35, AM-36, #86)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.cli.bank_report import run_bank_report
from app.config import Settings
from app.domain.entities import QuestionReport
from app.domain.errors import ConflictError
from app.infrastructure.db import create_session_factory
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyQuestionReportRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
)
from app.main import create_app


class _FixedClock:
    def __init__(self, current: datetime) -> None:
        self._current = current

    def now(self) -> datetime:
        return self._current


def test_report_question_estudo_avulso_inv75_duplicado_409_e_nao_altera_agregados(
    settings: Settings,
    db_engine: Engine,
) -> None:
    """INV-75: reporte aceito em questão servida não altera questão, tentativas nem revisão."""
    clock = _FixedClock(datetime(2026, 12, 5, 15, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Aluno Reporte", "level": "iniciante"}).json()[
            "id"
        ]
        served_q = client.post(f"/users/{uid}/questions/next", json={"n": 1}).json()[0]
        qid = served_q["id"]

        session_factory = create_session_factory(db_engine)
        with session_factory() as session:
            q_before = SQLAlchemyQuestionRepository(session).get_by_id(qid)
            attempts_before = SQLAlchemyAttemptRepository(session).list_by_user(uid)
            reviews_before = SQLAlchemyReviewStateRepository(session).list_by_user(uid)

        resp = client.post(
            f"/users/{uid}/question-reports",
            json={"question_id": qid, "category": "ambiguous"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["question_id"] == qid
        assert body["category"] == "ambiguous"
        assert "não foi alterada" in body["message"]
        assert "correct_keys" not in body
        assert "explanation" not in body
        assert "why_wrong" not in body

        # INV-75: questão, tentativas e estado de revisão permanecem 100% intactos
        with session_factory() as session:
            assert SQLAlchemyQuestionRepository(session).get_by_id(qid) == q_before
            assert SQLAlchemyAttemptRepository(session).list_by_user(uid) == attempts_before
            assert SQLAlchemyReviewStateRepository(session).list_by_user(uid) == reviews_before

        # INV-75: reporte repetido pelo mesmo aluno e questão -> 409
        dup = client.post(
            f"/users/{uid}/question-reports",
            json={"question_id": qid, "category": "wrong_key"},
        )
        assert dup.status_code == 409


def test_report_question_regras_422_404_simulado_em_andamento_e_sem_texto_livre(
    settings: Settings,
    db_engine: Engine,
) -> None:
    """INV-75/AM-36: 422 para nunca servida, simulado aberto, categoria inválida ou texto livre."""
    clock = _FixedClock(datetime(2026, 12, 5, 15, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Maria", "level": "intermediario"}).json()["id"]

        # 404 para aluno ou questão inexistente
        assert (
            client.post(
                "/users/nao-existe/question-reports",
                json={"question_id": "cc-001", "category": "other"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/users/{uid}/question-reports",
                json={"question_id": "questao-inexistente", "category": "other"},
            ).status_code
            == 404
        )

        # 422 para categoria fora da lista fechada e para campo extra de texto livre (AM-36)
        assert (
            client.post(
                f"/users/{uid}/question-reports",
                json={"question_id": "cc-001", "category": "categoria_invalida"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"/users/{uid}/question-reports",
                json={
                    "question_id": "cc-001",
                    "category": "other",
                    "comment": "texto livre proibido",
                },
            ).status_code
            == 422
        )

        # 422 para questão nunca servida nem respondida pelo aluno
        assert (
            client.post(
                f"/users/{uid}/question-reports",
                json={"question_id": "cc-001", "category": "wrong_key"},
            ).status_code
            == 422
        )

        # Inicia simulado de domínio -> questão do simulado em andamento dá 422 até submissão
        exam = client.post(
            f"/users/{uid}/mock-exams",
            json={"kind": "domain", "domain": "cloud_concepts"},
        ).json()
        exam_qid = exam["questions"][0]["id"]
        # Sem servir antes, o 422 viria do check "nunca servida"; marca a questão como servida
        # no estudo avulso para que só a regra do simulado em andamento possa recusar.
        with create_session_factory(db_engine)() as session:
            SQLAlchemyServedQuestionRepository(session).serve(uid, exam_qid, clock.now())
            session.commit()
        em_andamento = client.post(
            f"/users/{uid}/question-reports",
            json={"question_id": exam_qid, "category": "outdated_source"},
        )
        assert em_andamento.status_code == 422
        assert "simulado em andamento" in em_andamento.text

        # Após submissão do simulado, o reporte da questão passa a ser aceito (201)
        assert (
            client.post(
                f"/users/{uid}/mock-exams/{exam['id']}/submit",
                json={"answers": {}, "finish_mode": "manual"},
            ).status_code
            == 200
        )
        ok_after = client.post(
            f"/users/{uid}/question-reports",
            json={"question_id": exam_qid, "category": "outdated_source"},
        )
        assert ok_after.status_code == 201


def test_relatorio_do_banco_inclui_secao_de_reportes_por_categoria_sem_nome_aluno(
    settings: Settings,
    db_engine: Engine,
) -> None:
    """RF-35 no relatório do banco: contagem por questão ativa e categoria, sem nomes (RNF-30)."""
    clock = _FixedClock(datetime(2026, 12, 5, 15, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        u1 = client.post("/users", json={"name": "Joana Sigilosa", "level": "iniciante"}).json()[
            "id"
        ]
        u2 = client.post("/users", json={"name": "Pedro Oculto", "level": "intermediario"}).json()[
            "id"
        ]
        # Serve a mesma questão para os dois alunos via tópico pequeno
        q1 = client.post(
            f"/users/{u1}/questions/next",
            json={"n": 10, "topic": "cloud_benefits"},
        ).json()[0]["id"]
        client.post(
            f"/users/{u2}/questions/next",
            json={"n": 10, "topic": "cloud_benefits"},
        )

        assert (
            client.post(
                f"/users/{u1}/question-reports",
                json={"question_id": q1, "category": "wrong_key"},
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/users/{u2}/question-reports",
                json={"question_id": q1, "category": "wrong_key"},
            ).status_code
            == 201
        )

    json_out = run_bank_report(db_engine, as_json=True)
    text_out = run_bank_report(db_engine, as_json=False)

    for secret in ("Joana Sigilosa", "Pedro Oculto", u1, u2):
        assert secret not in json_out
        assert secret not in text_out

    data = json.loads(json_out)
    item = next(q for q in data["by_question"] if q["question_id"] == q1)
    assert item["reports_by_category"] == {"wrong_key": 2}
    assert "Reportes de questões por categoria (RF-35)" in text_out
    assert f"{q1}" in text_out and "wrong_key:2" in text_out


def test_repositorio_create_duplicado_direto_levanta_conflito_de_dominio(
    settings: Settings,
    db_engine: Engine,
) -> None:
    """Corrida: o create() duplicado (sem passar pelo exists()) vira ConflictError (409)."""
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=True)
    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Aluno Corrida", "level": "iniciante"}).json()[
            "id"
        ]
        qid = client.post(f"/users/{uid}/questions/next", json={"n": 1}).json()[0]["id"]

    now = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyQuestionReportRepository(session)
        repo.create(QuestionReport("r1", uid, qid, "other", now))
        with pytest.raises(ConflictError):
            repo.create(QuestionReport("r2", uid, qid, "wrong_key", now))
