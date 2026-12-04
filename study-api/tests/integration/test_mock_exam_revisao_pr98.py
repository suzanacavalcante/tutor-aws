"""Revisão do PR #98 (issue #21): corridas, abandono sob demanda e resultados exatos.

As corridas reais (Postgres) ficam em `test_mock_exam_concorrencia_postgres.py`; aqui o SQLite
simula cada corrida de forma determinística (leitura velha, falha transitória, ordem das
gravações) para provar o desenho: índice único parcial (INV-54), reivindicação da transição
antes das gravações, upsert atômico, ordem por `question_id` e retry.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select

from app.api.schemas import DOMAIN_ESTIMATE_WARNING_TEXT, ESTIMATE_WARNING_TEXT
from app.application import retry as retry_module
from app.application.use_cases.mock_exams import StartMockExamUseCase, SubmitMockExamUseCase
from app.config import Settings
from app.domain.entities import MockExam, ReviewState
from app.domain.errors import (
    FULL_MOCK_EXAM_IN_PROGRESS_MESSAGE,
    MOCK_EXAM_ALREADY_CLOSED_MESSAGE,
    TOO_MANY_CONCURRENT_REQUESTS_MESSAGE,
    TransientConflictError,
)
from app.infrastructure.db import create_session_factory
from app.infrastructure.models import QuestionORM
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyReviewStateRepository,
    SQLAlchemyServedQuestionRepository,
)
from app.infrastructure.unit_of_work import SQLAlchemyUnitOfWork
from app.main import create_app
from tests.integration.test_mock_exam_endpoints import _MutableClock

T0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _sem_espera_no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(retry_module.time, "sleep", lambda _s: None)


@pytest.fixture()
def clock() -> _MutableClock:
    return _MutableClock(T0)


@pytest.fixture()
def client(settings: Settings, db_engine: Engine, clock: _MutableClock) -> Iterator[TestClient]:
    app = create_app(settings=settings, engine=db_engine, clock=clock, load_seed_on_startup=True)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def _user(client: TestClient, name: str = "Ana") -> str:
    return str(client.post("/users", json={"name": name, "level": "iniciante"}).json()["id"])


def _gabarito(engine: Engine) -> dict[str, list[str]]:
    """Lê o gabarito do banco (nunca supõe a alternativa correta)."""
    with create_session_factory(engine)() as session:
        rows = session.scalars(select(QuestionORM)).all()
        return {row.id: list(row.correct_keys) for row in rows}


def _exam(engine: Engine, exam_id: str) -> MockExam:
    with create_session_factory(engine)() as session:
        exam = SQLAlchemyMockExamRepository(session).get_by_id(exam_id)
    assert exam is not None
    return exam


def _status(engine: Engine, exam_id: str) -> str:
    return _exam(engine, exam_id).status


def _use_cases(engine: Engine, clock: _MutableClock) -> tuple[Any, Any]:
    factory = create_session_factory(engine)

    def uow_factory() -> SQLAlchemyUnitOfWork:
        return SQLAlchemyUnitOfWork(factory)

    return StartMockExamUseCase(uow_factory, clock), SubmitMockExamUseCase(uow_factory, clock)


# --- Item 1: índice único parcial (INV-54) ------------------------------------------------


def test_criacao_com_leitura_velha_perde_no_indice_unico_e_vira_409_padronizado(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Duas criações simultâneas passam juntas pela checagem em código: o banco decide."""
    uid = _user(client)
    assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == 201

    # a segunda requisição leu a lista de simulados antes de a primeira confirmar
    monkeypatch.setattr(
        SQLAlchemyMockExamRepository, "list_in_progress_by_user", lambda _self, _uid: []
    )
    resp = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"})

    assert resp.status_code == 409
    assert resp.json() == {"detail": FULL_MOCK_EXAM_IN_PROGRESS_MESSAGE}


