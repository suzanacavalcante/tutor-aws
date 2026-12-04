"""Testes de integração de `/questions/next`, `/answers` e `/review-queue` (issue #20).

Cobre INV-10, INV-11, INV-12, INV-14, INV-15, INV-17, INV-23, INV-36, INV-63 e INV-66.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.api.schemas import FORBIDDEN_PUBLIC_FIELDS, FORBIDDEN_UNSCORED_FIELDS
from app.application import retry as retry_module
from app.application.use_cases import submit_answer as submit_answer_module
from app.config import Settings
from app.domain.entities import MockExam, MockExamItem, Question
from app.domain.errors import TransientConflictError
from app.infrastructure.db import create_session_factory
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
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


def _make_multi_select_question(qid: str = "q-multi") -> Question:
    return Question(
        id=qid,
        domain="cloud_concepts",
        topic="cloud_benefits",
        difficulty="medium",
        text="Select TWO cloud benefits.",
        options={"A": "Agility", "B": "Global reach", "C": "Manual hardware", "D": "Fixed CapEx"},
        correct_keys=("A", "B"),
        multi_select=True,
        explanation="Explicação multi.",
        why_wrong={"C": "Errada C", "D": "Errada D"},
        services=("AWS Cloud",),
        source_ref="https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
        is_active=True,
    )


def test_fluxo_completo_anti_vazamento_tempo_leitner_e_fila_de_revisao(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    # Espia `grade` para provar INV-14
    grade_calls: list[str] = []
    real_grade = submit_answer_module.grade

    def _spy_grade(question: Question, selected: Any) -> bool:
        grade_calls.append(question.id)
        return real_grade(question, selected)

    monkeypatch.setattr(submit_answer_module, "grade", _spy_grade)

    with TestClient(app) as client:
        user_id = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

        # 1. Pedir questão pública (INV-10: sem campos proibidos nem marcador)
        resp_next = client.post(
            f"/users/{user_id}/questions/next",
            json={"n": 1, "domain": "cloud_concepts"},
        )
        assert resp_next.status_code == 200
        questions = resp_next.json()
        assert len(questions) == 1
        raw_keys = _collect_json_keys(questions)
        assert raw_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
        assert raw_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)
        qid = questions[0]["id"]

        # O gabarito vem do banco, não de uma suposição: a questão sorteada depende da
        # ordenação de `pick_next_questions`, que não é contrato deste teste.
        with create_session_factory(db_engine)() as session:
            stored = SQLAlchemyQuestionRepository(session).get_by_id(qid)
            assert stored is not None
            correct_keys = list(stored.correct_keys)

        # 2. Avançar relógio 45 segundos e responder certo (INV-11, INV-14, INV-23, INV-66)
        clock.advance(timedelta(seconds=45))
        resp_ans = client.post(
            f"/users/{user_id}/answers",
            json={"question_id": qid, "selected": correct_keys},
        )
        assert resp_ans.status_code == 200
        ans = resp_ans.json()
        assert ans["correct"] is True
        assert ans["correct_keys"] == correct_keys
        assert ans["explanation"]
        assert ans["why_wrong"]
        assert ans["source_ref"].startswith("https://")
        assert grade_calls == [qid]

        # Confere Attempt (tempo = 45.0s) e ReviewState (caixa 2, due em +2 dias)
        session_factory = create_session_factory(db_engine)
        with session_factory() as session:
            attempts = SQLAlchemyAttemptRepository(session).list_by_user(user_id)
            assert len(attempts) == 1
            assert attempts[0].response_time_seconds == 45.0
            review = SQLAlchemyReviewStateRepository(session).get(user_id, qid)
            assert review is not None
            assert review.box == 2
            assert review.due_at == clock.now() + timedelta(days=2)

        # 3. Antes de 2 dias, fila de revisão vazia; após 2 dias, aparece sem campos proibidos
        assert client.get(f"/users/{user_id}/review-queue").json()["total_due"] == 0

        clock.advance(timedelta(days=2))
        resp_queue = client.get(f"/users/{user_id}/review-queue")
        assert resp_queue.status_code == 200
        queue_body = resp_queue.json()
        assert queue_body["total_due"] == 1
        assert queue_body["items"][0]["question"]["id"] == qid
        queue_keys = _collect_json_keys(queue_body)
        assert queue_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
        assert queue_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)


def test_inv_63_guarda_a3_e_d_03_reentrega_sem_resposta(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        u1 = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        u2 = client.post("/users", json={"name": "Beto", "level": "iniciante"}).json()["id"]

        # Responder sem chamar next_questions -> 409 e 0 tentativas
        resp_unserved = client.post(
            f"/users/{u1}/answers",
            json={"question_id": "cc-001", "selected": ["A"]},
        )
        assert resp_unserved.status_code == 409

        # Servir para u1 e testar D-03 (reentrega sem resposta renova served_at)
        q_first = client.post(
            f"/users/{u1}/questions/next",
            json={"n": 1, "topic": "cloud_benefits"},
        ).json()[0]
        qid = q_first["id"]

        clock.advance(timedelta(minutes=5))
        # Segunda entrega sem responder renova served_at
        client.post(f"/users/{u1}/questions/next", json={"n": 4, "topic": "cloud_benefits"})

        # Aluno u2 não pode responder questão servida apenas para u1 -> 409
        assert (
            client.post(
                f"/users/{u2}/answers",
                json={"question_id": qid, "selected": ["A"]},
            ).status_code
            == 409
        )

        # u1 responde com sucesso (1ª vez)
        clock.advance(timedelta(seconds=20))
        assert (
            client.post(
                f"/users/{u1}/answers",
                json={"question_id": qid, "selected": ["A"]},
            ).status_code
            == 200
        )

        # u1 tenta responder de novo sem nova entrega -> 409 e contagem não muda
        assert (
            client.post(
                f"/users/{u1}/answers",
                json={"question_id": qid, "selected": ["A"]},
            ).status_code
            == 409
        )

        with create_session_factory(db_engine)() as session:
            assert len(SQLAlchemyAttemptRepository(session).list_by_user(u1)) == 1


def test_inv_17_e_inv_36_trava_de_simulado_em_andamento_e_liberacao(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

        session_factory = create_session_factory(db_engine)
        with session_factory() as session:
            # Cria simulado de domínio em andamento contendo bp-007 e bp-008
            SQLAlchemyMockExamRepository(session).create(
                MockExam(
                    id="m-open",
                    user_id=uid,
                    kind="domain",
                    domain="billing_pricing_support",
                    items=(
                        MockExamItem(position=1, question_id="bp-007", scored=True),
                        MockExamItem(position=2, question_id="bp-008", scored=True),
                    ),
                    started_at=clock.now(),
                )
            )
            # Mesmo que houvesse ServedQuestion prévia, a trava do simulado bloqueia com 409
            SQLAlchemyServedQuestionRepository(session).serve(uid, "bp-007", clock.now())
            session.commit()

        # INV-36: next_questions não devolve questões do simulado em andamento
        picked = client.post(
            f"/users/{uid}/questions/next",
            json={"n": 10, "topic": "technical_resources_support"},
        ).json()
        assert {"bp-007", "bp-008"}.isdisjoint({q["id"] for q in picked})

        # INV-17: responder via /answers retorna 409 e não grava
        assert (
            client.post(
                f"/users/{uid}/answers",
                json={"question_id": "bp-007", "selected": ["A"]},
            ).status_code
            == 409
        )

        # Após finalizar o simulado, a questão volta ao estudo avulso
        with session_factory() as session:
            SQLAlchemyMockExamRepository(session).finish(
                "m-open",
                finish_mode="manual",
                finished_at=clock.now() + timedelta(minutes=10),
                score_pct=50.0,
                estimated_scaled_score=None,
                repeated_scored_count=None,
            )
            session.commit()

        clock.advance(timedelta(minutes=15))
        picked_after = client.post(
            f"/users/{uid}/questions/next",
            json={"n": 10, "topic": "technical_resources_support"},
        ).json()
        assert {"bp-007", "bp-008"}.issubset({q["id"] for q in picked_after})
        assert (
            client.post(
                f"/users/{uid}/answers",
                json={"question_id": "bp-007", "selected": ["A"]},
            ).status_code
            == 200
        )


def test_inv_12_multipla_escolha_erros_404_422_e_d_12_lista_vazia(
    settings: Settings,
    db_engine: Engine,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=False)

    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]

        # D-12: tópico válido sem questões -> lista vazia
        assert (
            client.post(
                f"/users/{uid}/questions/next",
                json={"n": 1, "topic": "cloud_benefits"},
            ).json()
            == []
        )

        # Filtro inválido -> 422; usuário inexistente -> 404
        assert (
            client.post(
                f"/users/{uid}/questions/next",
                json={"n": 1, "topic": "topico_invalido"},
            ).status_code
            == 422
        )
        assert client.post("/users/nao-existe/questions/next", json={"n": 1}).status_code == 404
        assert client.get("/users/nao-existe/review-queue").status_code == 404
        assert (
            client.post(
                f"/users/{uid}/answers",
                json={"question_id": "nao-existe", "selected": ["A"]},
            ).status_code
            == 404
        )

        # Insere questão multi_select e testa seleção inválida (422) e acerto com ordem trocada
        with create_session_factory(db_engine)() as session:
            SQLAlchemyQuestionRepository(session).upsert(_make_multi_select_question("q-multi"))
            session.commit()

        client.post(f"/users/{uid}/questions/next", json={"n": 1})

        # INV-12: alternativa fora das opções -> 422 sem gravar tentativa
        assert (
            client.post(
                f"/users/{uid}/answers",
                json={"question_id": "q-multi", "selected": ["Z"]},
            ).status_code
            == 422
        )

        # Ordem trocada acerta multi_select
        resp_ok = client.post(
            f"/users/{uid}/answers",
            json={"question_id": "q-multi", "selected": ["B", "A"]},
        )
        assert resp_ok.status_code == 200
        assert resp_ok.json()["correct"] is True


def test_inv_15_atomicidade_falha_no_review_state_faz_rollback_de_attempt(
    settings: Settings,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)

    with TestClient(app, raise_server_exceptions=False) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        qid = client.post(f"/users/{uid}/questions/next", json={"n": 1}).json()[0]["id"]

        def _boom(*_args: Any, **_kwargs: Any) -> Any:
            raise RuntimeError("falha simulada no ReviewState")

        monkeypatch.setattr(SQLAlchemyReviewStateRepository, "upsert", _boom)

        resp = client.post(
            f"/users/{uid}/answers",
            json={"question_id": qid, "selected": ["A"]},
        )
        assert resp.status_code == 500

        # INV-15: 0 gravações parciais; Attempt não gravada e ServedQuestion segue aberta
        with create_session_factory(db_engine)() as session:
            assert SQLAlchemyAttemptRepository(session).list_by_user(uid) == []
            served = SQLAlchemyServedQuestionRepository(session).get(uid, qid)
            assert served is not None and served.is_open is True


@pytest.mark.parametrize("n", [True, 0, 21, 1.5, "3"])
def test_next_rejeita_n_invalido_com_422_sem_coagir_tipos(
    settings: Settings, db_engine: Engine, n: Any
) -> None:
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=False)
    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        resp = client.post(f"/users/{uid}/questions/next", json={"n": n})
        assert resp.status_code == 422


def test_next_n_limite_superior_20_e_aceito(settings: Settings, db_engine: Engine) -> None:
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=True)
    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        assert client.post(f"/users/{uid}/questions/next", json={"n": 20}).status_code == 200


def test_next_deadlock_transitorio_e_refeito_e_esgotado_vira_409(
    settings: Settings, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deadlock/serialização no `serve_many`: retry curto; esgotado, 409 padronizado."""
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=True)
    real = SQLAlchemyServedQuestionRepository.serve_many
    falhas = {"restantes": 1}

    def _serve_many(self: Any, user_id: str, question_ids: Any, served_at: datetime) -> Any:
        if falhas["restantes"] > 0:
            falhas["restantes"] -= 1
            raise TransientConflictError("deadlock simulado")
        return real(self, user_id, question_ids, served_at)

    monkeypatch.setattr(SQLAlchemyServedQuestionRepository, "serve_many", _serve_many)
    monkeypatch.setattr(retry_module.time, "sleep", lambda _s: None)
    with TestClient(app, raise_server_exceptions=False) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        ok = client.post(f"/users/{uid}/questions/next", json={"n": 3})
        assert ok.status_code == 200 and len(ok.json()) == 3

        falhas["restantes"] = 99
        esgotado = client.post(f"/users/{uid}/questions/next", json={"n": 3})
        assert esgotado.status_code == 409
        assert set(esgotado.json()) == {"detail"}
        assert "deadlock" not in esgotado.text.lower()


