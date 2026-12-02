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
from app.domain.errors import ConflictError, ValidationError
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


def test_user_recusa_caractere_de_controle_no_nome() -> None:
    for bad_name in ("a\u0000b", "a\nb", "a\x7fb"):
        with pytest.raises(ValidationError):
            User(id="u5", name=bad_name, level="iniciante")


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
        scored=True,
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
            scored=True,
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


def _attempt(**overrides: object) -> Attempt:
    fields: dict[str, object] = {
        "id": "a1",
        "user_id": "u1",
        "question_id": "q1",
        "selected": ("A",),
        "correct": True,
        "answered_at": datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
        "scored": True,
    }
    fields.update(overrides)
    return Attempt(**fields)  # type: ignore[arg-type]


def test_attempt_scored_e_obrigatorio_e_avulsa_sempre_pontuada() -> None:
    with pytest.raises(TypeError):
        Attempt(  # type: ignore[call-arg]
            id="a1",
            user_id="u1",
            question_id="q1",
            selected=("A",),
            correct=True,
            answered_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
        )

    # Somente tentativa de simulado pode ser não pontuada (RN-10)
    assert _attempt(mock_exam_id="m1", scored=False).scored is False
    with pytest.raises(ValidationError):
        _attempt(mock_exam_id=None, scored=False)


STARTED = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
FINISHED_AT = STARTED + timedelta(minutes=40)
FULL_ITEMS = (
    MockExamItem(position=1, question_id="q1", scored=True),
    MockExamItem(position=2, question_id="q2", scored=False),
)
DOMAIN_ITEMS = (MockExamItem(position=1, question_id="q1", scored=True),)


def _full(**overrides: object) -> MockExam:
    fields: dict[str, object] = {
        "id": "m1",
        "user_id": "u1",
        "kind": "full",
        "items": FULL_ITEMS,
        "started_at": STARTED,
    }
    fields.update(overrides)
    return MockExam(**fields)  # type: ignore[arg-type]


def _domain(**overrides: object) -> MockExam:
    fields: dict[str, object] = {
        "id": "m2",
        "user_id": "u1",
        "kind": "domain",
        "domain": "cloud_concepts",
        "items": DOMAIN_ITEMS,
        "started_at": STARTED,
    }
    fields.update(overrides)
    return MockExam(**fields)  # type: ignore[arg-type]


_FINISHED_OK: dict[str, object] = {
    "status": "finished",
    "finish_mode": "manual",
    "finished_at": FINISHED_AT,
    "score_pct": 70.0,
    "estimated_scaled_score": 700,
}
_ABANDONED_OK: dict[str, object] = {
    "status": "abandoned",
    "finish_mode": "abandoned",
    "finished_at": FINISHED_AT,
}


@pytest.mark.parametrize(
    "overrides",
    [
        # in_progress: sem término nem pontuação
        {"finish_mode": "manual"},
        {"finished_at": FINISHED_AT},
        {"score_pct": 70.0},
        {"estimated_scaled_score": 700},
        {"repeated_scored_count": 0},
        # abandoned: finish_mode="abandoned", com finished_at e sem pontuação
        {**_ABANDONED_OK, "finish_mode": "manual"},
        {**_ABANDONED_OK, "finish_mode": None},
        {**_ABANDONED_OK, "finished_at": None},
        {**_ABANDONED_OK, "score_pct": 50.0},
        {**_ABANDONED_OK, "estimated_scaled_score": 600},
        {**_ABANDONED_OK, "repeated_scored_count": 1},
        # finished: modo manual/automatic, finished_at e score_pct preenchidos
        {**_FINISHED_OK, "finish_mode": "abandoned"},
        {**_FINISHED_OK, "finish_mode": None},
        {**_FINISHED_OK, "finished_at": None},
        {**_FINISHED_OK, "score_pct": None},
        # D-51/INV-33: simulado completo finalizado exige nota estimada
        {**_FINISHED_OK, "estimated_scaled_score": None},
    ],
)
def test_ag05_simulado_completo_recusa_estado_inconsistente(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _full(**overrides)


def test_ag05_simulado_de_dominio_nao_tem_nota_estimada() -> None:
    finished = _domain(**{**_FINISHED_OK, "estimated_scaled_score": None})
    assert finished.estimated_scaled_score is None

    # D-51/INV-33: nota estimada existe somente no simulado completo
    with pytest.raises(ValidationError):
        _domain(**_FINISHED_OK)


def test_ag05_estados_validos_sao_aceitos() -> None:
    assert _full().status == "in_progress"
    assert _full(**_ABANDONED_OK).score_pct is None
    finished = _full(**{**_FINISHED_OK, "finish_mode": "automatic", "repeated_scored_count": 3})
    assert finished.duration_seconds == 40 * 60.0


def test_ag05_finish_transiciona_no_agregado_e_recusa_segunda_vez() -> None:
    exam = _full()
    finished = exam.finish(
        finish_mode="manual",
        finished_at=FINISHED_AT,
        score_pct=80.0,
        estimated_scaled_score=820,
        repeated_scored_count=1,
    )
    assert finished.status == "finished"
    assert finished.finish_mode == "manual"
    assert finished.score_pct == 80.0
    assert exam.status == "in_progress"  # o original não é alterado

    with pytest.raises(ConflictError):
        finished.finish(
            finish_mode="manual",
            finished_at=FINISHED_AT,
            score_pct=80.0,
            estimated_scaled_score=820,
            repeated_scored_count=1,
        )
    with pytest.raises(ConflictError):
        finished.abandon(finished_at=FINISHED_AT)

    # "abandoned" não é modo de envio
    with pytest.raises(ValidationError):
        exam.finish(
            finish_mode="abandoned",  # type: ignore[arg-type]
            finished_at=FINISHED_AT,
            score_pct=80.0,
            estimated_scaled_score=820,
            repeated_scored_count=1,
        )


def test_ag05_abandon_transiciona_no_agregado_e_recusa_segunda_vez() -> None:
    abandoned = _domain().abandon(finished_at=FINISHED_AT)
    assert abandoned.status == "abandoned"
    assert abandoned.finish_mode == "abandoned"
    assert abandoned.finished_at == FINISHED_AT
    assert abandoned.score_pct is None

    with pytest.raises(ConflictError):
        abandoned.abandon(finished_at=FINISHED_AT)
    with pytest.raises(ConflictError):
        abandoned.finish(
            finish_mode="automatic",
            finished_at=FINISHED_AT,
            score_pct=10.0,
            estimated_scaled_score=None,
            repeated_scored_count=None,
        )
