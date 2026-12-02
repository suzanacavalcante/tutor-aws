"""Corridas reais de simulado contra PostgreSQL (revisão do PR #98).

Só roda quando `DATABASE_URL` aponta para um PostgreSQL; no SQLite padrão dos testes é pulado,
porque índice parcial sob concorrência, deadlock e `ON CONFLICT` são comportamento do Postgres.
Para rodar: `DATABASE_URL=postgresql+psycopg://... pytest <este arquivo>`.
"""

import os
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine

from app.application.use_cases.mock_exams import StartMockExamUseCase, SubmitMockExamUseCase
from app.domain.entities import User
from app.domain.errors import ConflictError
from app.infrastructure.clock import SystemClock
from app.infrastructure.db import create_db_engine, create_session_factory, init_db
from app.infrastructure.repositories import SQLAlchemyUserRepository
from app.infrastructure.seed import load_seed
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork

DATABASE_URL = os.environ.get("DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL.startswith("postgresql"), reason="requer DATABASE_URL de PostgreSQL"
)


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    eng = create_db_engine(DATABASE_URL)
    init_db(eng)
    load_seed(create_session_factory(eng))
    yield eng
    eng.dispose()


def _new_user(engine: Engine) -> str:
    user_id = f"u-{uuid4().hex[:10]}"
    with create_session_factory(engine)() as session:
        SQLAlchemyUserRepository(session).create(User(id=user_id, name="Ana", level="iniciante"))
        session.commit()
    return user_id


def _use_cases(engine: Engine) -> tuple[StartMockExamUseCase, SubmitMockExamUseCase]:
    factory = create_session_factory(engine)

    def uow_factory() -> SQLAlchemyUnitOfWork:
        return SQLAlchemyUnitOfWork(factory)

    clock = SystemClock()
    return StartMockExamUseCase(uow_factory, clock), SubmitMockExamUseCase(uow_factory, clock)


def _outcome(call: Callable[[], Any]) -> str:
    """201/200 em sucesso, 409 para `ConflictError`; qualquer outra exceção (a 500) sobe."""
    try:
        call()
    except ConflictError:
        return "409"
    return "ok"


def _race(n: int, call: Callable[[int], str]) -> Counter[str]:
    with ThreadPoolExecutor(max_workers=n) as pool:
        return Counter(pool.map(call, range(n)))


@pytest.mark.parametrize("n", [2, 8])
def test_criacao_simultanea_do_completo_tem_exatamente_um_vencedor(engine: Engine, n: int) -> None:
    start, _ = _use_cases(engine)
    user_id = _new_user(engine)

    outcomes = _race(n, lambda _i: _outcome(lambda: start.execute(user_id, kind="full")))

    assert outcomes == Counter({"ok": 1, "409": n - 1})


@pytest.mark.parametrize("n", [2, 8])
def test_envio_simultaneo_de_aluno_sem_historico_tem_um_vencedor(engine: Engine, n: int) -> None:
    start, submit = _use_cases(engine)
    user_id = _new_user(engine)
    exam, _ = start.execute(user_id, kind="full")

    outcomes = _race(n, lambda _i: _outcome(lambda: submit.execute(user_id, exam.id, answers={})))

    assert outcomes == Counter({"ok": 1, "409": n - 1})


def test_envio_simultaneo_de_completo_e_dominio_com_questoes_em_comum(engine: Engine) -> None:
    start, submit = _use_cases(engine)

    saidas: Counter[str] = Counter()
    for _ in range(15):  # várias rodadas: o deadlock cruzado dependia do entrelaçamento
        user_id = _new_user(engine)
        domain_exam, _ = start.execute(user_id, kind="domain", domain="cloud_concepts")
        full_exam, _ = start.execute(user_id, kind="full")  # INV-59: reaproveita questões
        ids = [domain_exam.id, full_exam.id]
        saidas += _race(
            2, lambda i, u=user_id, e=ids: _outcome(lambda: submit.execute(u, e[i], answers={}))
        )

    assert saidas == Counter({"ok": 30})
