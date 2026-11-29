"""Adaptadores de repositório em SQLAlchemy 2 com mapeamento ORM <-> domínio (issue #13)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

<<<<<<< HEAD
from sqlalchemy import case, func, select
=======
from sqlalchemy import CursorResult, Update, select, update
>>>>>>> issue-21-mock-exam-endpoints
from sqlalchemy.orm import Session, selectinload

from app.application.ports import (
    AttemptTotals,
    DueReviewPreviewRow,
    FinishedMockExamRow,
    TopicAggregate,
)
from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamFinishMode,
    MockExamItem,
    MockExamKind,
    MockExamStatus,
    MockExamSubmitMode,
    Question,
    QuestionDifficulty,
    ReviewState,
    ServedQuestion,
    User,
    UserLevel,
)
from app.domain.errors import ConflictError, NotFoundError
from app.domain.exam_spec import DomainId, TopicId
from app.infrastructure.models import (
    AttemptORM,
    MockExamItemORM,
    MockExamORM,
    QuestionORM,
    ReviewStateORM,
    ServedQuestionORM,
    UserORM,
)

# --- Mapeamentos explícitos ORM <-> Domínio -------------------------------------------


def _to_user(row: UserORM) -> User:
    return User(
        id=row.id,
        name=row.name,
        level=cast(UserLevel, row.level),
        exam_date=row.exam_date,
    )


def _to_question(row: QuestionORM) -> Question:
    return Question(
        id=row.id,
        domain=cast(DomainId, row.domain),
        topic=cast(TopicId, row.topic),
        difficulty=cast(QuestionDifficulty, row.difficulty),
        text=row.text,
        options=dict(row.options),
        correct_keys=tuple(row.correct_keys),
        multi_select=row.multi_select,
        explanation=row.explanation,
        why_wrong=dict(row.why_wrong),
        services=tuple(row.services),
        source_ref=row.source_ref,
        is_active=row.is_active,
    )


def _to_attempt(row: AttemptORM) -> Attempt:
    return Attempt(
        id=row.id,
        user_id=row.user_id,
        question_id=row.question_id,
        selected=tuple(row.selected),
        correct=row.correct,
        answered_at=row.answered_at,
        mock_exam_id=row.mock_exam_id,
        scored=row.scored,
        response_time_seconds=row.response_time_seconds,
    )


def _to_review_state(row: ReviewStateORM) -> ReviewState:
    return ReviewState(
        user_id=row.user_id,
        question_id=row.question_id,
        box=row.box,
        due_at=row.due_at,
    )


def _to_mock_exam(row: MockExamORM) -> MockExam:
    items = tuple(
        MockExamItem(position=item.position, question_id=item.question_id, scored=item.scored)
        for item in sorted(row.items, key=lambda i: i.position)
    )
    return MockExam(
        id=row.id,
        user_id=row.user_id,
        kind=cast(MockExamKind, row.kind),
        items=items,
        started_at=row.started_at,
        domain=cast(DomainId, row.domain) if row.domain is not None else None,
        status=cast(MockExamStatus, row.status),
        deadline_at=row.deadline_at,
        finish_mode=cast(MockExamFinishMode, row.finish_mode) if row.finish_mode else None,
        finished_at=row.finished_at,
        score_pct=row.score_pct,
        estimated_scaled_score=row.estimated_scaled_score,
        repeated_scored_count=row.repeated_scored_count,
    )


def _to_served_question(row: ServedQuestionORM) -> ServedQuestion:
    return ServedQuestion(
        user_id=row.user_id,
        question_id=row.question_id,
        served_at=row.served_at,
        answered_at=row.answered_at,
    )


def _conditional_update(session: Session, stmt: Update) -> int:
    """Executa um UPDATE condicional e devolve quantas linhas mudaram.

    `synchronize_session=False` evita que o SQLAlchemy troque o UPDATE por um
    `UPDATE ... RETURNING` (estratégia "fetch"), cujo `rowcount` não é confiável no
    SQLite; quem chama recarrega a linha (`populate_existing`) depois do UPDATE.
    """
    result = session.execute(stmt.execution_options(synchronize_session=False))
    return cast(CursorResult[Any], result).rowcount


# --- Repositórios ---------------------------------------------------------------------


class SQLAlchemyUserRepository:
    """Repositório de AG-01 Aluno."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, user: User) -> User:
        row = UserORM(id=user.id, name=user.name, level=user.level, exam_date=user.exam_date)
        self._session.add(row)
        self._session.flush()
        return _to_user(row)

    def get_by_id(self, user_id: str) -> User | None:
        row = self._session.get(UserORM, user_id)
        return _to_user(row) if row is not None else None

    def update(self, user: User) -> User:
        row = self._session.get(UserORM, user.id)
        if row is None:
            raise NotFoundError(f"Aluno não encontrado: {user.id}")
        row.name = user.name
        row.level = user.level
        row.exam_date = user.exam_date
        self._session.flush()
        return _to_user(row)


