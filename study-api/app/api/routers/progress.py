"""Router de progresso do aluno (`GET /users/{user_id}/progress`, issue #22)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import UserIdPath, get_clock, get_uow_factory
from app.api.schemas import (
    ESTIMATE_WARNING_TEXT,
    ActiveMockExamOut,
    DomainProgressOut,
    DomainResultOut,
    ErrorResponse,
    MockExamHistoryItem,
    ProgressOut,
    ReviewQueuePreviewItem,
    StudyPlanItemOut,
    StudyPlanOut,
    StudyPlanPeriodOut,
    StudyPlanSummaryOut,
    TopicProgressOut,
    WeakPointOut,
)
from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.progress import GetProgressUseCase
from app.domain.study_plan import PlanItem

router = APIRouter(prefix="/users/{user_id}", tags=["progress"])

UoWFactoryDep = Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)]
ClockDep = Annotated[Clock, Depends(get_clock)]


@router.get(
    "/progress",
    response_model=ProgressOut,
    responses={404: {"model": ErrorResponse}},
)
def get_progress(
    user_id: UserIdPath,
    uow_factory: UoWFactoryDep,
    clock: ClockDep,
) -> ProgressOut:
    """Retorna o progresso agregado do aluno, pontos fracos, prontidão, fila e histórico."""
    data = GetProgressUseCase(uow_factory, clock).execute(user_id)
    return ProgressOut(
        user_id=data.user_id,
        total_answered=data.total_answered,
        overall_accuracy_pct=data.overall_accuracy_pct,
        mock_pass_rate_pct=data.mock_pass_rate_pct,
        days_to_exam=data.days_to_exam,
        exam_date_passed=data.exam_date_passed,
        readiness=data.readiness,
        by_domain=[
            DomainProgressOut(
                domain=d.domain,
                name_pt=d.name_pt,
                answered=d.answered,
                correct=d.correct,
                accuracy_pct=d.accuracy_pct,
            )
            for d in data.by_domain
        ],
        by_topic=[
            TopicProgressOut(
                topic=t.topic,
                domain=t.domain,
                name_pt=t.name_pt,
                answered=t.answered,
                correct=t.correct,
                accuracy_pct=t.accuracy_pct,
                avg_response_time_seconds=t.avg_response_time_seconds,
            )
            for t in data.by_topic
        ],
        weak_points=[
            WeakPointOut(
                kind=wp.kind,
                id=wp.id,
                name_pt=wp.name_pt,
                answered=wp.answered,
                accuracy_pct=wp.accuracy_pct,
            )
            for wp in data.weak_points
        ],
        weak_points_message=data.weak_points_message,
        due_reviews_count=data.due_reviews_count,
        due_reviews_preview=[
            ReviewQueuePreviewItem(
                question_id=item.question_id,
                domain=item.domain,
                topic=item.topic,
                due_at=item.due_at,
            )
            for item in data.due_reviews_preview
        ],
        active_mock_exam=(
            ActiveMockExamOut(
                id=data.active_mock_exam.id,
                kind=data.active_mock_exam.kind,
                domain=data.active_mock_exam.domain,
                started_at=data.active_mock_exam.started_at,
                deadline_at=data.active_mock_exam.deadline_at,
            )
            if data.active_mock_exam is not None
            else None
        ),
        mock_history=[
            MockExamHistoryItem(
                id=item.id,
                kind=item.kind,
                domain=item.domain,
                finished_at=item.finished_at,
                score_pct=item.score_pct,
                estimated_scaled_score=item.estimated_scaled_score,
                estimate_warning=ESTIMATE_WARNING_TEXT if item.kind == "full" else None,
                passed=item.passed,
                repeated_scored_count=item.repeated_scored_count,
                repeated_warning=item.repeated_warning,
                by_domain=[
                    DomainResultOut(
                        domain=dom.domain,
                        name_pt=dom.name_pt,
                        correct=dom.correct,
                        total=dom.total,
                        accuracy_pct=dom.accuracy_pct,
                        band=dom.band,
                        low_sample_warning=dom.low_sample_warning,
                    )
                    for dom in item.by_domain
                ],
            )
            for item in data.mock_history
        ],
        server_time=data.server_time,
        study_plan=StudyPlanOut(
            mode=data.study_plan.mode,
            days_to_exam=data.study_plan.days_to_exam,
            horizon_weeks=data.study_plan.horizon_weeks,
            summary=StudyPlanSummaryOut(**vars(data.study_plan.summary)),
            periods=[
                StudyPlanPeriodOut(
                    kind=period.kind,
                    index=period.index,
                    items=[_plan_item(i) for i in period.items],
                )
                for period in data.study_plan.periods
            ],
            unscheduled=[_plan_item(i) for i in data.study_plan.unscheduled],
            covered=[_plan_item(i) for i in data.study_plan.covered],
            notice=data.study_plan.notice,
        ),
    )


def _plan_item(item: PlanItem) -> StudyPlanItemOut:
    return StudyPlanItemOut(
        topic=item.topic,
        domain=item.domain,
        name_pt=item.name_pt,
        status=item.status,
        reason=item.reason,
        answered=item.answered,
        accuracy_pct=item.accuracy_pct,
    )
