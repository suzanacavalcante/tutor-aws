"""Corrida real de `/next` contra PostgreSQL (revisão do PR #97).

Só roda quando `DATABASE_URL` aponta para um PostgreSQL (ex.: o do Compose); no SQLite padrão
dos testes é pulado, porque deadlock é comportamento do Postgres. Para rodar:
`DATABASE_URL=postgresql+psycopg://... pytest tests/integration/test_serve_concorrente_postgres.py`
"""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app.application.use_cases.next_questions import NextQuestionsUseCase
from app.domain.entities import Question, User
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import create_db_engine, create_session_factory, init_db
from app.infrastructure.repositories import (
    SQLAlchemyQuestionRepository,
    SQLAlchemyServedQuestionRepository,
    SQLAlchemyUserRepository,
)
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork

DATABASE_URL = os.environ.get("DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL.startswith("postgresql"), reason="requer DATABASE_URL de PostgreSQL"
)


def test_oito_next_concorrentes_do_mesmo_aluno_nao_falham() -> None:
    engine = create_db_engine(DATABASE_URL)
    init_db(engine)
    factory = create_session_factory(engine)
    run = uuid4().hex[:8]
    user_id = f"u-{run}"
    qids = [f"race-{run}-{i:02d}" for i in range(20)]
    with factory() as session:
        SQLAlchemyUserRepository(session).create(User(id=user_id, name="Ana", level="iniciante"))
        for qid in qids:
            SQLAlchemyQuestionRepository(session).upsert(
                Question(
                    id=qid,
                    domain="cloud_concepts",
                    topic="cloud_benefits",
                    difficulty="easy",
                    text=f"Pergunta {qid}?",
                    options={"A": "a", "B": "b", "C": "c", "D": "d"},
                    correct_keys=("A",),
                    multi_select=False,
                    explanation="x",
                    why_wrong={"B": "b", "C": "c", "D": "d"},
                    services=("EC2",),
                    source_ref="https://docs.aws.amazon.com/",
                    is_active=True,
                )
            )
        session.commit()

    use_case = NextQuestionsUseCase(lambda: SQLAlchemyUnitOfWork(factory), SystemClock())

    def _next(i: int) -> int:
        return len(use_case.execute(user_id, n=20, seed=i))

    with ThreadPoolExecutor(max_workers=8) as pool:
        sizes = list(pool.map(_next, range(8)))  # qualquer exceção sobe aqui

    assert all(size > 0 for size in sizes)
    with factory() as session:
        repo = SQLAlchemyServedQuestionRepository(session)
        served = [qid for qid in qids if repo.get(user_id, qid) is not None]
        assert served  # nenhuma duplicata possível: a unicidade (user_id, question_id) vale
    engine.dispose()
