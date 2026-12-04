"""Testes de integração do seed e do carregador idempotente (issue #18).

Cobre INV-08, INV-09, INV-64, INV-72, INV-74 e a integridade do lote 1 (65 questões, 19 tópicos).
"""

import json
import logging
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Settings
from app.domain.entities import Attempt, User
from app.domain.errors import ValidationError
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


def test_seed_lote_2_tem_130_questoes_19_topicos_e_atinge_meta_d_58(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)
    report = load_seed(session_factory, DEFAULT_SEED_PATH)

    assert report.bank_version == "2.0.0"
    assert report.loaded >= 130
    assert report.skipped_drafts == ()
    assert report.below_batch1_min == {}
    assert report.below_target_130 == {}

    _, _, min_by_domain = full_mock_exam_targets()
    for dom in DOMAIN_IDS:
        assert report.active_by_domain[dom] >= min_by_domain[dom] * 2

    with session_factory() as session:
        active = SQLAlchemyQuestionRepository(session).list_active()

    assert len(active) >= 130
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

    assert len(active) == 130
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    picked = pick_next_questions(active, {}, [], n=65, now=now, seed=1)
    assert "draft-999" not in {q.id for q in picked}
    mock_items = select_mock_exam_items(active, [], kind="full", seed=1)
    assert "draft-999" not in {i.question_id for i in mock_items}


