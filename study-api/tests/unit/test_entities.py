"""Testes unitários das entidades de domínio (issue #13; INV-16, INV-20, INV-53, INV-66, INV-68)."""

from dataclasses import FrozenInstanceError
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamItem,
    ReviewState,
    ServedQuestion,
    User,
)
from app.domain.errors import ValidationError
from app.domain.exam_spec import DURATION_MINUTES


def test_user_corta_espacos_e_valida_nome_e_nivel() -> None:
    user = User(id="u1", name="  Suzana  ", level="iniciante", exam_date=date(2026, 12, 20))
    assert user.name == "Suzana"

    with pytest.raises(ValidationError):
        User(id="u2", name="   ", level="iniciante")
    with pytest.raises(ValidationError):
        User(id="u3", name="a" * 51, level="iniciante")
    with pytest.raises(ValidationError):
        User(id="u4", name="Ana", level="avancado")  # type: ignore[arg-type]


def test_review_state_valida_caixa_entre_1_e_5() -> None:
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    assert ReviewState(user_id="u1", question_id="q1", box=1, due_at=now).box == 1
    assert ReviewState(user_id="u1", question_id="q1", box=5, due_at=now).box == 5

    with pytest.raises(ValidationError):
        ReviewState(user_id="u1", question_id="q1", box=0, due_at=now)
    with pytest.raises(ValidationError):
        ReviewState(user_id="u1", question_id="q1", box=6, due_at=now)


def test_attempt_e_imutavel_e_valida_tempo_por_questao() -> None:
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    avulsa = Attempt(
        id="a1",
        user_id="u1",
        question_id="q1",
        selected=("A",),
        correct=True,
        answered_at=now,
        response_time_seconds=42.5,
    )
    with pytest.raises(FrozenInstanceError):
        avulsa.correct = False  # type: ignore[misc]

    # INV-66: tentativa de simulado não tem tempo por questão
    with pytest.raises(ValidationError):
        Attempt(
            id="a2",
            user_id="u1",
            question_id="q1",
            selected=("A",),
            correct=True,
            answered_at=now,
            mock_exam_id="m1",
            response_time_seconds=10.0,
        )


def test_mock_exam_completo_tem_prazo_do_exam_spec_e_separa_pontuadas() -> None:
    started = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    items = (
        MockExamItem(position=1, question_id="q1", scored=True),
        MockExamItem(position=2, question_id="q2", scored=False),
    )
    exam = MockExam(id="m1", user_id="u1", kind="full", items=items, started_at=started)
    assert exam.deadline_at == started + timedelta(minutes=DURATION_MINUTES)
    assert exam.question_ids == ("q1", "q2")
    assert exam.scored_question_ids == ("q1",)
    assert exam.unscored_question_ids == ("q2",)

    # INV-53: prazo divergente do exam_spec é recusado
    with pytest.raises(ValidationError):
        MockExam(
            id="m2",
            user_id="u1",
            kind="full",
            items=items,
            started_at=started,
            deadline_at=started + timedelta(minutes=30),
        )


def test_mock_exam_de_dominio_nao_tem_prazo_nem_nao_pontuadas() -> None:
    started = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    items = (MockExamItem(position=1, question_id="q1", scored=True),)
    exam = MockExam(
        id="m1",
        user_id="u1",
        kind="domain",
        domain="cloud_concepts",
        items=items,
        started_at=started,
    )
    assert exam.deadline_at is None
    assert exam.unscored_question_ids == ()

    with pytest.raises(ValidationError):
        MockExam(
            id="m2",
            user_id="u1",
            kind="domain",
            domain="cloud_concepts",
            items=items,
            started_at=started,
            deadline_at=started + timedelta(minutes=90),
        )
    with pytest.raises(ValidationError):
        MockExam(
            id="m3",
            user_id="u1",
            kind="domain",
            domain="cloud_concepts",
            items=(MockExamItem(position=1, question_id="q1", scored=False),),
            started_at=started,
        )


def test_served_question_calcula_tempo_exato() -> None:
    served_at = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)
    answered_at = datetime(2026, 11, 27, 12, 1, 15, tzinfo=UTC)

    open_q = ServedQuestion(user_id="u1", question_id="q1", served_at=served_at)
    assert open_q.is_open is True
    assert open_q.response_time_seconds is None

    closed_q = ServedQuestion(
        user_id="u1",
        question_id="q1",
        served_at=served_at,
        answered_at=answered_at,
    )
    assert closed_q.is_open is False
    assert closed_q.response_time_seconds == 75.0

    with pytest.raises(ValidationError):
        ServedQuestion(
            user_id="u1",
            question_id="q1",
            served_at=answered_at,
            answered_at=served_at,
        )
