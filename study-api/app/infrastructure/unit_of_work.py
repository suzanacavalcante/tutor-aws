"""Unit of Work sobre SQLAlchemy 2 para transações atômicas (RNF-06, ADR-0008)."""

from types import TracebackType

from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyProgressQueryRepository,
    SQLAlchemyQuestionReportRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
    SQLAlchemyUserRepository,
    translate_transient_errors,
)


class SQLAlchemyUnitOfWork:
    """Agrupa os repositórios sob uma única sessão/transação SQLAlchemy."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> "SQLAlchemyUnitOfWork":
        self._session = self._session_factory()
        self.users = SQLAlchemyUserRepository(self._session)
        self.questions = SQLAlchemyQuestionRepository(self._session)
        self.attempts = SQLAlchemyAttemptRepository(self._session)
        self.review_states = SQLAlchemyReviewStateRepository(self._session)
        self.mock_exams = SQLAlchemyMockExamRepository(self._session)
        self.served_questions = SQLAlchemyServedQuestionRepository(self._session)
        self.question_reports = SQLAlchemyQuestionReportRepository(self._session)
        self.progress = SQLAlchemyProgressQueryRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                self._session.rollback()
        finally:
            self._session.close()
            self._session = None

    def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("UnitOfWork não foi iniciado com `with`.")
        with translate_transient_errors():
            self._session.commit()

    def rollback(self) -> None:
        if self._session is None:
            raise RuntimeError("UnitOfWork não foi iniciado com `with`.")
        self._session.rollback()
