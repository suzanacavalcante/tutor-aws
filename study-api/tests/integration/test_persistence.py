"""Testes de integração da persistência e invariantes da F1-03 (issue #13).

Cobre: criar/ler/atualizar, FKs, constraints de unicidade e check, e as invariantes
INV-16, INV-20, INV-22, INV-53, INV-63, INV-64, INV-66 e INV-68.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamItem,
    Question,
    ReviewState,
    User,
)
from app.domain.errors import ConflictError, TransientConflictError
from app.domain.exam_spec import DURATION_MINUTES, DomainId, TopicId
from app.infrastructure.db import create_session_factory
from app.infrastructure.models import (
    AttemptORM,
    MockExamItemORM,
    MockExamORM,
    ReviewStateORM,
    ServedQuestionORM,
    UserORM,
)
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
    SQLAlchemyUserRepository,
    translate_transient_errors,
)
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork


def _make_question(
    qid: str,
    *,
    domain: DomainId = "cloud_concepts",
    topic: TopicId = "cloud_benefits",
    is_active: bool = True,
) -> Question:
    return Question(
        id=qid,
        domain=domain,
        topic=topic,
        difficulty="easy",
        text=f"Question {qid} text in English?",
        options={"A": "Option A", "B": "Option B", "C": "Option C", "D": "Option D"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Explicação em pt-BR.",
        why_wrong={"B": "Errada B", "C": "Errada C", "D": "Errada D"},
        services=("EC2",),
        source_ref="https://docs.aws.amazon.com/ec2/",
        is_active=is_active,
    )


# --- User (D-02, D-47) ----------------------------------------------------------------


def test_user_criar_ler_e_alterar_perfil(db_session: Session) -> None:
    repo = SQLAlchemyUserRepository(db_session)
    created = repo.create(
        User(id="u1", name="Suzana", level="iniciante", exam_date=date(2026, 12, 20))
    )
    db_session.commit()

    loaded = repo.get_by_id("u1")
    assert loaded == created

    updated = repo.update(
        User(id="u1", name="Suzana C.", level="intermediario", exam_date=date(2027, 1, 15))
    )
    db_session.commit()
    assert updated.name == "Suzana C."
    assert updated.level == "intermediario"
    assert updated.exam_date == date(2027, 1, 15)


# --- Question e INV-64 (questão inativa mantém tentativas) ----------------------------


def test_inv_64_questao_inativa_sai_da_selecao_mas_mantem_tentativas(db_session: Session) -> None:
    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))
    questions.upsert(_make_question("q1"))
    questions.upsert(_make_question("q2"))
    attempts.add(
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q1",
            selected=("A",),
            correct=True,
            answered_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
            scored=True,
        )
    )
    db_session.commit()

    questions.deactivate("q1")
    db_session.commit()

    active_ids = [q.id for q in questions.list_active()]
    assert active_ids == ["q2"]

    user_attempts = attempts.list_by_user("u1")
    assert len(user_attempts) == 1
    assert user_attempts[0].question_id == "q1"


# --- INV-16 (Attempt append-only, sem update nem delete) ------------------------------


def test_inv_16_attempt_repo_nao_expoe_update_nem_delete_e_acrescenta(db_session: Session) -> None:
    assert not hasattr(SQLAlchemyAttemptRepository, "update")
    assert not hasattr(SQLAlchemyAttemptRepository, "delete")
    assert not hasattr(SQLAlchemyAttemptRepository, "remove")

    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))
    questions.upsert(_make_question("q1"))
    t1 = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 11, 27, 12, 5, tzinfo=UTC)
    attempts.add(
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q1",
            selected=("B",),
            correct=False,
            answered_at=t1,
            scored=True,
        )
    )
    attempts.add(
        Attempt(
            id="a2",
            user_id="u1",
            question_id="q1",
            selected=("A",),
            correct=True,
            answered_at=t2,
            scored=True,
        )
    )
    db_session.commit()

    history = attempts.list_by_user("u1")
    assert [a.id for a in history] == ["a1", "a2"]


# --- INV-20 (CHECK box 1..5) e INV-22 (unique user, question) -------------------------


def test_inv_20_check_constraint_impede_box_fora_de_1_a_5(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    db_session.add(
        ReviewStateORM(
            user_id="u1",
            question_id="q1",
            box=0,
            due_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    db_session.add(
        ReviewStateORM(
            user_id="u1",
            question_id="q1",
            box=6,
            due_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_inv_22_unique_review_state_por_aluno_e_questao(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    repo = SQLAlchemyReviewStateRepository(db_session)
    repo.upsert(ReviewState(user_id="u1", question_id="q1", box=1, due_at=now))
    db_session.commit()

    # Inserir segundo registro direto viola UniqueConstraint
    db_session.add(ReviewStateORM(user_id="u1", question_id="q1", box=2, due_at=now))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Upsert atualiza o mesmo registro
    updated = repo.upsert(
        ReviewState(user_id="u1", question_id="q1", box=2, due_at=now + timedelta(days=2))
    )
    db_session.commit()
    assert updated.box == 2
    assert len(repo.list_by_user("u1")) == 1


# --- Foreign Keys em SQLite e Postgres ------------------------------------------------


def test_fk_impede_tentativa_com_aluno_ou_questao_inexistente(db_session: Session) -> None:
    db_session.add(
        AttemptORM(
            id="a-fk",
            user_id="usuario-inexistente",
            question_id="questao-inexistente",
            selected=["A"],
            correct=True,
            answered_at=datetime(2026, 11, 27, 12, 0, tzinfo=UTC),
            scored=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


# --- INV-63 e INV-66 (ServedQuestion e tempo por questão) -----------------------------


def test_inv_63_e_inv_66_questao_servida_e_tempo_exato(db_session: Session) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    SQLAlchemyUserRepository(db_session).create(User(id="u2", name="Beto", level="iniciante"))
    SQLAlchemyQuestionRepository(db_session).upsert(_make_question("q1"))
    db_session.commit()

    served_repo = SQLAlchemyServedQuestionRepository(db_session)
    t_serve = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)
    t_answer = datetime(2026, 11, 27, 12, 0, 45, tzinfo=UTC)

    # Sem registro servido -> conflito (INV-63)
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u1", "q1", t_answer)

    # Servir para u1 -> u2 não pode responder
    served = served_repo.serve("u1", "q1", t_serve)
    assert served.is_open is True
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u2", "q1", t_answer)

    # Responder fecha o registro e calcula o tempo exato (INV-66)
    closed = served_repo.mark_answered("u1", "q1", t_answer)
    assert closed.is_open is False
    assert closed.response_time_seconds == 45.0

    # Responder de novo sem nova entrega -> conflito (INV-63)
    with pytest.raises(ConflictError):
        served_repo.mark_answered("u1", "q1", t_answer + timedelta(seconds=10))

    # Nova entrega renova o registro (D-26)
    renewed = served_repo.serve("u1", "q1", t_answer + timedelta(minutes=5))
    assert renewed.is_open is True


# --- INV-53 e INV-68 (MockExam com 65 questões: 50 pontuadas + 15 não pontuadas) ------


def test_inv_53_e_inv_68_simulado_completo_e_marcador_imutavel(db_session: Session) -> None:
    # O repositório não expõe alteração de itens ou do marcador scored (INV-68)
    for forbidden in ("update_items", "set_scored", "update_unscored", "replace_items"):
        assert not hasattr(SQLAlchemyMockExamRepository, forbidden)

    users = SQLAlchemyUserRepository(db_session)
    questions = SQLAlchemyQuestionRepository(db_session)
    mock_exams = SQLAlchemyMockExamRepository(db_session)
    attempts = SQLAlchemyAttemptRepository(db_session)

    users.create(User(id="u1", name="Ana", level="iniciante"))

    # 65 questões nos pesos D-57: 16, 19, 22, 8 (50 pontuadas + 15 não pontuadas)
    domain_plan: list[tuple[DomainId, TopicId, int, int]] = [
        ("cloud_concepts", "cloud_benefits", 12, 4),
        ("security_compliance", "shared_responsibility", 15, 4),
        ("cloud_technology_services", "compute_services", 17, 5),
        ("billing_pricing_support", "pricing_models", 6, 2),
    ]
    items: list[MockExamItem] = []
    pos = 1
    for dom, top, scored_cnt, unscored_cnt in domain_plan:
        for i in range(scored_cnt):
            qid = f"{dom}_s_{i}"
            questions.upsert(_make_question(qid, domain=dom, topic=top))
            items.append(MockExamItem(position=pos, question_id=qid, scored=True))
            pos += 1
        for i in range(unscored_cnt):
            qid = f"{dom}_u_{i}"
            questions.upsert(_make_question(qid, domain=dom, topic=top))
            items.append(MockExamItem(position=pos, question_id=qid, scored=False))
            pos += 1

    started = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)
    created = mock_exams.create(
        MockExam(id="m-full", user_id="u1", kind="full", items=tuple(items), started_at=started)
    )
    db_session.commit()

    assert len(created.question_ids) == 65
    assert len(created.scored_question_ids) == 50
    assert len(created.unscored_question_ids) == 15
    assert created.deadline_at == started + timedelta(minutes=DURATION_MINUTES)

    unscored_at_creation = created.unscored_question_ids

    finished_at = started + timedelta(minutes=42)
    finished = mock_exams.finish(
        "m-full",
        finish_mode="manual",
        finished_at=finished_at,
        score_pct=80.0,
        estimated_scaled_score=820,
        repeated_scored_count=0,
    )
    # Gravar uma tentativa não pontuada e verificar o campo `scored=False`
    unscored_qid = unscored_at_creation[0]
    attempts.add(
        Attempt(
            id="a-mock-u",
            user_id="u1",
            question_id=unscored_qid,
            selected=("A",),
            correct=True,
            answered_at=finished_at,
            mock_exam_id="m-full",
            scored=False,
        )
    )
    db_session.commit()

    reloaded = mock_exams.get_by_id("m-full")
    assert reloaded is not None
    assert reloaded.status == "finished"
    assert reloaded.finish_mode == "manual"
    assert reloaded.unscored_question_ids == unscored_at_creation
    assert reloaded.duration_seconds == 42 * 60.0
    assert finished.estimated_scaled_score == 820

    saved_attempts = attempts.list_by_mock_exam("m-full")
    assert len(saved_attempts) == 1
    assert saved_attempts[0].scored is False
    assert saved_attempts[0].response_time_seconds is None


def test_unit_of_work_faz_rollback_em_erro(db_engine: Engine) -> None:
    session_factory = create_session_factory(db_engine)
    uow = SQLAlchemyUnitOfWork(session_factory)

    with pytest.raises(RuntimeError, match="falha simulada"):
        with uow:
            uow.users.create(User(id="u-rollback", name="Teste", level="iniciante"))
            raise RuntimeError("falha simulada")

    with uow:
        assert uow.users.get_by_id("u-rollback") is None


# --- Constraints do banco que a revisão do PR #90 pediu para cobrir -------------------

T0 = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _seed_user_and_questions(db_session: Session, *qids: str) -> None:
    SQLAlchemyUserRepository(db_session).create(User(id="u1", name="Ana", level="iniciante"))
    for qid in qids:
        SQLAlchemyQuestionRepository(db_session).upsert(_make_question(qid))
    db_session.commit()


def _assert_flush_violates(db_session: Session, row: object) -> None:
    db_session.add(row)
    # No Postgres, VARCHAR(n) recusa o excesso com DataError antes do CHECK; no SQLite, o CHECK
    # levanta IntegrityError. Os dois provam que o banco recusa a linha.
    with pytest.raises((IntegrityError, DataError)):
        db_session.flush()
    db_session.rollback()


def test_unique_served_questions_por_aluno_e_questao(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    SQLAlchemyServedQuestionRepository(db_session).serve("u1", "q1", T0)
    db_session.commit()

    _assert_flush_violates(
        db_session, ServedQuestionORM(user_id="u1", question_id="q1", served_at=T0)
    )


def test_unique_posicao_dos_itens_do_simulado(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1", "q2")
    _assert_flush_violates(
        db_session,
        MockExamORM(
            id="m-dup",
            user_id="u1",
            kind="domain",
            domain="cloud_concepts",
            status="in_progress",
            started_at=T0,
            items=[
                MockExamItemORM(position=1, question_id="q1", scored=True),
                MockExamItemORM(position=1, question_id="q2", scored=True),
            ],
        ),
    )


def _attempt_row(**overrides: object) -> AttemptORM:
    fields: dict[str, object] = {
        "id": "a-fk",
        "user_id": "u1",
        "question_id": "q1",
        "selected": ["A"],
        "correct": True,
        "answered_at": T0,
        "scored": True,
    }
    fields.update(overrides)
    return AttemptORM(**fields)


def test_fk_attempts_question_id_isolada(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    _assert_flush_violates(db_session, _attempt_row(question_id="questao-inexistente"))


def test_fk_attempts_mock_exam_id_isolada(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    _assert_flush_violates(db_session, _attempt_row(mock_exam_id="simulado-inexistente"))


def test_fk_review_states_user_id_isolada(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    _assert_flush_violates(
        db_session,
        ReviewStateORM(user_id="aluno-inexistente", question_id="q1", box=1, due_at=T0),
    )


@pytest.mark.parametrize(
    ("name", "level"),
    [("", "iniciante"), ("a" * 51, "iniciante"), ("Ana", "avancado")],
)
def test_check_nome_e_nivel_do_aluno(db_session: Session, name: str, level: str) -> None:
    _assert_flush_violates(db_session, UserORM(id="u-ck", name=name, level=level))


def test_check_tentativa_avulsa_e_sempre_pontuada(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    _assert_flush_violates(db_session, _attempt_row(mock_exam_id=None, scored=False))

    # Sem padrão no banco: `scored` precisa ser informado
    _assert_flush_violates(db_session, _attempt_row(scored=None))


# --- Corridas: UPDATE condicional (INV-61, INV-63) ------------------------------------


def test_inv_63_mark_answered_duas_vezes_conflita_na_segunda(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1")
    served = SQLAlchemyServedQuestionRepository(db_session)
    served.serve("u1", "q1", T0)

    assert served.mark_answered("u1", "q1", T0 + timedelta(seconds=5)).is_open is False
    with pytest.raises(ConflictError):
        served.mark_answered("u1", "q1", T0 + timedelta(seconds=6))


def test_inv_63_mark_answered_usa_update_condicional(db_session: Session) -> None:
    """Simula a corrida: outra transação respondeu depois que esta leu o registro aberto."""
    _seed_user_and_questions(db_session, "q1")
    served = SQLAlchemyServedQuestionRepository(db_session)
    served.serve("u1", "q1", T0)
    db_session.commit()
    assert served.get("u1", "q1") is not None  # esta transação viu o registro aberto

    db_session.execute(
        text("UPDATE served_questions SET answered_at = served_at WHERE user_id = 'u1'")
    )
    with pytest.raises(ConflictError):
        served.mark_answered("u1", "q1", T0 + timedelta(seconds=9))


def _create_domain_exam(db_session: Session) -> SQLAlchemyMockExamRepository:
    _seed_user_and_questions(db_session, "q1")
    repo = SQLAlchemyMockExamRepository(db_session)
    repo.create(
        MockExam(
            id="m1",
            user_id="u1",
            kind="domain",
            domain="cloud_concepts",
            items=(MockExamItem(position=1, question_id="q1", scored=True),),
            started_at=T0,
        )
    )
    db_session.commit()
    return repo


def _finish(repo: SQLAlchemyMockExamRepository) -> MockExam:
    return repo.finish(
        "m1",
        finish_mode="manual",
        finished_at=T0 + timedelta(minutes=10),
        score_pct=100.0,
        estimated_scaled_score=None,
        repeated_scored_count=None,
    )


def test_inv_61_finish_e_abandono_conflitam_na_segunda_vez(db_session: Session) -> None:
    repo = _create_domain_exam(db_session)
    assert _finish(repo).status == "finished"
    with pytest.raises(ConflictError):
        _finish(repo)
    with pytest.raises(ConflictError):
        repo.mark_abandoned("m1", finished_at=T0 + timedelta(minutes=11))
    db_session.commit()
    reloaded = repo.get_by_id("m1")
    assert reloaded is not None
    assert reloaded.status == "finished"
    assert reloaded.score_pct == 100.0


def test_inv_61_mark_abandoned_duas_vezes_conflita_na_segunda(db_session: Session) -> None:
    repo = _create_domain_exam(db_session)
    abandoned = repo.mark_abandoned("m1", finished_at=T0 + timedelta(days=8))
    assert (abandoned.status, abandoned.finish_mode) == ("abandoned", "abandoned")
    with pytest.raises(ConflictError):
        repo.mark_abandoned("m1", finished_at=T0 + timedelta(days=9))
    with pytest.raises(ConflictError):
        _finish(repo)


@pytest.mark.parametrize("operation", ["finish", "mark_abandoned"])
def test_inv_61_transicao_usa_update_condicional(db_session: Session, operation: str) -> None:
    """Simula a corrida: outra transação encerrou o simulado depois desta leitura."""
    repo = _create_domain_exam(db_session)
    # Referência forte: o identity map é fraco, e a linha precisa continuar "em andamento"
    # na sessão para que a releitura do repositório veja o estado antigo.
    stale_row = db_session.get(MockExamORM, "m1")
    assert stale_row is not None
    assert stale_row.status == "in_progress"

    db_session.execute(
        text(
            "UPDATE mock_exams SET status = 'abandoned', finish_mode = 'abandoned',"
            " finished_at = started_at WHERE id = 'm1'"
        )
    )
    with pytest.raises(ConflictError):
        if operation == "finish":
            _finish(repo)
        else:
            repo.mark_abandoned("m1", finished_at=T0 + timedelta(days=8))
    assert stale_row.status == "in_progress"  # o agregado decidiu sobre o estado antigo

    status = db_session.execute(text("SELECT status, score_pct FROM mock_exams")).one()
    assert tuple(status) == ("abandoned", None)


def test_serve_seguido_de_rollback_nao_deixa_linha_no_sqlite(db_session: Session) -> None:
    """O SAVEPOINT do `serve` não pode confirmar a transação (pysqlite legado)."""
    _seed_user_and_questions(db_session, "q1")
    db_session.commit()

    SQLAlchemyServedQuestionRepository(db_session).serve("u1", "q1", T0)
    db_session.rollback()

    assert SQLAlchemyServedQuestionRepository(db_session).get("u1", "q1") is None


def test_serve_many_grava_em_ordem_deterministica_de_question_id(
    db_engine: Engine, db_session: Session
) -> None:
    """Entradas permutadas geram a mesma sequência de gravação (evita deadlock cruzado)."""
    _seed_user_and_questions(db_session, "q1", "q2", "q3")
    db_session.commit()
    inserts: list[tuple[Any, ...]] = []

    @event.listens_for(db_engine, "before_cursor_execute")
    def _spy(_conn: Any, _cur: Any, statement: str, params: Any, *_a: Any) -> None:
        if statement.startswith("INSERT INTO served_questions"):
            inserts.append(tuple(v for v in params if isinstance(v, str) and v.startswith("q")))

    repo = SQLAlchemyServedQuestionRepository(db_session)
    repo.serve_many("u1", ["q3", "q1", "q2"], T0)
    repo.serve_many("u1", ["q2", "q3", "q1", "q1"], T0 + timedelta(minutes=1))

    assert inserts == [("q1", "q2", "q3"), ("q1", "q2", "q3")]


def test_serve_many_renova_existentes_e_zera_answered_at(db_session: Session) -> None:
    _seed_user_and_questions(db_session, "q1", "q2")
    repo = SQLAlchemyServedQuestionRepository(db_session)
    repo.serve_many("u1", ["q1", "q2"], T0)
    repo.mark_answered("u1", "q1", T0 + timedelta(seconds=5))

    renewed = repo.serve_many("u1", ["q2", "q1"], T0 + timedelta(minutes=5))

    assert [r.question_id for r in renewed] == ["q1", "q2"]
    assert all(r.served_at == T0 + timedelta(minutes=5) and r.is_open for r in renewed)


@pytest.mark.parametrize(
    ("sqlstate", "transient"), [("40P01", True), ("40001", True), ("23505", False)]
)
def test_traduz_deadlock_e_serializacao_em_erro_transitorio(sqlstate: str, transient: bool) -> None:
    class _Orig(Exception):
        pass

    orig = _Orig("detalhe interno do banco")
    orig.sqlstate = sqlstate  # type: ignore[attr-defined]
    error = OperationalError("INSERT ...", {}, orig)

    if transient:
        with pytest.raises(TransientConflictError) as info:
            with translate_transient_errors():
                raise error
        assert "detalhe interno" not in str(info.value)
    else:
        with pytest.raises(OperationalError):
            with translate_transient_errors():
                raise error
