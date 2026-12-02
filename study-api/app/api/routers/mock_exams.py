"""Router HTTP de simulados (criar, submeter e reler resultado — issue #21)."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import MockExamIdPath, UserIdPath, get_clock, get_uow_factory
from app.api.routers.study import to_question_public
from app.api.schemas import (
    DomainResultOut,
    MockExamCreate,
    MockExamPublic,
    MockExamQuestionFeedback,
    MockExamResult,
    MockExamSubmit,
    estimate_warning_for,
)
from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.mock_exams import (
    GetMockExamResultUseCase,
    MockExamResultData,
    StartMockExamUseCase,
    SubmitMockExamUseCase,
)

router = APIRouter(prefix="/users/{user_id}/mock-exams", tags=["mock-exams"])


def _to_mock_exam_result(data: MockExamResultData) -> MockExamResult:
    exam = data.exam
    if exam.finished_at is None or exam.finish_mode is None or exam.score_pct is None:
        raise RuntimeError("Simulado finalizado sem dados de resultado.")
    return MockExamResult(
        id=exam.id,
        user_id=exam.user_id,
        kind=exam.kind,
        domain=exam.domain,
        status=exam.status,
        finish_mode=exam.finish_mode,
        started_at=exam.started_at,
        finished_at=exam.finished_at,
        score_pct=exam.score_pct,
        estimated_scaled_score=exam.estimated_scaled_score,
        passed=data.passed,
        estimate_warning=estimate_warning_for(exam.kind),
        repeated_scored_count=exam.repeated_scored_count,
        repeated_warning=data.repeated_warning,
        by_domain=[
            DomainResultOut(
                domain=d.domain,
                name_pt=d.name_pt,
                correct=d.correct,
                total=d.total,
                accuracy_pct=d.accuracy_pct,
                band=d.band,
                low_sample_warning=d.low_sample_warning,
            )
            for d in data.by_domain
        ],
        questions=[
            MockExamQuestionFeedback(
                question_id=q.question_id,
                domain=q.domain,
                topic=q.topic,
                selected=list(q.selected),
                correct=q.correct,
                scored=q.scored,
                correct_keys=list(q.correct_keys),
                explanation=q.explanation,
                why_wrong=q.why_wrong,
                source_ref=q.source_ref,
            )
            for q in data.questions
        ],
    )


@router.post("", response_model=MockExamPublic, status_code=status.HTTP_201_CREATED)
def start_mock_exam(
    user_id: UserIdPath,
    payload: MockExamCreate,
    request: Request,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> MockExamPublic:
    """Cria um simulado completo ou de domínio sem campos proibidos nem marcador não pontuada."""
    seed_report = getattr(request.app.state, "seed_report", None)
    bank_version = getattr(seed_report, "bank_version", "unknown")

    exam, questions = StartMockExamUseCase(
        uow_factory,
        clock,
        bank_version=bank_version,
    ).execute(
        user_id,
        kind=payload.kind,
        domain=payload.domain,
    )
    return MockExamPublic(
        id=exam.id,
        user_id=exam.user_id,
        kind=exam.kind,
        domain=exam.domain,
        status=exam.status,
        started_at=exam.started_at,
        deadline_at=exam.deadline_at,
        questions=[to_question_public(q) for q in questions],
    )


@router.post("/{mock_exam_id}/submit", response_model=MockExamResult)
def submit_mock_exam(
    user_id: UserIdPath,
    mock_exam_id: MockExamIdPath,
    payload: MockExamSubmit,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> MockExamResult:
    """Submete e corrige o simulado, revelando feedback e as 15 não pontuadas no completo."""
    result = SubmitMockExamUseCase(uow_factory, clock).execute(
        user_id,
        mock_exam_id,
        answers=payload.answers,
        finish_mode=payload.finish_mode,
    )
    return _to_mock_exam_result(result)


@router.get("/{mock_exam_id}", response_model=MockExamResult)
def get_mock_exam_result(
    user_id: UserIdPath,
    mock_exam_id: MockExamIdPath,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
) -> MockExamResult:
    """Relê o resultado imutável de um simulado finalizado do aluno (PD-23, INV-61)."""
    result = GetMockExamResultUseCase(uow_factory).execute(user_id, mock_exam_id)
    return _to_mock_exam_result(result)
