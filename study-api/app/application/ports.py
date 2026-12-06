"""Portas (Protocols) da camada de aplicação (ADR-0008, issue #13).

Depende apenas de `domain` e da biblioteca padrão.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from types import TracebackType
from typing import Protocol

from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamKind,
    MockExamSubmitMode,
    Question,
    QuestionReport,
    ReportCategory,
    ReviewState,
    ServedQuestion,
    User,
)
from app.domain.exam_spec import DomainId, TopicId


class DatabaseHealthChecker(Protocol):
    """Verifica se o banco de dados está acessível."""

    def is_healthy(self) -> bool:
        """Retorna True se o banco respondeu à checagem; False caso contrário."""
        ...


class Clock(Protocol):
    """Fonte de tempo injetável (RNF-15)."""

    def now(self) -> datetime:
        """Retorna o instante atual em UTC."""
        ...


class UserRepository(Protocol):
    """Persistência de AG-01 Aluno."""

    def create(self, user: User) -> User: ...
    def get_by_id(self, user_id: str) -> User | None: ...
    def update(self, user: User) -> User: ...


class QuestionRepository(Protocol):
    """Persistência de AG-02 Questão (somente carregador do seed e consulta)."""

    def upsert(self, question: Question) -> Question: ...
    def get_by_id(self, question_id: str) -> Question | None: ...
    def list_active(
        self,
        *,
        domain: DomainId | None = None,
        topic: TopicId | None = None,
    ) -> list[Question]: ...
    def deactivate(self, question_id: str) -> None: ...


class AttemptRepository(Protocol):
    """Persistência append-only de AG-03 Tentativa (INV-16: sem update nem delete)."""

    def add(self, attempt: Attempt) -> Attempt: ...
    def add_many(self, attempts: list[Attempt]) -> list[Attempt]: ...
    def list_by_user(self, user_id: str) -> list[Attempt]: ...
    def list_by_mock_exam(self, mock_exam_id: str) -> list[Attempt]: ...


class ReviewStateRepository(Protocol):
    """Persistência de AG-04 Estado de revisão (único por aluno e questão)."""

    def get(self, user_id: str, question_id: str) -> ReviewState | None: ...
    def get_many_locked(
        self, user_id: str, question_ids: Sequence[str]
    ) -> dict[str, ReviewState]: ...
    def upsert(self, state: ReviewState) -> ReviewState: ...
    def upsert_many(self, states: Sequence[ReviewState]) -> None: ...
    def list_due(self, user_id: str, now: datetime) -> list[ReviewState]: ...
    def list_by_user(self, user_id: str) -> list[ReviewState]: ...


class MockExamRepository(Protocol):
    """Persistência de AG-05 Simulado.

    Não expõe alteração dos itens nem do marcador `scored` após a criação (INV-68).
    """

    def create(self, mock_exam: MockExam) -> MockExam: ...
    def get_by_id(self, mock_exam_id: str) -> MockExam | None: ...
    def list_by_user(self, user_id: str) -> list[MockExam]: ...
    def list_in_progress_by_user(self, user_id: str) -> list[MockExam]: ...
    def finish(
        self,
        mock_exam_id: str,
        *,
        finish_mode: MockExamSubmitMode,
        finished_at: datetime,
        score_pct: float,
        estimated_scaled_score: int | None,
        repeated_scored_count: int | None,
    ) -> MockExam: ...
    def mark_abandoned(self, mock_exam_id: str, *, finished_at: datetime) -> MockExam: ...


class ServedQuestionRepository(Protocol):
    """Persistência do registro de questão servida no estudo avulso (D-26, INV-63)."""

    def serve(self, user_id: str, question_id: str, served_at: datetime) -> ServedQuestion: ...
    def serve_many(
        self, user_id: str, question_ids: Sequence[str], served_at: datetime
    ) -> list[ServedQuestion]: ...
    def get(self, user_id: str, question_id: str) -> ServedQuestion | None: ...
    def mark_answered(
        self,
        user_id: str,
        question_id: str,
        answered_at: datetime,
    ) -> ServedQuestion: ...


@dataclass(frozen=True)
class AttemptTotals:
    """Totais agregados de tentativas de um aluno (D-52, RN-10)."""

    total_answered: int
    scored_answered: int
    scored_correct: int


@dataclass(frozen=True)
class TopicAggregate:
    """Agregação por tópico: todas as tentativas + média de tempo no estudo avulso (D-52, D-53)."""

    answered: int
    correct: int
    avg_response_time_seconds: float | None


@dataclass(frozen=True)
class DueReviewPreviewRow:
    """Prévia leve de revisão vencida (sem texto de questão nem campos proibidos, INV-62)."""

    question_id: str
    domain: DomainId
    topic: TopicId
    due_at: datetime


@dataclass(frozen=True)
class FinishedMockExamRow:
    """Resumo de simulado finalizado para `mock_history`, sem itens nem marcador `scored`."""

    id: str
    kind: MockExamKind
    domain: DomainId | None
    finished_at: datetime
    score_pct: float
    estimated_scaled_score: int | None
    repeated_scored_count: int | None


class ProgressQueryRepository(Protocol):
    """Consultas agregadas em SQL para `GET /users/{id}/progress` (sem N+1, issue #22)."""

    def begin_snapshot(self) -> None: ...
    def get_attempt_totals(self, user_id: str) -> AttemptTotals: ...
    def get_scored_domain_stats(self, user_id: str) -> dict[DomainId, tuple[int, int]]: ...
    def get_topic_stats(self, user_id: str) -> dict[TopicId, TopicAggregate]: ...
    def get_due_reviews_summary(
        self,
        user_id: str,
        now: datetime,
        *,
        preview_limit: int = 5,
    ) -> tuple[int, list[DueReviewPreviewRow]]: ...
    def get_full_mock_pass_stats(
        self,
        user_id: str,
        *,
        passing_score: int,
    ) -> tuple[int, int]: ...
    def list_recent_finished_mock_exams(
        self,
        user_id: str,
        *,
        limit: int = 10,
    ) -> list[FinishedMockExamRow]: ...
    def get_scored_domain_stats_by_mock_exams(
        self,
        mock_exam_ids: Sequence[str],
    ) -> dict[str, dict[DomainId, tuple[int, int]]]: ...


@dataclass(frozen=True)
class ActiveQuestionMetadata:
    """Metadados mínimos de uma questão ativa para o relatório do banco (RF-34, INV-64)."""

    id: str
    domain: DomainId
    topic: TopicId
    option_keys: tuple[str, ...]
    correct_keys: tuple[str, ...]


@dataclass(frozen=True)
class FirstAttemptGroup:
    """Contagem agregada em SQL de primeiras tentativas com a mesma resposta (RNF-30).

    Cada linha representa `count` alunos cuja primeira tentativa na questão teve o mesmo
    `correct` e o mesmo conjunto `selected`; não carrega `user_id` nem nome de aluno.
    """

    question_id: str
    correct: bool
    selected: tuple[str, ...]
    count: int


@dataclass(frozen=True)
class FinishedFullMockRepeatedStats:
    """Agregado de questões repetidas nos simulados completos finalizados (RF-32, RF-33)."""

    finished_full_mocks_count: int
    avg_repeated_scored_count: float | None


class QuestionReportRepository(Protocol):
    """Persistência de reportes de questão (RF-35, INV-75, D-61)."""

    def create(self, report: QuestionReport) -> QuestionReport: ...
    def exists(self, user_id: str, question_id: str) -> bool: ...


class BankReportQueryRepository(Protocol):
    """Consultas agregadas somente leitura para o relatório do banco (RF-33, RF-34, RF-35)."""

    def begin_read_only_snapshot(self) -> None: ...
    def list_active_questions_metadata(self) -> list[ActiveQuestionMetadata]: ...
    def count_students_exhausted_by_domain(self) -> dict[DomainId, int]: ...
    def get_finished_full_mock_repeated_stats(self) -> FinishedFullMockRepeatedStats: ...
    def count_first_attempts_by_answer(self) -> list[FirstAttemptGroup]: ...
    def count_reports_by_question_and_category(
        self,
    ) -> dict[str, dict[ReportCategory, int]]: ...


class UnitOfWork(Protocol):
    """Fronteira transacional atômica entre agregados (RNF-06, NM-01, NM-02)."""

    users: UserRepository
    questions: QuestionRepository
    attempts: AttemptRepository
    review_states: ReviewStateRepository
    mock_exams: MockExamRepository
    served_questions: ServedQuestionRepository
    question_reports: QuestionReportRepository
    progress: ProgressQueryRepository

    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def __enter__(self) -> "UnitOfWork": ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...