class SQLAlchemyQuestionRepository:
    """Repositório de AG-02 Questão."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, question: Question) -> Question:
        row = self._session.get(QuestionORM, question.id)
        if row is None:
            row = QuestionORM(
                id=question.id,
                domain=question.domain,
                topic=question.topic,
                difficulty=question.difficulty,
                text=question.text,
                options=dict(question.options),
                correct_keys=list(question.correct_keys),
                multi_select=question.multi_select,
                explanation=question.explanation,
                why_wrong=dict(question.why_wrong),
                services=list(question.services),
                source_ref=question.source_ref,
                is_active=question.is_active,
            )
            self._session.add(row)
        else:
            row.domain = question.domain
            row.topic = question.topic
            row.difficulty = question.difficulty
            row.text = question.text
            row.options = dict(question.options)
            row.correct_keys = list(question.correct_keys)
            row.multi_select = question.multi_select
            row.explanation = question.explanation
            row.why_wrong = dict(question.why_wrong)
            row.services = list(question.services)
            row.source_ref = question.source_ref
            row.is_active = question.is_active
        self._session.flush()
        return _to_question(row)

    def get_by_id(self, question_id: str) -> Question | None:
        row = self._session.get(QuestionORM, question_id)
        return _to_question(row) if row is not None else None

    def list_active(
        self,
        *,
        domain: DomainId | None = None,
        topic: TopicId | None = None,
    ) -> list[Question]:
        stmt = select(QuestionORM).where(QuestionORM.is_active.is_(True))
        if domain is not None:
            stmt = stmt.where(QuestionORM.domain == domain)
        if topic is not None:
            stmt = stmt.where(QuestionORM.topic == topic)
        stmt = stmt.order_by(QuestionORM.id)
        return [_to_question(row) for row in self._session.scalars(stmt).all()]

    def deactivate(self, question_id: str) -> None:
        row = self._session.get(QuestionORM, question_id)
        if row is None:
            raise NotFoundError(f"Questão não encontrada: {question_id}")
        row.is_active = False
        self._session.flush()


class SQLAlchemyAttemptRepository:
    """Repositório append-only de AG-03 Tentativa (INV-16: sem update nem delete)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, attempt: Attempt) -> Attempt:
        row = AttemptORM(
            id=attempt.id,
            user_id=attempt.user_id,
            question_id=attempt.question_id,
            selected=list(attempt.selected),
            correct=attempt.correct,
            answered_at=attempt.answered_at,
            mock_exam_id=attempt.mock_exam_id,
            scored=attempt.scored,
            response_time_seconds=attempt.response_time_seconds,
        )
        self._session.add(row)
        self._session.flush()
        return _to_attempt(row)

    def add_many(self, attempts: list[Attempt]) -> list[Attempt]:
        rows = [
            AttemptORM(
                id=a.id,
                user_id=a.user_id,
                question_id=a.question_id,
                selected=list(a.selected),
                correct=a.correct,
                answered_at=a.answered_at,
                mock_exam_id=a.mock_exam_id,
                scored=a.scored,
                response_time_seconds=a.response_time_seconds,
            )
            for a in attempts
        ]
        self._session.add_all(rows)
        self._session.flush()
        return [_to_attempt(row) for row in rows]

    def list_by_user(self, user_id: str) -> list[Attempt]:
        stmt = (
            select(AttemptORM)
            .where(AttemptORM.user_id == user_id)
            .order_by(AttemptORM.answered_at.asc(), AttemptORM.id.asc())
        )
        return [_to_attempt(row) for row in self._session.scalars(stmt).all()]

    def list_by_mock_exam(self, mock_exam_id: str) -> list[Attempt]:
        stmt = (
            select(AttemptORM)
            .where(AttemptORM.mock_exam_id == mock_exam_id)
            .order_by(AttemptORM.answered_at.asc(), AttemptORM.id.asc())
        )
        return [_to_attempt(row) for row in self._session.scalars(stmt).all()]


