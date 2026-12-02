"""Leitura de progresso em snapshot único contra PostgreSQL (revisão do PR #99).

O endpoint faz vários SELECTs. Em READ COMMITTED, uma escrita confirmada entre eles aparece só
nas consultas seguintes e `sum(by_topic.answered)` deixa de bater com `total_answered`. A leitura
passa a rodar numa transação REPEATABLE READ somente leitura. Só roda com `DATABASE_URL` de
PostgreSQL (como os testes de #97 e #98): `DATABASE_URL=postgresql+psycopg://... pytest <arquivo>`.
"""

import os
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.application.use_cases.progress import GetProgressUseCase, ProgressData
from app.domain.entities import Attempt, Question, User
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import create_db_engine, create_session_factory, init_db
from app.infrastructure.models import AttemptORM
from app.infrastructure.repositories import SQLAlchemyQuestionRepository, SQLAlchemyUserRepository
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork

DATABASE_URL = os.environ.get("DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL.startswith("postgresql"), reason="requer DATABASE_URL de PostgreSQL"
)

# 3 tópicos em 2 domínios: a divergência aparece tanto em by_topic quanto em by_domain.
BANK = (
    ("cloud_concepts", "cloud_benefits"),
    ("cloud_concepts", "cloud_design_principles"),
    ("security_compliance", "shared_responsibility"),
)


def _question(qid: str, domain: str, topic: str) -> Question:
    return Question(
        id=qid,
        domain=domain,  # type: ignore[arg-type]
        topic=topic,  # type: ignore[arg-type]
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


def _attempt(user_id: str, question_id: str) -> Attempt:
    return Attempt(
        id=f"att-{uuid4().hex}",
        user_id=user_id,
        question_id=question_id,
        selected=("A",),
        correct=True,
        answered_at=datetime.now(UTC),
        scored=True,
        response_time_seconds=5.0,
    )


def _add_attempts(
    factory: sessionmaker[Session], user_id: str, question_ids: list[str], count: int
) -> None:
    with SQLAlchemyUnitOfWork(factory) as uow:
        for i in range(count):
            uow.attempts.add(_attempt(user_id, question_ids[i % len(question_ids)]))
        uow.commit()


class _World:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.factory: sessionmaker[Session] = create_session_factory(engine)
        run = uuid4().hex[:8]
        self.user_id = f"u-{run}"
        self.question_ids = [f"snap-{run}-{i}" for i in range(len(BANK))]
        with self.factory() as session:
            SQLAlchemyUserRepository(session).create(
                User(id=self.user_id, name="Ana", level="iniciante")
            )
            for qid, (domain, topic) in zip(self.question_ids, BANK, strict=True):
                SQLAlchemyQuestionRepository(session).upsert(_question(qid, domain, topic))
            session.commit()
        self.add_attempts(6)

    def add_attempts(self, count: int) -> None:
        _add_attempts(self.factory, self.user_id, self.question_ids, count)

    def read(self) -> ProgressData:
        use_case = GetProgressUseCase(lambda: SQLAlchemyUnitOfWork(self.factory), SystemClock())
        return use_case.execute(self.user_id)

    def stored_attempts(self) -> int:
        with self.factory() as session:
            return int(
                session.scalar(
                    select(func.count(AttemptORM.id)).where(AttemptORM.user_id == self.user_id)
                )
                or 0
            )


@pytest.fixture()
def world() -> Iterator[_World]:
    engine = create_db_engine(DATABASE_URL)
    init_db(engine)
    yield _World(engine)
    engine.dispose()


def _consistent(data: ProgressData) -> bool:
    by_topic = sum(t.answered for t in data.by_topic)
    by_domain = sum(d.answered for d in data.by_domain)
    return data.total_answered == by_topic == by_domain


def test_escrita_entre_consultas_nao_aparece_na_mesma_resposta(world: _World) -> None:
    writer_engine = create_db_engine(DATABASE_URL)
    writer_factory = create_session_factory(writer_engine)
    fired = threading.Event()

    def _insert_after_totals(
        _conn: Any, _cursor: Any, statement: str, _params: Any, _ctx: Any, _many: bool
    ) -> None:
        # Logo depois da primeira agregação (totais), outra conexão confirma uma tentativa nova.
        if "count(attempts.id)" in statement.lower() and not fired.is_set():
            fired.set()
            _add_attempts(writer_factory, world.user_id, world.question_ids, 1)

    event.listen(world.engine, "after_cursor_execute", _insert_after_totals)
    try:
        data = world.read()
    finally:
        event.remove(world.engine, "after_cursor_execute", _insert_after_totals)
        writer_engine.dispose()

    assert fired.is_set()
    assert world.stored_attempts() == 7  # a escrita foi confirmada no banco
    assert data.total_answered == 6  # mas o snapshot da leitura não a enxerga
    assert _consistent(data)


def test_leitores_concorrentes_com_escritor_nao_veem_somas_divergentes(world: _World) -> None:
    stop = threading.Event()
    readers, rounds = 16, 25

    def _write() -> None:
        while not stop.is_set():
            world.add_attempts(1)

    def _read(_: int) -> int:
        return sum(0 if _consistent(world.read()) else 1 for _ in range(rounds))

    writer_thread = threading.Thread(target=_write)
    writer_thread.start()
    try:
        with ThreadPoolExecutor(max_workers=readers) as pool:
            divergent = sum(pool.map(_read, range(readers)))
    finally:
        stop.set()
        writer_thread.join()

    assert world.stored_attempts() > 6  # houve escrita durante as leituras
    assert divergent == 0, f"{divergent} de {readers * rounds} respostas divergentes"
