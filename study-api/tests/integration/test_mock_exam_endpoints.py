"""Testes de integração dos endpoints de simulado (issue #21).

Cobre criação, submissão, releitura imutável, prazo/abandono, recusa explicada (RF-31),
exceção da INV-59, questões não pontuadas (RN-10) e contagem de repetidas (RF-32).
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select

from app.api.schemas import (
    ESTIMATE_WARNING_TEXT,
    FORBIDDEN_PUBLIC_FIELDS,
    FORBIDDEN_UNSCORED_FIELDS,
    REPEATED_WARNING_TEXT,
)
from app.config import Settings
from app.domain.entities import Attempt, Question
from app.domain.exam_spec import DURATION_MINUTES, DomainId, TopicId
from app.infrastructure.db import create_session_factory
from app.infrastructure.models import QuestionORM
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
)
from app.main import create_app


class _MutableClock:
    def __init__(self, initial: datetime) -> None:
        self.current = initial

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


def _collect_json_keys(data: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(data, dict):
        keys.update(data.keys())
        for v in data.values():
            keys.update(_collect_json_keys(v))
    elif isinstance(data, list):
        for item in data:
            keys.update(_collect_json_keys(item))
    return keys


def _q(qid: str, domain: DomainId, topic: TopicId) -> Question:
    return Question(
        id=qid,
        domain=domain,
        topic=topic,
        difficulty="easy",
        text=f"Question {qid}?",
        options={"A": "A", "B": "B"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Explicação.",
        why_wrong={"B": "Errada B"},
        services=("EC2",),
        source_ref="https://docs.aws.amazon.com/ec2/",
        is_active=True,
    )


def test_simulado_completo_fluxo_anti_vazamento_nao_pontuadas_e_releitura(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        u1 = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        u2 = client.post("/users", json={"name": "Beto", "level": "iniciante"}).json()["id"]

        # Criar simulado completo -> 201, 65 questões, sem campos proibidos nem marcador (INV-10/69)
        resp_create = client.post(f"/users/{u1}/mock-exams", json={"kind": "full"})
        assert resp_create.status_code == 201
        created = resp_create.json()
        assert len(created["questions"]) == 65
        assert created["deadline_at"] is not None
        raw_keys = _collect_json_keys(created)
        assert raw_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
        assert raw_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)

        mock_id = created["id"]

        # Segundo completo em andamento -> 409 (INV-54)
        assert client.post(f"/users/{u1}/mock-exams", json={"kind": "full"}).status_code == 409

        # Outro aluno tentar submeter -> 404 (INV-56, D-10)
        assert (
            client.post(
                f"/users/{u2}/mock-exams/{mock_id}/submit", json={"answers": {}}
            ).status_code
            == 404
        )

        # Questão fora do simulado -> 422 (INV-28)
        assert (
            client.post(
                f"/users/{u1}/mock-exams/{mock_id}/submit",
                json={"answers": {"q-inexistente": ["A"]}},
            ).status_code
            == 422
        )

        # Submeter respondendo 40 questões e deixando 25 em branco (INV-30)
        # gabarito lido do banco (nunca supor "A"): 40 respondidas certas, 25 em branco
        with create_session_factory(db_engine)() as session:
            gabarito = {
                q.id: list(q.correct_keys) for q in session.scalars(select(QuestionORM)).all()
            }
        answered = [q["id"] for q in created["questions"][:40]]
        answers = {qid: gabarito[qid] for qid in answered}
        clock.advance(timedelta(minutes=30))
        resp_submit = client.post(
            f"/users/{u1}/mock-exams/{mock_id}/submit",
            json={"answers": answers, "finish_mode": "manual"},
        )
        assert resp_submit.status_code == 200
        result = resp_submit.json()
        assert result["status"] == "finished"
        assert result["finish_mode"] == "manual"
        assert result["estimate_warning"] == ESTIMATE_WARNING_TEXT
        with create_session_factory(db_engine)() as session:
            exam = SQLAlchemyMockExamRepository(session).get_by_id(mock_id)
        assert exam is not None
        certas = len(set(exam.scored_question_ids) & set(answered))  # só as 50 pontuadas contam
        # ADR-0009 à mão: nota = 100 + 900 * acertos / 50 (arredondada)
        assert result["estimated_scaled_score"] == round(100 + 900 * certas / 50)
        assert result["score_pct"] == round(100 * certas / 50, 2)
        assert result["repeated_scored_count"] == 0
        assert result["repeated_warning"] is None
        assert sum(1 for q in result["questions"] if q["scored"]) == 50
        assert sum(1 for q in result["questions"] if not q["scored"]) == 15

        # Submeter de novo -> 409 sem duplicar tentativas (INV-27)
        assert (
            client.post(
                f"/users/{u1}/mock-exams/{mock_id}/submit", json={"answers": {}}
            ).status_code
            == 409
        )

        with create_session_factory(db_engine)() as session:
            attempts = SQLAlchemyAttemptRepository(session).list_by_mock_exam(mock_id)
            assert len(attempts) == 65
            assert sum(1 for a in attempts if a.scored) == 50
            assert sum(1 for a in attempts if not a.scored) == 15
            # INV-23 / INV-70: todas as 65 (inclusive não pontuadas) têm ReviewState
            reviews = SQLAlchemyReviewStateRepository(session).list_by_user(u1)
            assert len(reviews) == 65

        # Releitura imutável via GET (PD-23, INV-61); outro aluno -> 404
        resp_get = client.get(f"/users/{u1}/mock-exams/{mock_id}")
        assert resp_get.status_code == 200
        assert resp_get.json() == result
        assert client.get(f"/users/{u2}/mock-exams/{mock_id}").status_code == 404


def test_inv_53_prazo_manual_automatico_e_abandono_sob_demanda(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

        # 1. Envio manual depois do prazo (90m + 1m) -> 409; automático dentro dos +2m -> 200
        m1 = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
        clock.advance(timedelta(minutes=DURATION_MINUTES + 1))

        assert (
            client.post(
                f"/users/{uid}/mock-exams/{m1}/submit",
                json={"answers": {}, "finish_mode": "manual"},
            ).status_code
            == 409
        )
        resp_auto = client.post(
            f"/users/{uid}/mock-exams/{m1}/submit",
            json={"answers": {}, "finish_mode": "automatic"},
        )
        assert resp_auto.status_code == 200
        assert resp_auto.json()["finish_mode"] == "automatic"

        # 2. Passou de 90m + 2m sem envio -> 409 e marcado como abandonado (0 tentativas)
        m2 = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
        clock.advance(timedelta(minutes=DURATION_MINUTES + 3))

        assert (
            client.post(
                f"/users/{uid}/mock-exams/{m2}/submit",
                json={"answers": {}, "finish_mode": "automatic"},
            ).status_code
            == 409
        )
        with create_session_factory(db_engine)() as session:
            exam_m2 = SQLAlchemyMockExamRepository(session).get_by_id(m2)
            assert exam_m2 is not None and exam_m2.status == "abandoned"
            assert SQLAlchemyAttemptRepository(session).list_by_mock_exam(m2) == []

        # Como m2 foi abandonado, um novo completo é aceito (INV-54)
        assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == 201


def test_rf_31_inv_71_recusa_explicada_e_log_estruturado(
    settings: Settings,
    db_engine: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=False)

    mock_logger = logging.getLogger("study_api")
    prev_propagate = mock_logger.propagate
    mock_logger.propagate = True
    try:
        with TestClient(app) as client:
            uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

            # 1. Banco com 64 questões -> bank_too_small; simulado de domínio funciona
            with create_session_factory(db_engine)() as session:
                q_repo = SQLAlchemyQuestionRepository(session)
                for i in range(64):
                    q_repo.upsert(_q(f"cc-{i}", "cloud_concepts", "cloud_benefits"))
                session.commit()

            with caplog.at_level(logging.WARNING, logger="study_api.mock_exam"):
                r_small = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"})
            assert r_small.status_code == 409
            assert r_small.json()["reason"] == "bank_too_small"
            assert any(r.message == "mock_exam_refused" for r in caplog.records)

            # Simulado de domínio continua disponível (Q-04, D-51)
            r_dom = client.post(
                f"/users/{uid}/mock-exams",
                json={"kind": "domain", "domain": "cloud_concepts"},
            )
            assert r_dom.status_code == 201
            assert r_dom.json()["deadline_at"] is None
            assert len(r_dom.json()["questions"]) == 10

            # 2. Banco com 65 questões, mas 3 domínios curtos -> domain_short listando todos
            with create_session_factory(db_engine)() as session:
                SQLAlchemyQuestionRepository(session).upsert(
                    _q("cc-64", "cloud_concepts", "cloud_benefits")
                )
                session.commit()

            r_short = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"})
            assert r_short.status_code == 409
            body = r_short.json()
            assert body["reason"] == "domain_short"
            short_domains = {s["domain"] for s in body["shortages"]}
            assert short_domains == {
                "security_compliance",
                "cloud_technology_services",
                "billing_pricing_support",
            }
    finally:
        mock_logger.propagate = prev_propagate


def test_inv_59_excecao_do_completo_e_inv_73_questoes_repetidas(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

        # Abre um simulado de domínio em billing (usa todas as 8 questões de billing)
        r_dom = client.post(
            f"/users/{uid}/mock-exams",
            json={"kind": "domain", "domain": "billing_pricing_support"},
        )
        assert r_dom.status_code == 201

        # INV-59 (exceção #80): completo é criado mesmo com billing em simulado de domínio
        r_full = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"})
        assert r_full.status_code == 201
        full_id = r_full.json()["id"]

        # Descobre quais são pontuadas e não pontuadas no banco para gravar 12 tentativas anteriores
        with create_session_factory(db_engine)() as session:
            exam = SQLAlchemyMockExamRepository(session).get_by_id(full_id)
            assert exam is not None
            scored_12 = exam.scored_question_ids[:12]
            unscored_1 = exam.unscored_question_ids[0]
            att_repo = SQLAlchemyAttemptRepository(session)
            for idx, qid in enumerate([*scored_12, unscored_1]):
                att_repo.add(
                    Attempt(
                        id=f"prior-{idx}",
                        user_id=uid,
                        question_id=qid,
                        selected=("A",),
                        correct=True,
                        answered_at=clock.now() - timedelta(days=1),
                        scored=True,
                    )
                )
            session.commit()

        # Submete o completo: conta 12 (a não pontuada não conta!) e traz o aviso RF-32
        clock.advance(timedelta(minutes=20))
        res = client.post(f"/users/{uid}/mock-exams/{full_id}/submit", json={"answers": {}}).json()
        assert res["repeated_scored_count"] == 12
        assert res["repeated_warning"] == REPEATED_WARNING_TEXT

        # Reler depois de novas tentativas mantém exatamente 12 (INV-61, INV-73)
        with create_session_factory(db_engine)() as session:
            SQLAlchemyAttemptRepository(session).add(
                Attempt(
                    id="later-attempt",
                    user_id=uid,
                    question_id=exam.scored_question_ids[20],
                    selected=("A",),
                    correct=True,
                    answered_at=clock.now() + timedelta(minutes=5),
                    scored=True,
                )
            )
            session.commit()

        reread = client.get(f"/users/{uid}/mock-exams/{full_id}").json()
        assert reread["repeated_scored_count"] == 12
        assert reread["repeated_warning"] == REPEATED_WARNING_TEXT


def test_inv_29_submissao_atomica_faz_rollback_em_falha(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app, raise_server_exceptions=False) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        mock_id = client.post(
            f"/users/{uid}/mock-exams",
            json={"kind": "domain", "domain": "billing_pricing_support"},
        ).json()["id"]

        def _boom(*_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError("falha simulada no finish")

        monkeypatch.setattr(SQLAlchemyMockExamRepository, "finish", _boom)

        resp = client.post(f"/users/{uid}/mock-exams/{mock_id}/submit", json={"answers": {}})
        assert resp.status_code == 500

        with create_session_factory(db_engine)() as session:
            exam = SQLAlchemyMockExamRepository(session).get_by_id(mock_id)
            assert exam is not None and exam.status == "in_progress"
            assert SQLAlchemyAttemptRepository(session).list_by_mock_exam(mock_id) == []
