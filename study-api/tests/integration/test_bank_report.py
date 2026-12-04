"""Testes de integração do relatório do banco de questões (RF-33, RF-34, D-60, INV-64, #85)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event

from app.cli.bank_report import main as bank_report_main
from app.cli.bank_report import run_bank_report
from app.config import Settings
from app.domain.entities import Attempt, MockExam, MockExamItem, Question, User
from app.infrastructure.db import create_session_factory
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyUserRepository,
)
from app.main import create_app


def _make_question(
    qid: str,
    domain: str,
    topic: str,
    *,
    is_active: bool = True,
) -> Question:
    return Question(
        id=qid,
        domain=domain,  # type: ignore[arg-type]
        topic=topic,  # type: ignore[arg-type]
        difficulty="easy",
        text=f"Sample question {qid}?",
        options={"A": "Opt A", "B": "Opt B", "C": "Opt C", "D": "Opt D"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Explicação.",
        why_wrong={"B": "Errada B", "C": "Errada C", "D": "Errada D"},
        services=("AWS Cloud",),
        source_ref="https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
        is_active=is_active,
    )


def test_relatorio_do_banco_rf33_rf34_primeira_tentativa_inativa_e_sem_nome_aluno(
    db_engine: Engine,
) -> None:
    """Cobre todos os critérios de aceite da issue #85 com dados fixos."""
    session_factory = create_session_factory(db_engine)
    t0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)

    with session_factory() as session:
        u_repo = SQLAlchemyUserRepository(session)
        q_repo = SQLAlchemyQuestionRepository(session)
        a_repo = SQLAlchemyAttemptRepository(session)
        m_repo = SQLAlchemyMockExamRepository(session)

        # Dois alunos com nomes distintos que NUNCA podem aparecer na saída (RNF-30)
        u_repo.create(User(id="u-alice", name="Alice Secreta", level="iniciante"))
        u_repo.create(User(id="u-bruno", name="Bruno Oculto", level="intermediario"))

        # Domínio 4 (billing_pricing_support): 2 ativas + 1 inativa (INV-64)
        q_repo.upsert(_make_question("bp-001", "billing_pricing_support", "pricing_models"))
        q_repo.upsert(
            _make_question("bp-002", "billing_pricing_support", "billing_budget_cost_tools")
        )
        q_repo.upsert(
            _make_question(
                "bp-old",
                "billing_pricing_support",
                "technical_resources_support",
                is_active=False,
            )
        )
        # Domínio 1 (cloud_concepts): 1 ativa sem tentativas
        q_repo.upsert(_make_question("cc-001", "cloud_concepts", "cloud_benefits"))

        # Alice responde TODAS as ativas do domínio 4 (bp-001 e bp-002), NÃO responde a inativa:
        # - Em bp-001: erra na 1ª tentativa (B) e acerta na 2ª (A) -> só a 1ª (B, errada) conta!
        # - Em bp-002: acerta na 1ª tentativa (A)
        a_repo.add(
            Attempt(
                id="a1",
                user_id="u-alice",
                question_id="bp-001",
                selected=("B",),
                correct=False,
                answered_at=t0,
                scored=True,
            )
        )
        a_repo.add(
            Attempt(
                id="a2",
                user_id="u-alice",
                question_id="bp-001",
                selected=("A",),
                correct=True,
                answered_at=t0 + timedelta(days=1),
                scored=True,
            )
        )
        a_repo.add(
            Attempt(
                id="a3",
                user_id="u-alice",
                question_id="bp-002",
                selected=("A",),
                correct=True,
                answered_at=t0 + timedelta(minutes=5),
                scored=True,
            )
        )

        # Bruno responde apenas bp-001 (acerta na 1ª tentativa: A) e bp-old (inativa)
        a_repo.add(
            Attempt(
                id="b1",
                user_id="u-bruno",
                question_id="bp-001",
                selected=("A",),
                correct=True,
                answered_at=t0 + timedelta(minutes=10),
                scored=True,
            )
        )
        a_repo.add(
            Attempt(
                id="b2",
                user_id="u-bruno",
                question_id="bp-old",
                selected=("C",),
                correct=False,
                answered_at=t0 + timedelta(minutes=15),
                scored=True,
            )
        )

        # Simulados: 2 completos finalizados (0 e 12 repetidas -> média 6.0),
        # 1 completo abandonado e 1 de domínio finalizado (ambos ignorados na média RF-33)
        for mid, kind, domain, status, rep in (
            ("m-full-1", "full", None, "finished", 0),
            ("m-full-2", "full", None, "finished", 12),
            ("m-full-ab", "full", None, "abandoned", None),
            ("m-dom-1", "domain", "billing_pricing_support", "finished", None),
        ):
            m_repo.create(
                MockExam(
                    id=mid,
                    user_id="u-alice",
                    kind=kind,  # type: ignore[arg-type]
                    domain=domain,  # type: ignore[arg-type]
                    items=(MockExamItem(position=1, question_id="bp-001", scored=True),),
                    started_at=t0,
                )
            )
            if status == "finished":
                m_repo.finish(
                    mid,
                    finish_mode="manual",
                    finished_at=t0 + timedelta(minutes=20),
                    score_pct=80.0,
                    estimated_scaled_score=800 if kind == "full" else None,
                    repeated_scored_count=rep,
                )
            else:
                m_repo.mark_abandoned(mid, finished_at=t0 + timedelta(minutes=95))

        session.commit()

    # Listener SQL: comprova 0 escritas e número constante de consultas (sem N+1)
    executed_sql: list[str] = []

    def _capture(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        executed_sql.append(statement.strip())

    event.listen(db_engine, "before_cursor_execute", _capture)
    try:
        json_output = run_bank_report(db_engine, as_json=True)
        text_output = run_bank_report(db_engine, as_json=False)
    finally:
        event.remove(db_engine, "before_cursor_execute", _capture)

    # Somente leitura (nenhum INSERT/UPDATE/DELETE) e exatamente 4 SELECTs por execução (8 no total)
    write_prefixes = ("INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE")
    assert all(not sql.upper().startswith(write_prefixes) for sql in executed_sql)
    select_stmts = [sql for sql in executed_sql if sql.upper().startswith("SELECT")]
    assert len(select_stmts) == 8  # 4 SELECTs agregados por chamada (sem N+1)

    # RNF-30: sem nomes nem ids de alunos em nenhuma saída
    for forbidden in ("Alice Secreta", "Bruno Oculto", "u-alice", "u-bruno"):
        assert forbidden not in json_output
        assert forbidden not in text_output

    data = json.loads(json_output)
    assert data["total_active_questions"] == 3  # bp-old (inativa) fora!
    assert data["finished_full_mocks_count"] == 2
    assert data["avg_repeated_scored_in_full_mocks"] == 6.0

    # RF-33: domínio 4 mostra exatamente 1 aluno que respondeu todas as ativas
    by_domain = {d["domain"]: d for d in data["by_domain"]}
    assert by_domain["billing_pricing_support"]["active_questions"] == 2
    assert by_domain["billing_pricing_support"]["students_exhausted"] == 1
    assert by_domain["cloud_concepts"]["active_questions"] == 1
    assert by_domain["cloud_concepts"]["students_exhausted"] == 0

    # RF-34 + D-60: ordenado pelo acerto na 1ª tentativa (50% -> 100% -> n/a), sem bp-old
    by_q = data["by_question"]
    assert [q["question_id"] for q in by_q] == ["bp-001", "bp-002", "cc-001"]

    # bp-001: Alice errou (B) na 1ª (2ª tentativa ignorada!) e Bruno acertou (A) -> 50%, amostra 2
    q_bp1 = by_q[0]
    assert q_bp1["sample_size"] == 2
    assert q_bp1["first_attempt_accuracy_pct"] == 50.0
    assert q_bp1["option_distribution"] == {"A": 1, "B": 1, "C": 0, "D": 0}
    assert q_bp1["flags"] == []  # amostra < 5 (D-60)

    # bp-002: Alice acertou (A) -> 100%, amostra 1
    q_bp2 = by_q[1]
    assert q_bp2["sample_size"] == 1
    assert q_bp2["first_attempt_accuracy_pct"] == 100.0
    assert q_bp2["option_distribution"] == {"A": 1, "B": 0, "C": 0, "D": 0}

    # cc-001: sem tentativas -> amostra 0, acerto None
    q_cc1 = by_q[2]
    assert q_cc1["sample_size"] == 0
    assert q_cc1["first_attempt_accuracy_pct"] is None
    assert q_cc1["option_distribution"] == {"A": 0, "B": 0, "C": 0, "D": 0}


def test_cli_bank_report_executa_sem_http_e_nao_existe_rota_administrativa(
    settings: Settings,
    db_engine: Engine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Confirma execução via CLI (texto e JSON) e ausência de rota HTTP administrativa (RC-07)."""
    assert bank_report_main([], engine=db_engine) == 0
    out_text = capsys.readouterr().out
    assert "Relatório do Banco de Questões" in out_text

    assert bank_report_main(["--json"], engine=db_engine) == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["total_active_questions"] == 0
    assert len(out_json["by_domain"]) == 4

    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=False)
    paths = {getattr(route, "path", "") for route in app.routes}
    assert not any("report" in p or "admin" in p for p in paths)
