"""Testes de integração da persistência e invariantes da F1-03 (issue #13).

Cobre: criar/ler/atualizar, FKs, constraints de unicidade e check, e as invariantes
INV-16, INV-20, INV-22, INV-53, INV-63, INV-64, INV-66 e INV-68.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamItem,
    Question,
    ReviewState,
    User,
)
from app.domain.errors import ConflictError
from app.domain.exam_spec import DURATION_MINUTES, DomainId, TopicId
from app.infrastructure.db import create_session_factory
from app.infrastructure.models import AttemptORM, ReviewStateORM
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
    SQLAlchemyUserRepository,
)
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork


def _make_question(
    qid: str,
    *,
    domain: DomainId = "cloud_concepts",
    topic: TopicId = "cloud_benefits",
    is_active: bool = True,
) -> Question:
    return Question(
        id=qid,
        domain=domain,
        topic=topic,
        difficulty="easy",
        text=f"Question {qid} text in English?",
        options={"A": "Option A", "B": "Option B", "C": "Option C", "D": "Option D"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Explicação em pt-BR.",
        why_wrong={"B": "Errada B", "C": "Errada C", "D": "Errada D"},
        services=("EC2",),
        source_ref="https://docs.aws.amazon.com/ec2/",
        is_active=is_active,
    )


# --- User (D-02, D-47) ----------------------------------------------------------------


def test_user_criar_ler_e_alterar_perfil(db_session: Session) -> None:
    repo = SQLAlchemyUserRepository(db_session)
    created = repo.create(
        User(id="u1", name="Suzana", level="iniciante", exam_date=date(2026, 12, 20))
    )
    db_session.commit()

    loaded = repo.get_by_id("u1")
    assert loaded == created

    updated = repo.update(
        User(id="u1", name="Suzana C.", level="intermediario", exam_date=date(2027, 1, 15))
    )
    db_session.commit()
    assert updated.name == "Suzana C."
    assert updated.level == "intermediario"
    assert updated.exam_date == date(2027, 1, 15)


# --- Question e INV-64 (questão inativa mantém tentativas) ----------------------------


def test_inv_64_questao_inativa_sai_da_selecao_mas_mantem_tentativas(db_session: Session) -> None:
    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))
    questions.upsert(_make_question("q1"))
    questions.upsert(_make_question("q2"))
    attempts.add(
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q1",
            selected=("A",),
            correct=True,
            answered_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
        )
    )
    db_session.commit()

    questions.deactivate("q1")
    db_session.commit()

    active_ids = [q.id for q in questions.list_active()]
    assert active_ids == ["q2"]

    user_attempts = attempts.list_by_user("u1")
    assert len(user_attempts) == 1
    assert user_attempts[0].question_id == "q1"


# --- INV-16 (Attempt append-only, sem update nem delete) ------------------------------


def test_inv_16_attempt_repo_nao_expoe_update_nem_delete_e_acrescenta(db_session: Session) -> None:
    assert not hasattr(SQLAlchemyAttemptRepository, "update")
    assert not hasattr(SQLAlchemyAttemptRepository, "delete")
    assert not hasattr(SQLAlchemyAttemptRepository, "remove")

    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))
    questions.upsert(_make_question("q1"))
    t1 = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 11, 27, 12, 5, tzinfo=UTC)
    attempts.add(
        Attempt(
            id="a1", user_id="u1", question_id="q1", selected=("B",), correct=False, answered_at=t1
        )
    )
    attempts.add(
        Attempt(
            id="a2", user_id="u1", question_id="q1", selected=("A",), correct=True, answered_at=t2
        )
    )
    db_session.commit()

    history = attempts.list_by_user("u1")
    assert [a.id for a in history] == ["a1", "a2"]


# --- INV-20 (CHECK box 1..5) e INV-22 (unique user, question) -------------------------


def test_inv_20_check_constraint_impede_box_fora_de_1_a_5(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    db_session.add(
        ReviewStateORM(
            user_id="u1",
            question_id="q1",
            box=0,
            due_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    db_session.add(
        ReviewStateORM(
            user_id="u1",
            question_id="q1",
            box=6,
            due_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_inv_22_unique_review_state_por_aluno_e_questao(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    repo = SQLAlchemyReviewStateRepository(db_session)
    repo.upsert(ReviewState(user_id="u1", question_id="q1", box=1, due_at=now))
    db_session.commit()

    # Inserir segundo registro direto viola UniqueConstraint
    db_session.add(ReviewStateORM(user_id="u1", question_id="q1", box=2, due_at=now))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Upsert atualiza o mesmo registro
    updated = repo.upsert(
        ReviewState(user_id="u1", question_id="q1", box=2, due_at=now + timedelta(days=2))
    )
    db_session.commit()
    assert updated.box == 2
    assert len(repo.list_by_user("u1")) == 1


# --- Foreign Keys em SQLite e Postgres ------------------------------------------------


def test_fk_impede_tentativa_com_aluno_ou_questao_inexistente(db_session: Session) -> None:
    db_session.add(
        AttemptORM(
            id="a-fk",
            user_id="usuario-inexistente",
            question_id="questao-inexistente",
            selected=["A"],
            correct=True,
            answered_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
            scored=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


# --- INV-63 e INV-66 (ServedQuestion e tempo por questão) -----------------------------


def test_inv_63_e_inv_66_questao_servida_e_tempo_exato(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyUserRepository(db_session).create(User(id="u2", name="Beto", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    served_repo = SQLAlchemyServedQuestionRepository(db_session)
    t_serve = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)
    t_answer = datetime(2026, 11, 27, 12, 0, 45, tzinfo=UTC)

    # Sem registro servido -> conflito (INV-63)
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u1", "q1", t_answer)

    # Servir para u1 -> u2 não pode responder
    served = served_repo.serve("u1", "q1", t_serve)
    assert served.is_open is True
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u2", "q1", t_answer)

    # Responder fecha o registro e calcula o tempo exato (INV-66)
    closed = served_repo.mark_answered("u1", "q1", t_answer)
    assert closed.is_open is False
    assert closed.response_time_seconds == 45.0

    # Responder de novo sem nova entrega -> conflito (INV-63)
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u1", "q1", t_answer + timedelta(seconds=10))

    # Nova entrega renova o registro (D-26)
    renewed = served_repo.serve("u1", "q1", t_answer + timedelta(minutes=5))
    assert renewed.is_open is True


# --- INV-53 e INV-68 (MockExam com 65 questões: 50 pontuadas + 15 não pontuadas) ------


def test_inv_53_e_inv_68_simulado_completo_e_marcador_imutavel(db_session: Session) -> None:
    # O repositório não expõe alteração de itens ou do marcador scored (INV-68)
    for forbidden in ("update_items", "set_scored", "update_unscored", "replace_items"):
        assert not hasattr(SQLAlchemyMockExamRepository, forbidden)

    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    mock_exams = SQLAlchemyMockExamRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))

    # 65 questões nos pesos D-57: 16, 19, 22, 8 (50 pontuadas + 15 não pontuadas)
    domain_plan: list[tuple[DomainId, TopicId, int, int]] = [
        ("cloud_concepts", "cloud_benefits", 12, 4),
        ("security_compliance", "shared_responsibility", 15, 4),
        ("cloud_technology_services", "compute_services", 17, 5),
        ("billing_pricing_support", "pricing_models", 6, 2),
    ]
    items: list[MockExamItem] = []
    pos = 1
    for dom, top, scored_cnt, unscored_cnt in domain_plan:
        for i in range(scored_cnt):
            qid = f"{dom}_s_{i}"
            questions.upsert(_make_question(qid, domain=dom, topic=top))
            items.append(MockExamItem(position=pos, question_id=qid, scored=True))
            pos += 1
        for i in range(unscored_cnt):
            qid = f"{dom}_u_{i}"
            questions.upsert(_make_question(qid, domain=dom, topic=top))
            items.append(MockExamItem(position=pos, question_id=qid, scored=False))
            pos += 1

    started = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
    created = mock_exams.create(
        MockExam(id="m-full", user_id="u1", kind="full", items=tuple(items), started_at=started)
    )
    db_session.commit()

    assert len(created.question_ids) == 65
    assert len(created.scored_question_ids) == 50
    assert len(created.unscored_question_ids) == 15
    assert created.deadline_at == started + timedelta(minutes=DURATION_MINUTES)

    unscored_at_creation = created.unscored_question_ids

    finished_at = started + timedelta(minutes=42)
    finished = mock_exams.finish(
        "m-full",
        finish_mode="manual",
        finished_at=finished_at,
        score_pct=80.0,
        estimated_scaled_score=820,
        repeated_scored_count=0,
    )
    # Gravar uma tentativa não pontuada e verificar o campo `scored=False`
    unscored_qid = unscored_at_creation[0]
    attempts.add(
        Attempt(
            id="a-mock-u",
            user_id="u1",
            question_id=unscored_qid,
            selected=("A",),
            correct=True,
            answered_at=finished_at,
            mock_exam_id="m-full",
            scored=False,
        )
    )
    db_session.commit()

    reloaded = mock_exams.get_by_id("m-full")
    assert reloaded is not None
    assert reloaded.status == "finished"
    assert reloaded.finish_mode == "manual"
    assert reloaded.unscored_question_ids == unscored_at_creation
    assert reloaded.duration_seconds == 42 * 60.0
    assert finished.estimated_scaled_score == 820

    saved_attempts = attempts.list_by_mock_exam("m-full")
    assert len(saved_attempts) == 1
    assert saved_attempts[0].scored is False
    assert saved_attempts[0].response_time_seconds is None


def test_unit_of_work_faz_rollback_em_erro(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)
    uow = SQLAlchemyUnitOfWork(session_factory)

    with pytest.raises(RuntimeError, match="falha simulada"):
        with uow:
            uow.users.create(User(id="u-rollback", name="Teste", level="iniciante"))
            raise RuntimeError("falha simulada")

    with uow:
        assert uow.users.get_by_id("u-rollback") is None
