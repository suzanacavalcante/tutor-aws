"""Testes de integração do seed e do carregador idempotente (issue #18).

Cobre INV-08, INV-09, INV-64, INV-72, INV-74 e a integridade do lote 1 (65 questões, 19 tópicos).
"""

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Settings
from app.domain.entities import Attempt, User
from app.domain.exam_spec import DOMAIN_IDS, TOPIC_IDS, TOPICS_BY_ID
from app.domain.rules import full_mock_exam_targets, pick_next_questions, select_mock_exam_items
from app.infrastructure.db import create_session_factory
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyUserRepository,
)
from app.infrastructure.seed import DEFAULT_SEED_PATH, load_seed
from app.main import create_app

PRICE_PATTERN = re.compile(r"(\$|USD\b|R\$|\b\d+\s*(dollars?|cents?)\b)", re.IGNORECASE)


def test_seed_lote_1_tem_65_questoes_19_topicos_e_atende_minimos_d_58(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)
    report = load_seed(session_factory, DEFAULT_SEED_PATH)

    assert report.bank_version
    assert report.loaded >= 65
    assert report.skipped_drafts == ()
    assert report.below_batch1_min == {}

    _, _, min_by_domain = full_mock_exam_targets()
    for dom in DOMAIN_IDS:
        assert report.active_by_domain[dom] >= min_by_domain[dom]

    with session_factory() as session:
        active = SQLAlchemyQuestionRepository(session).list_active()

    assert len(active) >= 65
    covered_topics = {q.topic for q in active}
    assert covered_topics == set(TOPIC_IDS), set(TOPIC_IDS) - covered_topics

    # INV-04 a INV-08 básicos no lote 1
    for q in active:
        assert set(q.correct_keys).issubset(q.options.keys()), q.id
        assert q.multi_select == (len(q.correct_keys) > 1), q.id
        wrong_keys = set(q.options.keys()) - set(q.correct_keys)
        assert set(q.why_wrong.keys()) == wrong_keys, q.id
        assert TOPICS_BY_ID[q.topic].domain_id == q.domain, q.id
        assert q.source_ref.startswith("https://"), q.id
        assert not PRICE_PATTERN.search(q.text), f"Possível preço em {q.id}: {q.text}"


def test_inv_09_carregador_idempotente_nao_duplica_nem_apaga_tentativas(
    db_engine: Engine,
) -> None:
    session_factory = create_session_factory(db_engine)
    first = load_seed(session_factory, DEFAULT_SEED_PATH)

    with session_factory() as session:
        SQLAlchemyUserRepository(session).create(User(id="u1", name="Ana", level="iniciante"))
        SQLAlchemyAttemptRepository(session).add(
            Attempt(
                id="a1",
                user_id="u1",
                question_id="cc-001",
                selected=("A",),
                correct=True,
                answered_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
                scored=True,
            )
        )
        session.commit()

    second = load_seed(session_factory, DEFAULT_SEED_PATH)
    assert second.loaded == first.loaded

    with session_factory() as session:
        assert len(SQLAlchemyQuestionRepository(session).list_active()) == first.loaded
        attempts = SQLAlchemyAttemptRepository(session).list_by_user("u1")
        assert len(attempts) == 1
        assert attempts[0].id == "a1"


def test_inv_64_carregador_preserva_questao_inativa_e_tentativas_antigas(
    db_engine: Engine,
    tmp_path: Path,
) -> None:
    session_factory = create_session_factory(db_engine)
    load_seed(session_factory, DEFAULT_SEED_PATH)

    with session_factory() as session:
        SQLAlchemyUserRepository(session).create(User(id="u1", name="Ana", level="iniciante"))
        SQLAlchemyAttemptRepository(session).add(
            Attempt(
                id="a-inativa",
                user_id="u1",
                question_id="cc-001",
                selected=("A",),
                correct=True,
                answered_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
                scored=True,
            )
        )
        session.commit()

    # Novo lote marca cc-001 como inativa e mantém tentativas intactas
    raw = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
    raw["bank_version"] = "1.0.1"
    for item in raw["questions"]:
        if item["id"] == "cc-001":
            item["is_active"] = False
    patched_seed = tmp_path / "questions.json"
    patched_seed.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    load_seed(session_factory, patched_seed)

    with session_factory() as session:
        q_repo = SQLAlchemyQuestionRepository(session)
        cc_001 = q_repo.get_by_id("cc-001")
        assert cc_001 is not None and cc_001.is_active is False
        assert "cc-001" not in {q.id for q in q_repo.list_active()}
        attempts = SQLAlchemyAttemptRepository(session).list_by_user("u1")
        assert [a.id for a in attempts] == ["a-inativa"]


def test_inv_74_rascunho_nunca_e_carregado_e_gera_log_com_id(
    db_engine: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    raw = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
    draft_item = dict(raw["questions"][0])
    draft_item["id"] = "draft-999"
    draft_item["draft"] = True
    raw["questions"].append(draft_item)

    seed_file = tmp_path / "seed" / "questions.json"
    seed_file.parent.mkdir(parents=True)
    seed_file.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    # Arquivo de rascunhos fora de seed/ não deve ser lido nem mudar a contagem
    outside_draft = tmp_path / "question-drafts" / "lote.json"
    outside_draft.parent.mkdir(parents=True)
    outside_draft.write_text(json.dumps([draft_item], ensure_ascii=False), encoding="utf-8")

    session_factory = create_session_factory(db_engine)
    seed_logger = logging.getLogger("study_api")
    prev_propagate = seed_logger.propagate
    seed_logger.propagate = True
    try:
        with caplog.at_level(logging.ERROR, logger="study_api.seed"):
            report = load_seed(session_factory, seed_file)
    finally:
        seed_logger.propagate = prev_propagate

    assert report.skipped_drafts == ("draft-999",)
    assert any(
        r.name == "study_api.seed" and getattr(r, "question_id", None) == "draft-999"
        for r in caplog.records
    )

    with session_factory() as session:
        q_repo = SQLAlchemyQuestionRepository(session)
        assert q_repo.get_by_id("draft-999") is None
        active = q_repo.list_active()

    assert len(active) == 65
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    picked = pick_next_questions(active, {}, [], n=65, now=now, seed=1)
    assert "draft-999" not in {q.id for q in picked}
    mock_items = select_mock_exam_items(active, [], kind="full", seed=1)
    assert "draft-999" not in {i.question_id for i in mock_items}


def test_lifespan_carrega_seed_automaticamente_no_startup(
    settings: Settings,
    db_engine: Engine,
) -> None:
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=True)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert app.state.seed_report.loaded >= 65
        assert app.state.seed_report.below_batch1_min == {}