class SQLAlchemyReviewStateRepository:
    """Repositório de AG-04 Estado de revisão."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, user_id: str, question_id: str) -> ReviewState | None:
        stmt = select(ReviewStateORM).where(
            ReviewStateORM.user_id == user_id,
            ReviewStateORM.question_id == question_id,
        )
        row = self._session.scalar(stmt)
        return _to_review_state(row) if row is not None else None

    def upsert(self, state: ReviewState) -> ReviewState:
        stmt = select(ReviewStateORM).where(
            ReviewStateORM.user_id == state.user_id,
            ReviewStateORM.question_id == state.question_id,
        )
        row = self._session.scalar(stmt)
        if row is None:
            row = ReviewStateORM(
                user_id=state.user_id,
                question_id=state.question_id,
                box=state.box,
                due_at=state.due_at,
            )
            self._session.add(row)
        else:
            row.box = state.box
            row.due_at = state.due_at
        self._session.flush()
        return _to_review_state(row)

    def list_due(self, user_id: str, now: datetime) -> list[ReviewState]:
        stmt = (
            select(ReviewStateORM)
            .where(
                ReviewStateORM.user_id == user_id,
                ReviewStateORM.due_at <= now,
            )
            .order_by(ReviewStateORM.due_at.asc(), ReviewStateORM.question_id.asc())
        )
        return [_to_review_state(row) for row in self._session.scalars(stmt).all()]

    def list_by_user(self, user_id: str) -> list[ReviewState]:
        stmt = (
            select(ReviewStateORM)
            .where(ReviewStateORM.user_id == user_id)
            .order_by(ReviewStateORM.due_at.asc(), ReviewStateORM.question_id.asc())
        )
        return [_to_review_state(row) for row in self._session.scalars(stmt).all()]


class SQLAlchemyMockExamRepository:
    """Repositório de AG-05 Simulado.

    Os itens e o marcador `scored` são gravados somente em `create` e não podem ser
    alterados depois (INV-68).
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, mock_exam: MockExam) -> MockExam:
        row = MockExamORM(
            id=mock_exam.id,
            user_id=mock_exam.user_id,
            kind=mock_exam.kind,
            domain=mock_exam.domain,
            status=mock_exam.status,
            started_at=mock_exam.started_at,
            deadline_at=mock_exam.deadline_at,
            finish_mode=mock_exam.finish_mode,
            finished_at=mock_exam.finished_at,
            score_pct=mock_exam.score_pct,
            estimated_scaled_score=mock_exam.estimated_scaled_score,
            repeated_scored_count=mock_exam.repeated_scored_count,
            items=[
                MockExamItemORM(
                    position=item.position,
                    question_id=item.question_id,
                    scored=item.scored,
                )
                for item in mock_exam.items
            ],
        )
        self._session.add(row)
        self._session.flush()
        return _to_mock_exam(row)

    def get_by_id(self, mock_exam_id: str) -> MockExam | None:
        stmt = (
            select(MockExamORM)
            .options(selectinload(MockExamORM.items))
            .where(MockExamORM.id == mock_exam_id)
        )
        row = self._session.scalar(stmt)
        return _to_mock_exam(row) if row is not None else None

    def list_by_user(self, user_id: str) -> list[MockExam]:
        stmt = (
            select(MockExamORM)
            .options(selectinload(MockExamORM.items))
            .where(MockExamORM.user_id == user_id)
            .order_by(MockExamORM.started_at.desc(), MockExamORM.id.desc())
        )
        return [_to_mock_exam(row) for row in self._session.scalars(stmt).all()]

    def list_in_progress_by_user(self, user_id: str) -> list[MockExam]:
        stmt = (
            select(MockExamORM)
            .options(selectinload(MockExamORM.items))
            .where(
                MockExamORM.user_id == user_id,
                MockExamORM.status == "in_progress",
            )
            .order_by(MockExamORM.started_at.desc())
        )
        return [_to_mock_exam(row) for row in self._session.scalars(stmt).all()]

    def finish(
        self,
        mock_exam_id: str,
        *,
        finish_mode: MockExamSubmitMode,
        finished_at: datetime,
        score_pct: float,
        estimated_scaled_score: int | None,
        repeated_scored_count: int | None,
    ) -> MockExam:
        finished = self._load(mock_exam_id).finish(
            finish_mode=finish_mode,
            finished_at=finished_at,
            score_pct=score_pct,
            estimated_scaled_score=estimated_scaled_score,
            repeated_scored_count=repeated_scored_count,
        )
        self._persist_transition(finished)
        return finished

    def mark_abandoned(self, mock_exam_id: str, *, finished_at: datetime) -> MockExam:
        abandoned = self._load(mock_exam_id).abandon(finished_at=finished_at)
        self._persist_transition(abandoned)
        return abandoned

    def _load(self, mock_exam_id: str) -> MockExam:
        exam = self.get_by_id(mock_exam_id)
        if exam is None:
            raise NotFoundError(f"Simulado não encontrado: {mock_exam_id}")
        return exam

    def _persist_transition(self, exam: MockExam) -> None:
        # A transição é decidida pelo agregado, mas duas requisições concorrentes podem ter
        # lido o simulado ainda em andamento. O UPDATE condicional garante que só uma
        # transição vence (INV-61); a outra encontra rowcount 0 e vira conflito.
        stmt = (
            update(MockExamORM)
            .where(MockExamORM.id == exam.id, MockExamORM.status == "in_progress")
            .values(
                status=exam.status,
                finish_mode=exam.finish_mode,
                finished_at=exam.finished_at,
                score_pct=exam.score_pct,
                estimated_scaled_score=exam.estimated_scaled_score,
                repeated_scored_count=exam.repeated_scored_count,
            )
        )
        if _conditional_update(self._session, stmt) == 0:
            raise ConflictError(f"Simulado {exam.id} não está em andamento.")
        self._session.get(MockExamORM, exam.id, populate_existing=True)


