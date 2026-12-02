"""Router HTTP de questões, respostas e fila de revisão (issue #20; RF-04, RF-06, RF-07, RF-08)."""

from collections.abc import Callable

from fastapi import APIRouter, Depends

from app.api.dependencies import UserIdPath, get_clock, get_uow_factory
from app.api.schemas import (
    AnswerRequest,
    AnswerResult,
    NextQuestionsRequest,
    QuestionPublic,
    ReviewQueueItem,
    ReviewQueueOut,
)
from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.next_questions import NextQuestionsUseCase
from app.application.use_cases.review_queue import GetReviewQueueUseCase
from app.application.use_cases.submit_answer import SubmitAnswerUseCase
from app.domain.entities import Question

router = APIRouter(prefix="/users/{user_id}", tags=["study"])


def to_question_public(question: Question) -> QuestionPublic:
    """Projeta `Question` em `QuestionPublic` sem campos proibidos (INV-10)."""
    return QuestionPublic(
        id=question.id,
        domain=question.domain,
        topic=question.topic,
        difficulty=question.difficulty,
        text=question.text,
        options=dict(question.options),
        multi_select=question.multi_select,
        services=list(question.services),
    )


@router.post("/questions/next", response_model=list[QuestionPublic])
def next_questions(
    user_id: UserIdPath,
    payload: NextQuestionsRequest,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> list[QuestionPublic]:
    """Entrega até `n` questões públicas sem gabarito e registra questão servida (D-26)."""
    picked = NextQuestionsUseCase(uow_factory, clock).execute(
        user_id,
        n=payload.n,
        domain=payload.domain,
        topic=payload.topic,
    )
    return [to_question_public(q) for q in picked]


@router.post("/answers", response_model=AnswerResult)
def submit_answer(
    user_id: UserIdPath,
    payload: AnswerRequest,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> AnswerResult:
    """Corrige resposta avulsa via `grade`, grava tentativa e Leitner em transação única."""
    feedback = SubmitAnswerUseCase(uow_factory, clock).execute(
        user_id,
        question_id=payload.question_id,
        selected=payload.selected,
    )
    return AnswerResult(
        correct=feedback.correct,
        correct_keys=list(feedback.correct_keys),
        explanation=feedback.explanation,
        why_wrong=feedback.why_wrong,
        source_ref=feedback.source_ref,
    )


@router.get("/review-queue", response_model=ReviewQueueOut)
def review_queue(
    user_id: UserIdPath,
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
    clock: Clock = Depends(get_clock),  # noqa: B008
) -> ReviewQueueOut:
    """Lista questões ativas com revisão vencida sem campos proibidos (INV-10)."""
    entries = GetReviewQueueUseCase(uow_factory, clock).execute(user_id)
    items = [
        ReviewQueueItem(
            question=to_question_public(entry.question),
            box=entry.box,
            due_at=entry.due_at,
        )
        for entry in entries
    ]
    return ReviewQueueOut(total_due=len(items), items=items)