def test_fila_de_revisao_exclui_questao_inativa(settings: Settings, db_engine: Engine) -> None:
    clock = _MutableClock(datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC))
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)
    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        qid = client.post(f"/users/{uid}/questions/next", json={"n": 1}).json()[0]["id"]
        client.post(f"/users/{uid}/answers", json={"question_id": qid, "selected": ["A"]})
        clock.advance(timedelta(days=30))
        assert client.get(f"/users/{uid}/review-queue").json()["total_due"] == 1

        with create_session_factory(db_engine)() as session:
            SQLAlchemyQuestionRepository(session).deactivate(qid)
            session.commit()

        body = client.get(f"/users/{uid}/review-queue").json()
        assert body["total_due"] == 0
        assert body["items"] == []


def test_selecao_extra_normalizacao_e_chave_invalida_em_resposta_unica(
    settings: Settings, db_engine: Engine
) -> None:
    """Decisões do LLD 5.6: chaves a mais = errada (200); " A " vira "A"; chave inválida = 422
    sem consumir a entrega (a mesma entrega ainda pode ser respondida)."""
    single = Question(
        id="q-single",
        domain="cloud_concepts",
        topic="cloud_benefits",
        difficulty="easy",
        text="Pick ONE.",
        options={"A": "Certa", "B": "Errada", "C": "Errada 2", "D": "Errada 3"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Porque A.",
        why_wrong={"B": "x", "C": "y", "D": "z"},
        services=("AWS Cloud",),
        source_ref="https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
        is_active=True,
    )
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=False)
    with TestClient(app) as client:
        uid = client.post("/users", json={"name": "Ana", "level": "iniciante"}).json()["id"]
        with create_session_factory(db_engine)() as session:
            SQLAlchemyQuestionRepository(session).upsert(single)
            SQLAlchemyQuestionRepository(session).upsert(replace(single, id="q-single-2"))
            session.commit()
        assert len(client.post(f"/users/{uid}/questions/next", json={"n": 2}).json()) == 2
        url = f"/users/{uid}/answers"

        invalid = client.post(url, json={"question_id": "q-single", "selected": ["Z"]})
        assert invalid.status_code == 422
        with create_session_factory(db_engine)() as session:
            assert SQLAlchemyAttemptRepository(session).list_by_user(uid) == []
            served = SQLAlchemyServedQuestionRepository(session).get(uid, "q-single")
            assert served is not None and served.is_open is True

        extra = client.post(url, json={"question_id": "q-single", "selected": ["A", "B"]})
        assert extra.status_code == 200
        assert extra.json()["correct"] is False

        stripped = client.post(url, json={"question_id": "q-single-2", "selected": [" A "]})
        assert stripped.status_code == 200
        assert stripped.json()["correct"] is True
