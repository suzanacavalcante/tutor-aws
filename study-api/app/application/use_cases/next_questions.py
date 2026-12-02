"""Caso de uso `NextQuestionsUseCase` (RF-04, RF-05, D-03, D-08, D-26, INV-35, INV-36)."""

from collections.abc import Callable

from app.application.ports import Clock, UnitOfWork
from app.application.retry import run_with_retry
from app.application.use_cases.mock_exams import release_expired_mock_exams
from app.domain.entities import Question
from app.domain.errors import NotFoundError
from app.domain.exam_spec import DomainId, TopicId
from app.domain.rules import pick_next_questions, summarize_scored_attempts


class NextQuestionsUseCase:
    """Seleciona até `n` questões públicas e registra/renova `ServedQuestion` (D-26)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        user_id: str,
        *,
        n: int = 1,
        domain: DomainId | None = None,
        topic: TopicId | None = None,
        seed: int | None = None,
    ) -> list[Question]:
        return run_with_retry(
            lambda: self._execute_once(user_id, n=n, domain=domain, topic=topic, seed=seed)
        )

    def _execute_once(
        self,
        user_id: str,
        *,
        n: int,
        domain: DomainId | None,
        topic: TopicId | None,
        seed: int | None,
    ) -> list[Question]:
        now = self._clock.now()
        effective_seed = int(now.timestamp() * 1_000_000) if seed is None else seed

        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            questions = uow.questions.list_active()
            attempts = uow.attempts.list_by_user(user_id)
            review_states = uow.review_states.list_by_user(user_id)
            # D-50: simulado vencido é abandonado aqui e libera o estudo avulso (INV-17)
            in_progress_mocks = release_expired_mock_exams(uow, user_id, now)

            in_progress_qids = {qid for exam in in_progress_mocks for qid in exam.question_ids}
            last_question_id = attempts[-1].question_id if attempts else None
            summary = summarize_scored_attempts(attempts, questions)

            picked = pick_next_questions(
                questions=questions,
                attempts_summary=summary,
                review_states=review_states,
                n=n,
                now=now,
                seed=effective_seed,
                domain=domain,
                topic=topic,
                last_question_id=last_question_id,
                in_progress_mock_question_ids=in_progress_qids,
            )

            uow.served_questions.serve_many(user_id, [q.id for q in picked], now)

            uow.commit()
            return picked
