"""Rota HTTP de reporte de questão pelo aluno (`POST /users/{id}/question-reports`, RF-35, #86)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.dependencies import UserIdPath, get_clock, get_uow_factory
from app.api.schemas import QuestionReportIn, QuestionReportOut
from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.reports import ReportQuestionUseCase

router = APIRouter(tags=["reports"])

REPORT_CONFIRMATION_MESSAGE = "Reporte registrado para revisão humana. A questão não foi alterada."


@router.post(
    "/users/{user_id}/question-reports",
    response_model=QuestionReportOut,
    status_code=status.HTTP_201_CREATED,
)
def report_question(
    user_id: UserIdPath,
    payload: QuestionReportIn,
    uow_factory: Annotated[Callable[[], UnitOfWork], Depends(get_uow_factory)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> QuestionReportOut:
    """Registra um reporte de questão sem alterar a questão, tentativas nem revisão (INV-75)."""
    saved = ReportQuestionUseCase(uow_factory, clock).execute(
        user_id,
        question_id=payload.question_id,
        category=payload.category,
    )
    return QuestionReportOut(
        id=saved.id,
        question_id=saved.question_id,
        category=saved.category,
        reported_at=saved.reported_at,
        message=REPORT_CONFIRMATION_MESSAGE,
    )
