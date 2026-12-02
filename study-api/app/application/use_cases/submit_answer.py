"""Caso de uso `SubmitAnswerUseCase` (RF-06, RF-07, RF-08, RF-28, RNF-06, ADR-0013 A3).

Executa em transação única (INV-15): valida guarda A3 (INV-63) e trava de simulado (INV-17),
corrige via `grade` (INV-14), fecha `ServedQuestion` medindo o tempo (INV-66), grava `Attempt`
e atualiza `ReviewState` (INV-23).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from uuid import uuid4

from app.application.ports import Clock, UnitOfWork
from app.application.use_cases.mock_exams import release_expired_mock_exams
from app.domain.entities import Attempt, ReviewState
from app.domain.errors import ConflictError, NotFoundError
from app.domain.rules import grade, next_due, update_leitner


@dataclass(frozen=True)
class AnswerFeedback:
    """Resultado liberado somente após o registro da resposta (INV-11)."""

    correct: bool
    correct_keys: tuple[str, ...]
    explanation: str
    why_wrong: dict[str, str]
    source_ref: str


class SubmitAnswerUseCase:
    """Corrige e registra uma resposta avulsa de forma atômica."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        user_id: str,
        *,
        question_id: str,
        selected: Sequence[str],
    ) -> AnswerFeedback:
        now = self._clock.now()

        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            question = uow.questions.get_by_id(question_id)
            if question is None:
                raise NotFoundError(f"Questão não encontrada: {question_id}")

            # INV-17 / D-08: questão em simulado em andamento não pode ser respondida avulsa
            # D-50: simulado vencido é abandonado aqui e libera o estudo avulso
            in_progress_mocks = release_expired_mock_exams(uow, user_id, now)
            if any(question_id in exam.question_ids for exam in in_progress_mocks):
                raise ConflictError(
                    "Esta questão pertence a um simulado em andamento e não pode ser "
                    "respondida pelo estudo avulso (INV-17)."
                )

            # INV-63 / D-26 / Guarda A3 (ADR-0013): só aceita questão servida e aberta
            served = uow.served_questions.get(user_id, question_id)
            if served is None or not served.is_open:
                raise ConflictError(
                    "Questão não foi servida a este aluno ou já foi respondida (INV-63)."
                )

            # INV-12, INV-13, INV-14: correção determinística pura
            is_correct = grade(question, selected)

            # Fecha registro servido e mede tempo exato (INV-66)
            closed = uow.served_questions.mark_answered(user_id, question_id, now)

            attempt = Attempt(
                id=str(uuid4()),
                user_id=user_id,
                question_id=question_id,
                selected=tuple(k.strip() for k in selected),
                correct=is_correct,
                answered_at=now,
                mock_exam_id=None,
                scored=True,
                response_time_seconds=closed.response_time_seconds,
            )
            uow.attempts.add(attempt)

            # INV-23 / D-04: primeira resposta parte de CAIXA_INICIAL (1)
            existing_review = uow.review_states.get(user_id, question_id)
            new_box = update_leitner(
                existing_review.box if existing_review is not None else None,
                is_correct,
            )
            due_at = next_due(new_box, now)
            uow.review_states.upsert(
                ReviewState(
                    user_id=user_id,
                    question_id=question_id,
                    box=new_box,
                    due_at=due_at,
                )
            )

            uow.commit()

        return AnswerFeedback(
            correct=is_correct,
            correct_keys=question.correct_keys,
            explanation=question.explanation,
            why_wrong=dict(question.why_wrong),
            source_ref=question.source_ref,
        )