def test_indice_unico_parcial_so_vale_para_completo_em_andamento(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    uid = _user(client)
    # dois de domínio em andamento convivem (INV-54)
    d1 = client.post(
        f"/users/{uid}/mock-exams", json={"kind": "domain", "domain": "cloud_concepts"}
    )
    d2 = client.post(
        f"/users/{uid}/mock-exams", json={"kind": "domain", "domain": "security_compliance"}
    )
    assert (d1.status_code, d2.status_code) == (201, 201)

    full = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"})
    assert full.status_code == 201
    assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == 409

    # finalizado deixa de contar: o aluno pode abrir outro completo
    resp = client.post(f"/users/{uid}/mock-exams/{full.json()['id']}/submit", json={"answers": {}})
    assert resp.status_code == 200
    assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == 201


# --- Itens 2 e 3: reivindicação antes das gravações, ordem e retry ------------------------


def _record_writes(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[str]]]:
    """Registra a ordem das chamadas de escrita e os `question_id` recebidos."""
    calls: list[tuple[str, list[str]]] = []
    real_finish = SQLAlchemyMockExamRepository.finish
    real_add_many = SQLAlchemyAttemptRepository.add_many
    real_locked = SQLAlchemyReviewStateRepository.get_many_locked
    real_upsert_many = SQLAlchemyReviewStateRepository.upsert_many

    def finish(self: Any, mock_exam_id: str, **kwargs: Any) -> Any:
        calls.append(("finish", []))
        return real_finish(self, mock_exam_id, **kwargs)

    def add_many(self: Any, attempts: list[Any]) -> Any:
        calls.append(("add_many", [a.question_id for a in attempts]))
        return real_add_many(self, attempts)

    def locked(self: Any, user_id: str, question_ids: Any) -> Any:
        calls.append(("get_many_locked", list(question_ids)))
        return real_locked(self, user_id, question_ids)

    def upsert_many(self: Any, states: list[ReviewState]) -> Any:
        calls.append(("upsert_many", [s.question_id for s in states]))
        return real_upsert_many(self, states)

    monkeypatch.setattr(SQLAlchemyMockExamRepository, "finish", finish)
    monkeypatch.setattr(SQLAlchemyAttemptRepository, "add_many", add_many)
    monkeypatch.setattr(SQLAlchemyReviewStateRepository, "get_many_locked", locked)
    monkeypatch.setattr(SQLAlchemyReviewStateRepository, "upsert_many", upsert_many)
    return calls


def test_submit_reivindica_a_transicao_antes_de_gravar_e_grava_em_ordem_de_question_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid = _user(client)
    created = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()
    calls = _record_writes(monkeypatch)

    resp = client.post(f"/users/{uid}/mock-exams/{created['id']}/submit", json={"answers": {}})

    assert resp.status_code == 200
    assert [name for name, _ in calls] == [
        "finish",
        "add_many",
        "get_many_locked",
        "upsert_many",
    ]
    for name, qids in calls[1:]:
        assert len(qids) == 65, name
        assert qids == sorted(qids), name
    # a ordem de posição do simulado (embaralhada) não é a de gravação
    positions = [q["id"] for q in created["questions"]]
    assert positions != sorted(positions)


