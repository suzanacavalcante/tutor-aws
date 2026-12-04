"""Relatório do banco no PostgreSQL real: sessão somente leitura e agregação em SQL (#85, A2/A3).

Só roda com `DATABASE_URL` de PostgreSQL (como #97, #98 e #22):
`DATABASE_URL=postgresql+psycopg://... pytest tests/integration/test_bank_report_postgres.py`.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app.cli.bank_report import main as bank_report_main
from app.cli.bank_report import run_bank_report
from app.domain.entities import Attempt, Question, User
from app.infrastructure.db import create_db_engine, create_session_factory, init_db
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyBankReportQueryRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyUserRepository,
)

DATABASE_URL = os.environ.get("DATABASE_URL", "")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL.startswith("postgresql"), reason="requer DATABASE_URL de PostgreSQL"
)

T0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


@pytest.fixture()
def engine() -> Iterator[Engine]:
    eng = create_db_engine(DATABASE_URL)
    init_db(eng)
    yield eng
    eng.dispose()


def test_sessao_do_relatorio_e_repeatable_read_somente_leitura(engine: Engine) -> None:
    with create_session_factory(engine)() as session:
        SQLAlchemyBankReportQueryRepository(session).begin_read_only_snapshot()
        assert session.execute(text("SHOW transaction_read_only")).scalar_one() == "on"
        assert session.execute(text("SHOW transaction_isolation")).scalar_one() == "repeatable read"
        with pytest.raises(DBAPIError):  # ReadOnlySqlTransaction
            session.execute(
                text("INSERT INTO users (id, name, level) VALUES ('x', 'x', 'iniciante')")
            )
        session.rollback()


def test_agregacao_em_sql_e_cli_com_database_url(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tag = uuid.uuid4().hex[:8]
    qid = f"pg-{tag}"
    user_ids = [f"pg-u{i}-{tag}" for i in range(5)]
    factory = create_session_factory(engine)
    with factory() as session:
        for uid in user_ids:
            SQLAlchemyUserRepository(session).create(
                User(id=uid, name=f"Nome Sigiloso {tag}", level="iniciante")
            )
        SQLAlchemyQuestionRepository(session).upsert(
            Question(
                id=qid,
                domain="billing_pricing_support",
                topic="pricing_models",
                difficulty="easy",
                text="Pergunta?",
                options={"A": "a", "B": "b", "C": "c", "D": "d"},
                correct_keys=("A", "C"),
                multi_select=True,
                explanation="x",
                why_wrong={},
                services=("AWS Cloud",),
                source_ref="https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
            )
        )
        attempts = SQLAlchemyAttemptRepository(session)
        for i, uid in enumerate(user_ids):
            # 2 de 5 acertam (A+C, em ordens diferentes); os outros 3 escolhem B+C
            right = i < 2
            sel = ("A", "C") if i == 0 else ("C", "A") if right else ("B", "C")
            attempts.add(
                Attempt(
                    id=f"{uid}-a",
                    user_id=uid,
                    question_id=qid,
                    selected=sel,
                    correct=right,
                    answered_at=T0,
                    scored=True,
                )
            )
        session.commit()
    try:
        item = next(
            q
            for q in json.loads(run_bank_report(engine, as_json=True))["by_question"]
            if q["question_id"] == qid
        )
        assert item["sample_size"] == 5
        assert item["first_attempt_accuracy_pct"] == 40.0
        assert item["option_distribution"] == {"A": 2, "B": 3, "C": 5, "D": 0}
        assert item["flags"] == ["distractor_beats_key"]  # B (3) > A (2), menos votada do gabarito

        monkeypatch.setenv("DATABASE_URL", DATABASE_URL)
        assert bank_report_main(["--json"]) == 0
        out = capsys.readouterr().out
        assert qid in out and "Nome Sigiloso" not in out
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM attempts WHERE question_id = :q"), {"q": qid})
            conn.execute(text("DELETE FROM questions WHERE id = :q"), {"q": qid})
            for uid in user_ids:
                conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
