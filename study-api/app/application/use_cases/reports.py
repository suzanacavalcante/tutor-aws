"""Caso de uso de reporte de questão pelo aluno (RF-35, INV-75, D-61, AM-35, AM-36, #86).

Regras de aceite (INV-75):
- O reporte nunca altera a questão, tentativas nem `ReviewState`.
- Categoria fechada (`wrong_key`, `ambiguous`, `outdated_source`, `other`), sem texto livre.
- Só aceita questão servida ao aluno no estudo avulso (`D-26`) ou com tentativa dele.
- Questão pertencente a simulado em andamento do aluno é recusada com `422` até a submissão.
- No máximo um reporte por `(user_id, question_id)`; repetido retorna `409`.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from app.application.ports import Clock, UnitOfWork
from app.domain.entities import QuestionReport, ReportCategory
from app.domain.errors import ConflictError, NotFoundError, ValidationError


class ReportQuestionUseCase:
    """Registra um reporte de questão em `question_reports` sem alterar outros agregados."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        user_id: str,
        *,
        question_id: str,
        category: ReportCategory,
    ) -> QuestionReport:
        now = self._clock.now()
        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")
            if uow.questions.get_by_id(question_id) is None:
                raise NotFoundError(f"Questão não encontrada: {question_id}")

            # INV-75: questão de simulado em andamento só pode ser reportada após submissão (422)
            in_progress_mocks = uow.mock_exams.list_in_progress_by_user(user_id)
            for exam in in_progress_mocks:
                if any(item.question_id == question_id for item in exam.items):
                    raise ValidationError(
                        "Questão pertence a um simulado em andamento; "
                        "aguarde a submissão para reportar."
                    )

            # INV-75: só questão servida no estudo avulso (D-26) ou com tentativa do aluno
            served = uow.served_questions.get(user_id, question_id)
            has_attempt = any(
                att.question_id == question_id for att in uow.attempts.list_by_user(user_id)
            )
            if served is None and not has_attempt:
                raise ValidationError(
                    "Só é possível reportar uma questão já servida ou respondida pelo aluno."
                )

            # INV-75: no máximo um reporte por aluno e questão (409)
            if uow.question_reports.exists(user_id, question_id):
                raise ConflictError("Você já reportou esta questão.")

            report = QuestionReport(
                id=str(uuid4()),
                user_id=user_id,
                question_id=question_id,
                category=category,
                reported_at=now,
            )
            saved = uow.question_reports.create(report)
            uow.commit()
            return saved