def test_envio_perdedor_nao_grava_tentativas_nem_estado_de_revisao(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O segundo envio leu o simulado ainda em andamento; a reivindicação o barra com 409."""
    uid = _user(client)
    exam_id = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    stale_snapshot = _exam(db_engine, exam_id)
    assert client.post(f"/users/{uid}/mock-exams/{exam_id}/submit", json={}).status_code == 200
    with create_session_factory(db_engine)() as session:
        boxes_before = {
            s.question_id: (s.box, s.due_at)
            for s in SQLAlchemyReviewStateRepository(session).list_by_user(uid)
        }

    monkeypatch.setattr(
        SQLAlchemyMockExamRepository, "get_by_id", lambda _self, _id: stale_snapshot
    )
    calls = _record_writes(monkeypatch)
    gabarito = _gabarito(db_engine)
    stale_answers = {item.question_id: gabarito[item.question_id] for item in stale_snapshot.items}
    resp = client.post(
        f"/users/{uid}/mock-exams/{exam_id}/submit",
        json={"answers": stale_answers},
    )

    assert resp.status_code == 409
    assert resp.json() == {"detail": MOCK_EXAM_ALREADY_CLOSED_MESSAGE}
    assert [name for name, _ in calls] == ["finish"]  # nenhuma gravação do perdedor
    with create_session_factory(db_engine)() as session:
        assert len(SQLAlchemyAttemptRepository(session).list_by_mock_exam(exam_id)) == 65
        boxes_after = {
            s.question_id: (s.box, s.due_at)
            for s in SQLAlchemyReviewStateRepository(session).list_by_user(uid)
        }
    assert boxes_after == boxes_before


def test_upsert_de_revisao_e_atomico_e_atualiza_linha_existente(
    client: TestClient, db_engine: Engine
) -> None:
    uid = _user(client)
    qids = sorted(_gabarito(db_engine))[:3]
    due = T0 + timedelta(days=1)
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyReviewStateRepository(session)
        repo.upsert_many([ReviewState(user_id=uid, question_id=q, box=1, due_at=due) for q in qids])
        # mesmo par (aluno, questão) de novo: conflito resolvido no banco, sem IntegrityError
        repo.upsert_many(
            [ReviewState(user_id=uid, question_id=q, box=3, due_at=due) for q in reversed(qids)]
        )
        session.commit()
        states = repo.list_by_user(uid)
        locked = repo.get_many_locked(uid, qids)
    assert sorted(s.question_id for s in states) == qids
    assert {s.box for s in states} == {3}
    assert set(locked) == set(qids)


def test_upsert_de_revisao_envia_as_linhas_ao_banco_em_ordem_de_question_id(
    client: TestClient, db_engine: Engine
) -> None:
    uid = _user(client)
    qids = sorted(_gabarito(db_engine))[:5]
    enviados: list[Any] = []

    def capture(_conn: Any, _cursor: Any, statement: str, parameters: Any, *_a: Any) -> None:
        if statement.lstrip().upper().startswith("INSERT INTO REVIEW_STATES"):
            enviados.extend(parameters)

    event.listen(db_engine, "before_cursor_execute", capture)
    with create_session_factory(db_engine)() as session:
        SQLAlchemyReviewStateRepository(session).upsert_many(
            [
                ReviewState(user_id=uid, question_id=q, box=1, due_at=T0)
                for q in reversed(qids)  # chegam fora de ordem
            ]
        )
        session.commit()
    event.remove(db_engine, "before_cursor_execute", capture)

    assert [p for p in enviados if p in qids] == qids


def test_submit_falha_transitoria_e_refeita_e_esgotada_vira_409(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid = _user(client)
    exam_id = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    real = SQLAlchemyReviewStateRepository.upsert_many
    falhas = {"restantes": 2}

    def flaky(self: Any, states: list[ReviewState]) -> Any:
        if falhas["restantes"] > 0:
            falhas["restantes"] -= 1
            raise TransientConflictError("deadlock simulado")
        return real(self, states)

    monkeypatch.setattr(SQLAlchemyReviewStateRepository, "upsert_many", flaky)
    ok = client.post(f"/users/{uid}/mock-exams/{exam_id}/submit", json={})
    assert ok.status_code == 200  # 3a tentativa vence; sem gravação duplicada
    with create_session_factory(db_engine)() as session:
        assert len(SQLAlchemyAttemptRepository(session).list_by_mock_exam(exam_id)) == 65

    other = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    falhas["restantes"] = 99
    esgotado = client.post(f"/users/{uid}/mock-exams/{other}/submit", json={})
    assert esgotado.status_code == 409
    assert esgotado.json() == {"detail": TOO_MANY_CONCURRENT_REQUESTS_MESSAGE}
    assert "deadlock" not in esgotado.text.lower()
    assert _status(db_engine, other) == "in_progress"  # rollback desfez a reivindicação


def test_submit_com_falha_apos_a_reivindicacao_desfaz_tudo(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid = _user(client)
    exam_id = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]

    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("falha simulada nas gravações")

    monkeypatch.setattr(SQLAlchemyReviewStateRepository, "upsert_many", boom)
    assert client.post(f"/users/{uid}/mock-exams/{exam_id}/submit", json={}).status_code == 500

    assert _status(db_engine, exam_id) == "in_progress"
    with create_session_factory(db_engine)() as session:
        assert SQLAlchemyAttemptRepository(session).list_by_mock_exam(exam_id) == []
        assert SQLAlchemyReviewStateRepository(session).list_by_user(uid) == []


def test_start_falha_transitoria_e_refeita_e_esgotada_vira_409(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    uid = _user(client)
    real = SQLAlchemyMockExamRepository.create
    falhas = {"restantes": 1}

    def flaky(self: Any, mock_exam: MockExam) -> Any:
        if falhas["restantes"] > 0:
            falhas["restantes"] -= 1
            raise TransientConflictError("deadlock simulado")
        return real(self, mock_exam)

    monkeypatch.setattr(SQLAlchemyMockExamRepository, "create", flaky)
    assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == 201

    other = _user(client, "Beto")
    falhas["restantes"] = 99
    esgotado = client.post(f"/users/{other}/mock-exams", json={"kind": "full"})
    assert esgotado.status_code == 409
    assert esgotado.json() == {"detail": TOO_MANY_CONCURRENT_REQUESTS_MESSAGE}


# --- Item 4: abandono sob demanda também em /next e /answers ------------------------------


def test_next_libera_estudo_avulso_quando_o_simulado_completo_vence(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    uid = _user(client)
    exam_id = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    locked_ids = {item.question_id for item in _exam(db_engine, exam_id).items}

    clock.advance(timedelta(minutes=91))  # passou do prazo, dentro da carência de 2 min
    while_locked = client.post(f"/users/{uid}/questions/next", json={"n": 20}).json()
    assert locked_ids.isdisjoint({q["id"] for q in while_locked})
    assert _status(db_engine, exam_id) == "in_progress"

    clock.advance(timedelta(minutes=2))  # 93 min: vencido (90 + 2 de carência)
    resp = client.post(f"/users/{uid}/questions/next", json={"n": 3})
    assert resp.status_code == 200 and len(resp.json()) == 3
    assert _status(db_engine, exam_id) == "abandoned"


def test_next_libera_estudo_avulso_quando_o_simulado_de_dominio_passa_de_7_dias(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    uid = _user(client)
    exam_id = client.post(
        f"/users/{uid}/mock-exams", json={"kind": "domain", "domain": "billing_pricing_support"}
    ).json()["id"]
    locked_ids = {item.question_id for item in _exam(db_engine, exam_id).items}

    clock.advance(timedelta(days=6))
    body = client.post(
        f"/users/{uid}/questions/next", json={"n": 20, "domain": "billing_pricing_support"}
    ).json()
    assert locked_ids.isdisjoint({q["id"] for q in body})
    assert len(body) == 6  # 16 no domínio - 10 presas no simulado
    assert _status(db_engine, exam_id) == "in_progress"

    clock.advance(timedelta(days=2))
    body = client.post(
        f"/users/{uid}/questions/next", json={"n": 20, "domain": "billing_pricing_support"}
    ).json()
    assert len(body) == 16
    assert _status(db_engine, exam_id) == "abandoned"


def test_answers_libera_a_questao_quando_o_simulado_vence(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    uid = _user(client)
    created = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()
    exam_id = created["id"]
    qid = created["questions"][0]["id"]
    with create_session_factory(db_engine)() as session:
        SQLAlchemyServedQuestionRepository(session).serve(uid, qid, clock.now())
        session.commit()
    answer = {"question_id": qid, "selected": _gabarito(db_engine)[qid]}

    # INV-17: com o simulado em andamento a questão não pode ser respondida avulsa
    assert client.post(f"/users/{uid}/answers", json=answer).status_code == 409

    clock.advance(timedelta(minutes=93))
    resp = client.post(f"/users/{uid}/answers", json=answer)
    assert resp.status_code == 200 and resp.json()["correct"] is True
    assert _status(db_engine, exam_id) == "abandoned"


def test_abandono_perdido_para_outra_requisicao_nao_vira_409(
    client: TestClient, db_engine: Engine, clock: _MutableClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se outra requisição abandonou o simulado primeiro, `/next` segue normalmente."""
    uid = _user(client)
    exam_id = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    stale = _exam(db_engine, exam_id)
    clock.advance(timedelta(minutes=93))
    assert client.post(f"/users/{uid}/questions/next", json={"n": 1}).status_code == 200

    monkeypatch.setattr(
        SQLAlchemyMockExamRepository, "list_in_progress_by_user", lambda _self, _uid: [stale]
    )
    resp = client.post(f"/users/{uid}/questions/next", json={"n": 1})
    assert resp.status_code == 200


# --- Item 5: abandono ao criar (adaptado dos testes do QA) --------------------------------


@pytest.mark.parametrize(("minutes", "expected"), [(91, 409), (92, 409), (93, 201)])
def test_criar_abandona_o_completo_somente_apos_90_mais_2_minutos(
    client: TestClient, clock: _MutableClock, minutes: int, expected: int
) -> None:
    uid = _user(client)
    first = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()["id"]
    clock.advance(timedelta(minutes=minutes))

    assert client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).status_code == expected

    again = client.post(
        f"/users/{uid}/mock-exams/{first}/submit", json={"finish_mode": "automatic"}
    )
    assert again.status_code == (200 if expected == 409 else 409)


