"""Modelos ORM SQLAlchemy 2 da study-api (issue #13).

Compatíveis com SQLite (testes) e PostgreSQL (produção) sem alteração de código.
Os modelos ficam isolados em `infrastructure` e nunca vazam para `domain`.
"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.db import Base


class UTCDateTime(TypeDecorator[datetime]):
    """Armazena datetimes em UTC e devolve sempre timezone-aware (SQLite e Postgres)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class UserORM(Base):
    """Tabela `users` (AG-01 Aluno)."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("level IN ('iniciante', 'intermediario')", name="ck_users_level"),
        CheckConstraint("length(name) >= 1 AND length(name) <= 50", name="ck_users_name_length"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class QuestionORM(Base):
    """Tabela `questions` (AG-02 Questão). Campos proibidos existem somente aqui."""

    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint(
            "difficulty IN ('easy', 'medium', 'hard')",
            name="ck_questions_difficulty",
        ),
        Index("ix_questions_domain_active", "domain", "is_active"),
        Index("ix_questions_topic_active", "topic", "is_active"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    domain: Mapped[str] = mapped_column(String(64), nullable=False)
    topic: Mapped[str] = mapped_column(String(64), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    correct_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    multi_select: Mapped[bool] = mapped_column(Boolean, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    why_wrong: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    services: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    source_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


UQ_FULL_IN_PROGRESS = "uq_mock_exams_user_full_in_progress"


class MockExamORM(Base):
    """Tabela `mock_exams` (AG-05 Simulado)."""

    __tablename__ = "mock_exams"
    __table_args__ = (
        CheckConstraint("kind IN ('full', 'domain')", name="ck_mock_exams_kind"),
        CheckConstraint(
            "status IN ('in_progress', 'finished', 'abandoned')",
            name="ck_mock_exams_status",
        ),
        CheckConstraint(
            "finish_mode IS NULL OR finish_mode IN ('manual', 'automatic', 'abandoned')",
            name="ck_mock_exams_finish_mode",
        ),
        Index("ix_mock_exams_user_status", "user_id", "status"),
        # INV-54: no máximo um simulado COMPLETO em andamento por aluno. É o banco que garante,
        # porque duas criações simultâneas passam juntas pela checagem em código. O de domínio
        # fica de fora do índice: o aluno pode ter vários em andamento.
        Index(
            UQ_FULL_IN_PROGRESS,
            "user_id",
            unique=True,
            postgresql_where=text("kind = 'full' AND status = 'in_progress'"),
            sqlite_where=text("kind = 'full' AND status = 'in_progress'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    domain: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="in_progress")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    deadline_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finish_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    score_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    estimated_scaled_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    repeated_scored_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    items: Mapped[list["MockExamItemORM"]] = relationship(
        back_populates="mock_exam",
        order_by="MockExamItemORM.position",
        cascade="all, delete-orphan",
    )


class MockExamItemORM(Base):
    """Tabela `mock_exam_items`: posição fixa e marcador imutável `scored` (RN-10, INV-68)."""

    __tablename__ = "mock_exam_items"
    __table_args__ = (
        UniqueConstraint("mock_exam_id", "position", name="uq_mock_exam_items_position"),
        UniqueConstraint("mock_exam_id", "question_id", name="uq_mock_exam_items_question"),
        CheckConstraint("position >= 1", name="ck_mock_exam_items_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mock_exam_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("mock_exams.id", ondelete="CASCADE"),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    scored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    mock_exam: Mapped[MockExamORM] = relationship(back_populates="items")


class AttemptORM(Base):
    """Tabela `attempts` (AG-03 Tentativa): histórico imutável (INV-16)."""

    __tablename__ = "attempts"
    __table_args__ = (
        Index("ix_attempts_user_answered", "user_id", "answered_at"),
        Index("ix_attempts_mock_exam", "mock_exam_id"),
        Index("ix_attempts_user_question", "user_id", "question_id"),
        # Tentativa avulsa é sempre pontuada; só a de simulado pode não ser (RN-10).
        CheckConstraint("mock_exam_id IS NOT NULL OR scored", name="ck_attempts_scored"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    question_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    selected: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    mock_exam_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("mock_exams.id", ondelete="RESTRICT"),
        nullable=True,
    )
    scored: Mapped[bool] = mapped_column(Boolean, nullable=False)
    response_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)


class ReviewStateORM(Base):
    """Tabela `review_states` (AG-04 Estado de revisão): único por (user, question)."""

    __tablename__ = "review_states"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_review_states_user_question"),
        CheckConstraint("box >= 1 AND box <= 5", name="ck_review_states_box_range"),
        Index("ix_review_states_user_due", "user_id", "due_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    question_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    box: Mapped[int] = mapped_column(Integer, nullable=False)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)


class ServedQuestionORM(Base):
    """Tabela `served_questions`: registro de questão servida no estudo avulso (D-26, INV-63)."""

    __tablename__ = "served_questions"
    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_served_questions_user_question"),
        Index("ix_served_questions_user_open", "user_id", "answered_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    question_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    served_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


UQ_QUESTION_REPORTS_USER_QUESTION = "uq_question_reports_user_question"


class QuestionReportORM(Base):
    """Tabela `question_reports`: reporte de questão por aluno (RF-35, INV-75, D-61)."""

    __tablename__ = "question_reports"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "question_id",
            name=UQ_QUESTION_REPORTS_USER_QUESTION,
        ),
        CheckConstraint(
            "category IN ('wrong_key', 'ambiguous', 'outdated_source', 'other')",
            name="ck_question_reports_category",
        ),
        Index("ix_question_reports_question_category", "question_id", "category"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    question_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("questions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    reported_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