class SQLAlchemyServedQuestionRepository:
    """Repositório do registro de questão servida no estudo avulso (D-26, INV-63)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def serve(self, user_id: str, question_id: str, served_at: datetime) -> ServedQuestion:
        stmt = select(ServedQuestionORM).where(
            ServedQuestionORM.user_id == user_id,
            ServedQuestionORM.question_id == question_id,
        )
        row = self._session.scalar(stmt)
        if row is None:
            row = ServedQuestionORM(
                user_id=user_id,
                question_id=question_id,
                served_at=served_at,
                answered_at=None,
            )
            self._session.add(row)
        else:
            row.served_at = served_at
            row.answered_at = None
        self._session.flush()
        return _to_served_question(row)

    def get(self, user_id: str, question_id: str) -> ServedQuestion | None:
        stmt = select(ServedQuestionORM).where(
            ServedQuestionORM.user_id == user_id,
            ServedQuestionORM.question_id == question_id,
        )
        row = self._session.scalar(stmt)
        return _to_served_question(row) if row is not None else None

    def mark_answered(
        self,
        user_id: str,
        question_id: str,
        answered_at: datetime,
    ) -> ServedQuestion:
        # UPDATE condicional em vez de ler e depois gravar: duas respostas concorrentes à
        # mesma entrega não podem fechar o registro duas vezes (INV-63).
        stmt = (
            update(ServedQuestionORM)
            .where(
                ServedQuestionORM.user_id == user_id,
                ServedQuestionORM.question_id == question_id,
                ServedQuestionORM.answered_at.is_(None),
            )
            .values(answered_at=answered_at)
        )
        if _conditional_update(self._session, stmt) == 0:
            raise ConflictError(
                "Questão não foi servida a este aluno ou já foi respondida (INV-63)."
            )
        row = self._session.scalar(
            select(ServedQuestionORM)
            .where(
                ServedQuestionORM.user_id == user_id,
                ServedQuestionORM.question_id == question_id,
            )
            .execution_options(populate_existing=True)
        )
        if row is None:  # pragma: no cover - a linha acabou de ser atualizada
            raise ConflictError("Registro de questão servida não encontrado (INV-63).")
        return _to_served_question(row)


class SQLAlchemyProgressQueryRepository:
    """Consultas agregadas em SQL para `GET /users/{id}/progress` (sem N+1, issue #22)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_attempt_totals(self, user_id: str) -> AttemptTotals:
        stmt = select(
            func.count(AttemptORM.id),
            func.coalesce(func.sum(case((AttemptORM.scored.is_(True), 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        ((AttemptORM.scored.is_(True)) & (AttemptORM.correct.is_(True)), 1),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(AttemptORM.user_id == user_id)
        row = self._session.execute(stmt).one()
        return AttemptTotals(
            total_answered=int(row[0] or 0),
            scored_answered=int(row[1] or 0),
            scored_correct=int(row[2] or 0),
        )

    def get_scored_domain_stats(self, user_id: str) -> dict[DomainId, tuple[int, int]]:
        stmt = (
            select(
                QuestionORM.domain,
                func.count(AttemptORM.id),
                func.coalesce(func.sum(case((AttemptORM.correct.is_(True), 1), else_=0)), 0),
            )
            .join(QuestionORM, QuestionORM.id == AttemptORM.question_id)
            .where(AttemptORM.user_id == user_id, AttemptORM.scored.is_(True))
            .group_by(QuestionORM.domain)
        )
        rows = self._session.execute(stmt).all()
        return {cast(DomainId, row[0]): (int(row[1]), int(row[2])) for row in rows}

    def get_topic_stats(self, user_id: str) -> dict[TopicId, TopicAggregate]:
        standalone_time = case(
            (AttemptORM.mock_exam_id.is_(None), AttemptORM.response_time_seconds),
            else_=None,
        )
        stmt = (
            select(
                QuestionORM.topic,
                func.count(AttemptORM.id),
                func.coalesce(func.sum(case((AttemptORM.correct.is_(True), 1), else_=0)), 0),
                func.avg(standalone_time),
            )
            .join(QuestionORM, QuestionORM.id == AttemptORM.question_id)
            .where(AttemptORM.user_id == user_id)
            .group_by(QuestionORM.topic)
        )
        rows = self._session.execute(stmt).all()
        return {
            cast(TopicId, row[0]): TopicAggregate(
                answered=int(row[1]),
                correct=int(row[2]),
                avg_response_time_seconds=round(float(row[3]), 2) if row[3] is not None else None,
            )
            for row in rows
        }

    def get_due_reviews_summary(
        self,
        user_id: str,
        now: datetime,
        *,
        preview_limit: int = 5,
    ) -> tuple[int, list[DueReviewPreviewRow]]:
        base_filter = (
            ReviewStateORM.user_id == user_id,
            ReviewStateORM.due_at <= now,
            QuestionORM.is_active.is_(True),
        )
        count_stmt = (
            select(func.count(ReviewStateORM.id))
            .join(QuestionORM, QuestionORM.id == ReviewStateORM.question_id)
            .where(*base_filter)
        )
        total_due = int(self._session.scalar(count_stmt) or 0)
        if total_due == 0:
            return 0, []

        preview_stmt = (
            select(
                ReviewStateORM.question_id,
                QuestionORM.domain,
                QuestionORM.topic,
                ReviewStateORM.due_at,
            )
            .join(QuestionORM, QuestionORM.id == ReviewStateORM.question_id)
            .where(*base_filter)
            .order_by(ReviewStateORM.due_at.asc(), ReviewStateORM.question_id.asc())
            .limit(preview_limit)
        )
        rows = self._session.execute(preview_stmt).all()
        preview = [
            DueReviewPreviewRow(
                question_id=row[0],
                domain=cast(DomainId, row[1]),
                topic=cast(TopicId, row[2]),
                due_at=row[3],
            )
            for row in rows
        ]
        return total_due, preview

    def get_full_mock_pass_stats(
        self,
        user_id: str,
        *,
        passing_score: int,
    ) -> tuple[int, int]:
        stmt = select(
            func.count(MockExamORM.id),
            func.coalesce(
                func.sum(
                    case(
                        (MockExamORM.estimated_scaled_score >= passing_score, 1),
                        else_=0,
                    )
                ),
                0,
            ),
        ).where(
            MockExamORM.user_id == user_id,
            MockExamORM.kind == "full",
            MockExamORM.status == "finished",
        )
        row = self._session.execute(stmt).one()
        return int(row[0] or 0), int(row[1] or 0)

    def list_recent_finished_mock_exams(
        self,
        user_id: str,
        *,
        limit: int = 10,
    ) -> list[FinishedMockExamRow]:
        stmt = (
            select(
                MockExamORM.id,
                MockExamORM.kind,
                MockExamORM.domain,
                MockExamORM.finished_at,
                MockExamORM.score_pct,
                MockExamORM.estimated_scaled_score,
                MockExamORM.repeated_scored_count,
            )
            .where(
                MockExamORM.user_id == user_id,
                MockExamORM.status == "finished",
                MockExamORM.finished_at.is_not(None),
                MockExamORM.score_pct.is_not(None),
            )
            .order_by(MockExamORM.finished_at.desc(), MockExamORM.id.desc())
            .limit(limit)
        )
        rows = self._session.execute(stmt).all()
        return [
            FinishedMockExamRow(
                id=row[0],
                kind=cast(MockExamKind, row[1]),
                domain=cast(DomainId, row[2]) if row[2] is not None else None,
                finished_at=row[3],
                score_pct=float(row[4]),
                estimated_scaled_score=int(row[5]) if row[5] is not None else None,
                repeated_scored_count=int(row[6]) if row[6] is not None else None,
            )
            for row in rows
        ]

    def get_scored_domain_stats_by_mock_exams(
        self,
        mock_exam_ids: Sequence[str],
    ) -> dict[str, dict[DomainId, tuple[int, int]]]:
        if not mock_exam_ids:
            return {}
        stmt = (
            select(
                AttemptORM.mock_exam_id,
                QuestionORM.domain,
                func.count(AttemptORM.id),
                func.coalesce(func.sum(case((AttemptORM.correct.is_(True), 1), else_=0)), 0),
            )
            .join(QuestionORM, QuestionORM.id == AttemptORM.question_id)
            .where(
                AttemptORM.mock_exam_id.in_(list(mock_exam_ids)),
                AttemptORM.scored.is_(True),
            )
            .group_by(AttemptORM.mock_exam_id, QuestionORM.domain)
        )
        rows = self._session.execute(stmt).all()
        result: dict[str, dict[DomainId, tuple[int, int]]] = {}
        for row in rows:
            exam_id = str(row[0])
            dom = cast(DomainId, row[1])
            result.setdefault(exam_id, {})[dom] = (int(row[2]), int(row[3]))
        return result