def test_lifespan_carrega_seed_automaticamente_no_startup(
    settings: Settings,
    db_engine: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = create_app(settings=settings, engine=db_engine, load_seed_on_startup=True)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert app.state.seed_report.loaded >= 65
        assert app.state.seed_report.below_batch1_min == {}

    # load_seed_on_startup=False pula o carregamento (ramo 65->70)
    app_no_seed = create_app(settings=settings, engine=db_engine, load_seed_on_startup=False)
    with TestClient(app_no_seed) as client:
        assert client.get("/health").status_code == 200
        assert not hasattr(app_no_seed.state, "seed_report")

    # Seed ausente com load_seed_on_startup=True falha rápido com log de erro (item 6)
    missing = tmp_path / "nao-existe.json"
    app_missing = create_app(
        settings=settings,
        engine=db_engine,
        seed_path=missing,
        load_seed_on_startup=True,
    )
    startup_logger = logging.getLogger("study_api")
    prev_prop = startup_logger.propagate
    startup_logger.propagate = True
    try:
        with caplog.at_level(logging.ERROR, logger="study_api.startup"):
            with pytest.raises(FileNotFoundError):
                with TestClient(app_missing):
                    pass
    finally:
        startup_logger.propagate = prev_prop
    assert any(r.name == "study_api.startup" and r.levelno == logging.ERROR for r in caplog.records)


def test_distribuicao_equilibrada_das_letras_do_gabarito(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)
    load_seed(session_factory, DEFAULT_SEED_PATH)

    with session_factory() as session:
        active = SQLAlchemyQuestionRepository(session).list_active()

    single = [q for q in active if not q.multi_select]
    multi = [q for q in active if q.multi_select]

    single_counts = Counter(q.correct_keys[0] for q in single)
    assert set(single_counts.keys()) == {"A", "B", "C", "D"}
    for letter, count in single_counts.items():
        assert count / len(single) <= 0.40, f"Letra {letter} concentrada: {count}/{len(single)}"

    multi_counts = Counter(k for q in multi for k in q.correct_keys)
    total_multi_keys = sum(multi_counts.values())
    for letter, count in multi_counts.items():
        assert count / total_multi_keys <= 0.40, (
            f"Letra {letter} concentrada em múltiplas: {count}/{total_multi_keys}"
        )


def test_carregador_atualiza_texto_em_reexecucao_e_loga_warning_abaixo_do_minimo(
    db_engine: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    session_factory = create_session_factory(db_engine)
    raw = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
    small = {"bank_version": "0.1.0", "questions": [dict(raw["questions"][0])]}
    seed_file = tmp_path / "small.json"
    seed_file.write_text(json.dumps(small, ensure_ascii=False), encoding="utf-8")

    seed_logger = logging.getLogger("study_api")
    prev_prop = seed_logger.propagate
    seed_logger.propagate = True
    try:
        with caplog.at_level(logging.WARNING, logger="study_api.seed"):
            report = load_seed(session_factory, seed_file)
    finally:
        seed_logger.propagate = prev_prop

    assert report.below_batch1_min != {}
    assert any(
        r.name == "study_api.seed" and r.levelno == logging.WARNING and "seed loaded" in r.message
        for r in caplog.records
    )

    # Segundo load atualiza `text` preservando id e gabarito (mata mutante de upsert sem text)
    small["bank_version"] = "0.1.1"
    small["questions"][0]["text"] = "Updated wording for the same question?"
    seed_file.write_text(json.dumps(small, ensure_ascii=False), encoding="utf-8")
    load_seed(session_factory, seed_file)

    with session_factory() as session:
        updated = SQLAlchemyQuestionRepository(session).get_by_id(small["questions"][0]["id"])
        assert updated is not None
        assert updated.text == "Updated wording for the same question?"


def test_carregador_valida_entrada_e_recusa_mudanca_de_gabarito_d37(
    db_engine: Engine,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    session_factory = create_session_factory(db_engine)
    base_item: dict[str, Any] = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))[
        "questions"
    ][0]

    def _write(items: list[dict[str, Any]], name: str) -> Path:
        p = tmp_path / name
        p.write_text(
            json.dumps({"bank_version": "1.0.0", "questions": items}, ensure_ascii=False),
            encoding="utf-8",
        )
        return p

    # 1) Sem id
    no_id = dict(base_item)
    del no_id["id"]
    with pytest.raises(ValidationError, match="questão <sem-id>: id"):
        load_seed(session_factory, _write([no_id], "no_id.json"))

    # 2) Campo obrigatório faltando
    no_text = dict(base_item)
    del no_text["text"]
    with pytest.raises(ValidationError, match=f"questão {base_item['id']}: text"):
        load_seed(session_factory, _write([no_text], "no_text.json"))

    # 3) Domínio inválido
    bad_dom = {**base_item, "domain": "invalid_domain"}
    with pytest.raises(ValidationError, match="domain inválido"):
        load_seed(session_factory, _write([bad_dom], "bad_dom.json"))

    # 4) Tópico inválido ou pertencente a outro domínio (acerto A)
    bad_top = {**base_item, "topic": "inexistent_topic"}
    with pytest.raises(ValidationError, match="topic inválido"):
        load_seed(session_factory, _write([bad_top], "bad_top.json"))

    wrong_dom_top = {**base_item, "domain": "cloud_concepts", "topic": "access_management"}
    with pytest.raises(ValidationError, match="topic inválido"):
        load_seed(session_factory, _write([wrong_dom_top], "wrong_dom_top.json"))

    # 5) Dificuldade inválida
    bad_diff = {**base_item, "difficulty": "extreme"}
    with pytest.raises(ValidationError, match="difficulty inválido"):
        load_seed(session_factory, _write([bad_diff], "bad_diff.json"))

    # 6) options ausente
    bad_opts = {**base_item, "options": {}}
    with pytest.raises(ValidationError, match="options obrigatório"):
        load_seed(session_factory, _write([bad_opts], "bad_opts.json"))

    # 7) correct_keys fora de options
    bad_corr = {**base_item, "correct_keys": ["Z"]}
    with pytest.raises(ValidationError, match="correct_keys fora de options"):
        load_seed(session_factory, _write([bad_corr], "bad_corr.json"))

    # 8) correct_keys vazio
    empty_corr = {**base_item, "correct_keys": []}
    with pytest.raises(ValidationError, match="correct_keys obrigatório"):
        load_seed(session_factory, _write([empty_corr], "empty_corr.json"))

    # 9) multi_select incoerente
    bad_ms = {**base_item, "multi_select": True}
    with pytest.raises(ValidationError, match="multi_select incoerente"):
        load_seed(session_factory, _write([bad_ms], "bad_ms.json"))

    # 10) why_wrong ausente / incoerente
    no_ww = dict(base_item)
    del no_ww["why_wrong"]
    with pytest.raises(ValidationError, match="why_wrong obrigatório"):
        load_seed(session_factory, _write([no_ww], "no_ww.json"))

    bad_ww = {**base_item, "why_wrong": {"Z": "errada"}}
    with pytest.raises(ValidationError, match="why_wrong incoerente"):
        load_seed(session_factory, _write([bad_ww], "bad_ww.json"))

    # why_wrong incompleto (faltando uma alternativa errada — acerto B)
    incomplete_ww = dict(base_item["why_wrong"])
    incomplete_ww.pop(next(iter(incomplete_ww)))
    with pytest.raises(ValidationError, match="why_wrong incoerente"):
        load_seed(
            session_factory,
            _write([{**base_item, "why_wrong": incomplete_ww}], "incomplete_ww.json"),
        )

    # 11) id duplicado no arquivo
    with pytest.raises(ValidationError, match="id duplicado"):
        load_seed(session_factory, _write([dict(base_item), dict(base_item)], "dup.json"))

    # Nada foi gravado no banco após todas as falhas de validação
    with session_factory() as session:
        assert SQLAlchemyQuestionRepository(session).list_active() == []

    # 12) D-37: recusa alteração de correct_keys em questão já carregada
    load_seed(session_factory, _write([dict(base_item)], "valid.json"))
    wrong_key = next(k for k in base_item["options"] if k not in base_item["correct_keys"])
    mutated = {
        **base_item,
        "correct_keys": [wrong_key],
        "why_wrong": {k: "Motivo." for k in base_item["options"] if k != wrong_key},
    }
    seed_logger = logging.getLogger("study_api")
    prev_prop = seed_logger.propagate
    seed_logger.propagate = True
    try:
        with caplog.at_level(logging.ERROR, logger="study_api.seed"):
            with pytest.raises(ValidationError, match="alteração de correct_keys recusada"):
                load_seed(session_factory, _write([mutated], "mutated.json"))
    finally:
        seed_logger.propagate = prev_prop

    assert any(r.name == "study_api.seed" and r.levelno == logging.ERROR for r in caplog.records)
    with session_factory() as session:
        stored = SQLAlchemyQuestionRepository(session).get_by_id(base_item["id"])
        assert stored is not None
        assert list(stored.correct_keys) == base_item["correct_keys"]


def test_upgrade_lote_1_para_lote_2_preserva_tentativas_e_permite_dois_simulados_sem_repetir(
    db_engine: Engine,
    tmp_path: Path,
) -> None:
    """Atualização idempotente 65 -> 130 (issue #76; INV-09, INV-64, D-58)."""
    session_factory = create_session_factory(db_engine)
    raw_lote_2 = json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8"))
    _, _, min_by_domain = full_mock_exam_targets()

    # Monta o lote 1 (primeiras 16/19/22/8 questões por domínio = 65) e carrega no banco
    batch1_questions: list[dict[str, Any]] = []
    counts: dict[str, int] = {dom: 0 for dom in DOMAIN_IDS}
    for q in raw_lote_2["questions"]:
        dom = q["domain"]
        if counts[dom] < min_by_domain[dom]:
            batch1_questions.append(q)
            counts[dom] += 1
    batch1_path = tmp_path / "lote1.json"
    batch1_path.write_text(
        json.dumps({"bank_version": "1.0.1", "questions": batch1_questions}, ensure_ascii=False),
        encoding="utf-8",
    )

    rep1 = load_seed(session_factory, batch1_path)
    assert rep1.loaded == 65
    assert rep1.below_batch1_min == {}
    assert len(rep1.below_target_130) == 4

    # Registra aluno e tentativas sobre questões do lote 1 antes da atualização
    with session_factory() as session:
        SQLAlchemyUserRepository(session).create(User(id="u-upg", name="Suzana", level="iniciante"))
        attempt_repo = SQLAlchemyAttemptRepository(session)
        attempt_repo.add(
            Attempt(
                id="att-lote1-1",
                user_id="u-upg",
                question_id="cc-001",
                selected=("B",),
                correct=True,
                answered_at=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
                scored=True,
            )
        )
        attempt_repo.add(
            Attempt(
                id="att-lote1-2",
                user_id="u-upg",
                question_id="bp-008",
                selected=("C",),
                correct=True,
                answered_at=datetime(2026, 12, 1, 12, 5, tzinfo=UTC),
                scored=True,
            )
        )
        session.commit()

    # Aplica o lote 2 (130 questões) sobre o mesmo banco
    rep2 = load_seed(session_factory, DEFAULT_SEED_PATH)
    assert rep2.bank_version == "2.0.0"
    assert rep2.loaded == 130
    assert rep2.below_batch1_min == {}
    assert rep2.below_target_130 == {}

    with session_factory() as session:
        active = SQLAlchemyQuestionRepository(session).list_active()
        attempts = SQLAlchemyAttemptRepository(session).list_by_user("u-upg")

    assert len(active) == 130
    assert [a.id for a in attempts] == ["att-lote1-1", "att-lote1-2"]

    # D-58: 2 simulados completos seguidos sem repetir nenhuma questão
    sim1 = select_mock_exam_items(active, [], kind="full", seed=10)
    seen_after_sim1 = [
        Attempt(
            id=f"a-s1-{i}",
            user_id="u-upg",
            question_id=item.question_id,
            selected=("A",),
            correct=True,
            answered_at=datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
            mock_exam_id="sim-1",
            scored=item.scored,
        )
        for i, item in enumerate(sim1)
    ]
    sim2 = select_mock_exam_items(active, seen_after_sim1, kind="full", seed=20)
    assert len(sim1) == 65
    assert len(sim2) == 65
    assert {i.question_id for i in sim1}.isdisjoint({i.question_id for i in sim2})
