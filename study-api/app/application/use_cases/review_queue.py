"""Caso de uso `GetReviewQueueUseCase` (RF-08, INV-10, INV-64)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.application.ports import Clock, UnitOfWork
from app.domain.entities import Question
from app.domain.errors import NotFoundError


@dataclass(frozen=True)
class DueReviewEntry:
    """Questão vencida na fila de revisão (convertida para `QuestionPublic` na borda HTTP)."""

    question: Question
    box: int
    due_at: datetime


class GetReviewQueueUseCase:
    """Lista as questões ativas com revisão vencida (`due_at <= now`) do aluno."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, user_id: str) -> list[DueReviewEntry]:
        now = self._clock.now()
        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            due_states = uow.review_states.list_due(user_id, now)
            entries: list[DueReviewEntry] = []
            for state in due_states:
                q = uow.questions.get_by_id(state.question_id)
                if q is not None and q.is_active:
                    entries.append(DueReviewEntry(question=q, box=state.box, due_at=state.due_at))
            return entries