@pytest.mark.parametrize(("days", "expected"), [(6, 409), (8, 201)])
def test_criar_abandona_o_de_dominio_somente_apos_7_dias(
    client: TestClient, clock: _MutableClock, days: int, expected: int
) -> None:
    uid = _user(client)
    body = {"kind": "domain", "domain": "billing_pricing_support"}
    # Com 16 questões no domínio, o 1º prende 10 e o 2º prende as 6 restantes até completar 7 dias
    assert client.post(f"/users/{uid}/mock-exams", json=body).status_code == 201
    assert client.post(f"/users/{uid}/mock-exams", json=body).status_code == 201
    clock.advance(timedelta(days=days))
    assert client.post(f"/users/{uid}/mock-exams", json=body).status_code == expected


def test_submit_de_dominio_passa_de_7_dias_vira_409_e_abandonado(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    uid = _user(client)
    body = {"kind": "domain", "domain": "billing_pricing_support"}
    no_limite = client.post(f"/users/{uid}/mock-exams", json=body).json()["id"]
    clock.advance(timedelta(days=7))  # exatamente 7 dias ainda vale
    assert client.post(f"/users/{uid}/mock-exams/{no_limite}/submit", json={}).status_code == 200

    vencido = client.post(f"/users/{uid}/mock-exams", json=body).json()["id"]
    clock.advance(timedelta(days=7, seconds=1))
    resp = client.post(f"/users/{uid}/mock-exams/{vencido}/submit", json={})
    assert resp.status_code == 409
    assert _status(db_engine, vencido) == "abandoned"
    with create_session_factory(db_engine)() as session:
        assert SQLAlchemyAttemptRepository(session).list_by_mock_exam(vencido) == []


# --- Item 5: resultados exatos, INV-68 e INV-70 ------------------------------------------


def test_resultado_do_simulado_de_dominio_com_valores_exatos(
    client: TestClient, db_engine: Engine
) -> None:
    uid = _user(client)
    created = client.post(
        f"/users/{uid}/mock-exams", json={"kind": "domain", "domain": "billing_pricing_support"}
    ).json()
    gabarito = _gabarito(db_engine)
    ids = [q["id"] for q in created["questions"]]
    assert len(ids) == 10
    answers = {qid: gabarito[qid] for qid in ids[:7]}  # 7 de 10 certas (70.0%)

    resp = client.post(f"/users/{uid}/mock-exams/{created['id']}/submit", json={"answers": answers})

    assert resp.status_code == 200
    result = resp.json()
    assert result["kind"] == "domain"
    assert result["score_pct"] == 70.0
    assert result["estimated_scaled_score"] is None
    assert result["passed"] is None
    assert result["repeated_scored_count"] is None
    assert result["repeated_warning"] is None
    assert result["estimate_warning"] == DOMAIN_ESTIMATE_WARNING_TEXT
    assert result["estimate_warning"] != ESTIMATE_WARNING_TEXT
    assert result["by_domain"] == [
        {
            "domain": "billing_pricing_support",
            "name_pt": result["by_domain"][0]["name_pt"],
            "correct": 7,
            "total": 10,
            "accuracy_pct": 70.0,
            "band": "atencao",
            "low_sample_warning": False,
        }
    ]
    assert all(q["scored"] for q in result["questions"])
    assert [q["correct"] for q in result["questions"]] == [True] * 7 + [False] * 3
    assert client.get(f"/users/{uid}/mock-exams/{created['id']}").json() == result


def test_nota_exata_e_por_dominio_do_completo_com_gabarito_do_banco(
    client: TestClient, db_engine: Engine
) -> None:
    uid = _user(client)
    created = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()
    gabarito = _gabarito(db_engine)
    exam = _exam(db_engine, created["id"])
    answered = [q["id"] for q in created["questions"][:40]]
    answers = {qid: gabarito[qid] for qid in answered}

    result = client.post(
        f"/users/{uid}/mock-exams/{created['id']}/submit", json={"answers": answers}
    ).json()

    scored_ids = set(exam.scored_question_ids)
    certas = len(scored_ids & set(answered))
    # fórmula do ADR-0009 escrita à mão: 100 + 900 * acertos / 50, sobre as 50 pontuadas
    assert result["estimated_scaled_score"] == round(100 + 900 * certas / 50)
    assert result["score_pct"] == round(100 * certas / 50, 2)
    assert result["passed"] is (result["estimated_scaled_score"] >= 700)

    domain_of = {q["id"]: q["domain"] for q in created["questions"]}
    esperado: dict[str, list[int]] = {}
    for qid in scored_ids:
        cell = esperado.setdefault(domain_of[qid], [0, 0])
        cell[1] += 1
        cell[0] += 1 if qid in answers else 0
    por_dominio = {d["domain"]: (d["correct"], d["total"]) for d in result["by_domain"]}
    assert por_dominio == {dom: (c, t) for dom, (c, t) in esperado.items()}
    for item in result["by_domain"]:
        assert item["accuracy_pct"] == round(100 * item["correct"] / item["total"], 2)


def test_nota_maxima_quando_todas_as_pontuadas_estao_certas(
    client: TestClient, db_engine: Engine
) -> None:
    uid = _user(client)
    created = client.post(f"/users/{uid}/mock-exams", json={"kind": "full"}).json()
    gabarito = _gabarito(db_engine)
    answers = {q["id"]: gabarito[q["id"]] for q in created["questions"]}
    result = client.post(
        f"/users/{uid}/mock-exams/{created['id']}/submit", json={"answers": answers}
    ).json()
    assert result["estimated_scaled_score"] == 1000
    assert result["score_pct"] == 100.0
    assert result["passed"] is True
    assert all(d["accuracy_pct"] == 100.0 and d["band"] == "forte" for d in result["by_domain"])


def test_inv_68_mesma_semente_gera_as_mesmas_15_nao_pontuadas(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    start, _ = _use_cases(db_engine, clock)
    ana, beto = _user(client, "Ana"), _user(client, "Beto")

    exam_a, _qs = start.execute(ana, kind="full", seed=42)
    exam_b, _qs = start.execute(beto, kind="full", seed=42)
    exam_c, _qs = start.execute(_user(client, "Caio"), kind="full", seed=43)

    assert len(exam_a.unscored_question_ids) == 15
    assert exam_a.unscored_question_ids == exam_b.unscored_question_ids
    assert exam_a.scored_question_ids == exam_b.scored_question_ids
    assert set(exam_a.unscored_question_ids) != set(exam_c.unscored_question_ids)
    # o marcador fica gravado no banco e não muda depois da criação
    assert _exam(db_engine, exam_a.id).unscored_question_ids == exam_a.unscored_question_ids


def test_inv_70_trocar_o_acerto_de_uma_nao_pontuada_nao_muda_nota_nem_percentual(
    client: TestClient, db_engine: Engine, clock: _MutableClock
) -> None:
    start, submit = _use_cases(db_engine, clock)
    gabarito = _gabarito(db_engine)
    ana, beto = _user(client, "Ana"), _user(client, "Beto")
    exam_a, _qs = start.execute(ana, kind="full", seed=7)
    exam_b, _qs = start.execute(beto, kind="full", seed=7)
    assert exam_a.unscored_question_ids == exam_b.unscored_question_ids

    unscored = exam_a.unscored_question_ids
    base = {qid: gabarito[qid] for qid in exam_a.scored_question_ids[:30]}
    # Ana acerta todas as 15 não pontuadas; Beto não responde nenhuma
    result_a = submit.execute(
        ana, exam_a.id, answers={**base, **{q: gabarito[q] for q in unscored}}
    )
    result_b = submit.execute(beto, exam_b.id, answers=base)

    assert result_a.exam.estimated_scaled_score == result_b.exam.estimated_scaled_score
    assert result_a.exam.estimated_scaled_score == round(100 + 900 * 30 / 50)
    assert result_a.exam.score_pct == result_b.exam.score_pct == 60.0
    assert [(d.domain, d.correct, d.total) for d in result_a.by_domain] == [
        (d.domain, d.correct, d.total) for d in result_b.by_domain
    ]
    # mas o Leitner das não pontuadas é atualizado (INV-23, INV-70)
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyReviewStateRepository(session)
        box_a = {s.question_id: s.box for s in repo.list_by_user(ana)}
        box_b = {s.question_id: s.box for s in repo.list_by_user(beto)}
    assert all(box_a[q] > box_b[q] for q in unscored)
