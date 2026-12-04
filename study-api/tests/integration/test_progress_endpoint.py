"""Testes de integração de `GET /users/{user_id}/progress` (issue #22).

Cobre RF-11, RF-12, RF-28, RF-30, RF-32, RN-10, D-05, D-06, D-19, D-49, D-52, D-53,
INV-03, INV-38, INV-39, INV-40, INV-52, INV-57, INV-60, INV-62, INV-66, INV-69 e INV-73.
"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.api.schemas import FORBIDDEN_PUBLIC_FIELDS, FORBIDDEN_UNSCORED_FIELDS
from app.domain.entities import Attempt, MockExam, MockExamItem, ReviewState
from app.domain.exam_spec import DOMAIN_IDS, TOPICS
from app.domain.rules import INSUFFICIENT_DATA_MESSAGE
from app.infrastructure.db import create_db_engine
from app.infrastructure.seed import DEFAULT_SEED_PATH
from app.main import create_app


class MutableClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: int) -> None:
        self.current += timedelta(**kwargs)


def _make_client(
    tmp_path: Path,
    clock: MutableClock,
    *,
    db_name: str = "progress.db",
) -> tuple[TestClient, Any]:
    engine = create_db_engine(f"sqlite:///{tmp_path / db_name}")
    app = create_app(
        engine=engine,
        clock=clock,
        seed_path=DEFAULT_SEED_PATH,
        load_seed_on_startup=True,
    )
    return TestClient(app), app


def _create_user(
    client: TestClient,
    name: str = "Aluno Progresso",
    *,
    exam_date: str | None = None,
) -> str:
    payload: dict[str, Any] = {"name": name, "level": "iniciante"}
    if exam_date is not None:
        payload["exam_date"] = exam_date
    resp = client.post("/users", json=payload)
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


def _selected(correct: bool) -> tuple[str, ...]:
    # Os agregados só leem `correct`; `selected` acompanha o resultado para os dados ficarem
    # coerentes (A quando certa, Z quando errada).
    return ("A",) if correct else ("Z",)


def _collect_keys(obj: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            keys.update(_collect_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            keys.update(_collect_keys(item))
    return keys


def test_progresso_usuario_novo_e_inexistente(tmp_path: Path) -> None:
    clock = MutableClock(datetime(2026, 11, 29, 15, 0, tzinfo=UTC))
    client, _ = _make_client(tmp_path, clock, db_name="new_user.db")

    with client:
        assert client.get("/users/nao-existe/progress").status_code == 404

        user_id = _create_user(client, name="Novo Aluno")
        resp = client.get(f"/users/{user_id}/progress")
        assert resp.status_code == 200, resp.text
        data = resp.json()

        assert data["user_id"] == user_id
        assert data["total_answered"] == 0
        assert data["overall_accuracy_pct"] is None
        assert data["mock_pass_rate_pct"] is None
        assert data["days_to_exam"] is None
        assert data["exam_date_passed"] is False
        assert data["readiness"] == "inicial"
        assert data["weak_points"] == []
        assert data["weak_points_message"] == INSUFFICIENT_DATA_MESSAGE
        assert data["due_reviews_count"] == 0
        assert data["due_reviews_preview"] == []
        assert data["active_mock_exam"] is None
        assert data["mock_history"] == []
        assert data["server_time"] == clock.now().isoformat().replace("+00:00", "Z")

        # INV-38: todos os 4 domínios presentes com 0 respondidas
        assert [d["domain"] for d in data["by_domain"]] == list(DOMAIN_IDS)
        assert all(d["answered"] == 0 and d["accuracy_pct"] == 0.0 for d in data["by_domain"])
        assert len(data["by_topic"]) == len(TOPICS)
        assert all(
            t["answered"] == 0 and t["avg_response_time_seconds"] is None for t in data["by_topic"]
        )


def test_progresso_dias_ate_a_prova_hoje_futura_e_passada(tmp_path: Path) -> None:
    # 2026-11-29 15:00 UTC = 2026-11-29 12:00 America/Sao_Paulo
    clock = MutableClock(datetime(2026, 11, 29, 15, 0, tzinfo=UTC))
    client, _ = _make_client(tmp_path, clock, db_name="exam_dates.db")

    with client:
        today_str = date(2026, 11, 29).isoformat()
        future_str = date(2026, 12, 14).isoformat()

        u_today = _create_user(client, name="Prova Hoje", exam_date=today_str)
        u_future = _create_user(client, name="Prova Futura", exam_date=future_str)

        p_today = client.get(f"/users/{u_today}/progress").json()
        assert p_today["days_to_exam"] == 0
        assert p_today["exam_date_passed"] is False

        p_future = client.get(f"/users/{u_future}/progress").json()
        assert p_future["days_to_exam"] == 15
        assert p_future["exam_date_passed"] is False

        # Avança 2 dias -> prova de u_today ficou no passado (INV-39)
        clock.advance(days=2)
        p_passed = client.get(f"/users/{u_today}/progress").json()
        assert p_passed["days_to_exam"] is None
        assert p_passed["exam_date_passed"] is True


def test_progresso_pontos_fracos_limites_e_ordenacao(tmp_path: Path) -> None:
    clock = MutableClock(datetime(2026, 11, 29, 15, 0, tzinfo=UTC))
    client, app = _make_client(tmp_path, clock, db_name="weak_points.db")

    with client:
        user_id = _create_user(client, name="Limites Pontos Fracos")

        # Coleta questões reais por tópico/domínio do seed
        with app.state.uow_factory() as uow:
            questions = uow.questions.list_active()
            q_by_topic: dict[str, str] = {}
            q_by_domain: dict[str, list[str]] = {}
            for q in questions:
                q_by_topic.setdefault(q.topic, q.id)
                q_by_domain.setdefault(q.domain, []).append(q.id)

            # Tópico cloud_benefits: apenas 2 respostas erradas -> abaixo do mínimo (3)
            for i in range(2):
                uow.attempts.add(
                    Attempt(
                        id=f"att-t11-{i}",
                        user_id=user_id,
                        question_id=q_by_topic["cloud_benefits"],
                        selected=_selected(False),
                        correct=False,
                        answered_at=clock.now(),
                        scored=True,
                    )
                )
            uow.commit()

        p_insuf = client.get(f"/users/{user_id}/progress").json()
        assert p_insuf["weak_points"] == []
        assert p_insuf["weak_points_message"] == INSUFFICIENT_DATA_MESSAGE

        # Adiciona:
        # - cloud_benefits: 3ª resposta errada (0% em 3) -> ponto fraco
        # - cloud_design_principles: 10 respostas, 7 certas (70.0% exato) -> NÃO é ponto fraco
        # - shared_responsibility: 3 respostas, 2 certas (66.67% < 70%) -> ponto fraco
        # - security_governance_compliance: 3 respostas, 1 certa (33.33%) -> ponto fraco
        # - domínio billing_pricing_support: 9 respostas (< 10) -> NÃO entra como domínio
        # - domínio cloud_technology_services: 10 respostas, 5 certas (50%) -> ENTRA como domínio
        with app.state.uow_factory() as uow:
            uow.attempts.add(
                Attempt(
                    id="att-t11-2",
                    user_id=user_id,
                    question_id=q_by_topic["cloud_benefits"],
                    selected=_selected(False),
                    correct=False,
                    answered_at=clock.now(),
                    scored=True,
                )
            )
            for i in range(10):
                uow.attempts.add(
                    Attempt(
                        id=f"att-t12-{i}",
                        user_id=user_id,
                        question_id=q_by_topic["cloud_design_principles"],
                        selected=_selected(i < 7),
                        correct=(i < 7),
                        answered_at=clock.now(),
                        scored=True,
                    )
                )
            for i in range(3):
                uow.attempts.add(
                    Attempt(
                        id=f"att-t21-{i}",
                        user_id=user_id,
                        question_id=q_by_topic["shared_responsibility"],
                        selected=_selected(i < 2),
                        correct=(i < 2),
                        answered_at=clock.now(),
                        scored=True,
                    )
                )
            for i in range(3):
                uow.attempts.add(
                    Attempt(
                        id=f"att-t22-{i}",
                        user_id=user_id,
                        question_id=q_by_topic["security_governance_compliance"],
                        selected=_selected(i < 1),
                        correct=(i < 1),
                        answered_at=clock.now(),
                        scored=True,
                    )
                )
            # 9 respostas em billing_pricing_support (< 10 -> domínio não entra)
            for idx, top in enumerate(
                (
                    "pricing_models",
                    "billing_budget_cost_tools",
                    "technical_resources_support",
                )
            ):
                for j in range(3):
                    uow.attempts.add(
                        Attempt(
                            id=f"att-b-{idx}-{j}",
                            user_id=user_id,
                            question_id=q_by_topic[top],
                            selected=_selected(j < 2),
                            correct=(j < 2),
                            answered_at=clock.now(),
                            scored=True,
                        )
                    )
            # 10 respostas em cloud_technology_services distribuídas em 5 tópicos (2 cada ->
            # nenhum tópico atinge 3 respostas, mas o domínio atinge 10 com 50.0% e entra!)
            tech_topics = (
                "deploy_operate_methods",
                "global_infrastructure",
                "compute_services",
                "database_services",
                "network_services",
            )
            tech_correct_flags = (
                True,
                False,
                True,
                False,
                True,
                False,
                True,
                False,
                True,
                False,
            )
            for idx, is_ok in enumerate(tech_correct_flags):
                uow.attempts.add(
                    Attempt(
                        id=f"att-tech-{idx}",
                        user_id=user_id,
                        question_id=q_by_topic[tech_topics[idx // 2]],
                        selected=_selected(is_ok),
                        correct=is_ok,
                        answered_at=clock.now(),
                        scored=True,
                    )
                )
            uow.commit()

        p_weak = client.get(f"/users/{user_id}/progress").json()
        assert p_weak["weak_points_message"] is None
        # Corte em no máximo 3, ordenados do pior ao melhor:
        # cloud_benefits (0.0%), security_governance_compliance (33.33%),
        # cloud_technology_services (50.0%)
        wps = p_weak["weak_points"]
        assert len(wps) == 3
        assert [(w["kind"], w["id"], w["accuracy_pct"]) for w in wps] == [
            ("topic", "cloud_benefits", 0.0),
            ("topic", "security_governance_compliance", 33.33),
            ("domain", "cloud_technology_services", 50.0),
        ]
        # billing_pricing_support com 9 respostas não aparece como ponto fraco de domínio
        assert not any(w["kind"] == "domain" and w["id"] == "billing_pricing_support" for w in wps)
        # tópico cloud_design_principles com exatamente 70% não entra
        assert not any(w["id"] == "cloud_design_principles" for w in wps)


def test_progresso_nao_pontuadas_tempo_medio_e_previa_revisao(tmp_path: Path) -> None:
    clock = MutableClock(datetime(2026, 11, 29, 15, 0, tzinfo=UTC))
    client, app = _make_client(tmp_path, clock, db_name="unscored_timing_reviews.db")

    with client:
        user_id = _create_user(client, name="Aluno Misto")

        # 1) Estudo avulso em 2 questões de cloud_benefits com tempos 10s e 30s -> média 20s
        r_next = client.post(
            f"/users/{user_id}/questions/next",
            json={"n": 2, "topic": "cloud_benefits"},
        )
        assert r_next.status_code == 200
        served_qs = r_next.json()
        assert len(served_qs) == 2

        with app.state.uow_factory() as uow:
            q0 = uow.questions.get_by_id(served_qs[0]["id"])
            q1 = uow.questions.get_by_id(served_qs[1]["id"])
            assert q0 is not None and q1 is not None
            correct_0 = list(q0.correct_keys)
            correct_1 = list(q1.correct_keys)

        clock.advance(seconds=10)
        assert (
            client.post(
                f"/users/{user_id}/answers",
                json={"question_id": served_qs[0]["id"], "selected": correct_0},
            ).status_code
            == 200
        )

        clock.advance(seconds=20)  # total 30s desde served_at para q1
        assert (
            client.post(
                f"/users/{user_id}/answers",
                json={"question_id": served_qs[1]["id"], "selected": correct_1},
            ).status_code
            == 200
        )

        # 2) Injeta 1 tentativa NÃO pontuada errada no tópico 1.1 (sem tempo de resposta).
        # Desde o PR #90 só tentativa de simulado pode ser não pontuada, então ela pertence
        # a um simulado completo finalizado em que a questão é item com scored=False.
        with app.state.uow_factory() as uow:
            uow.mock_exams.create(
                MockExam(
                    id="m-unscored",
                    user_id=user_id,
                    kind="full",
                    items=(MockExamItem(position=1, question_id=served_qs[0]["id"], scored=False),),
                    started_at=clock.now() - timedelta(minutes=10),
                )
            )
            uow.mock_exams.finish(
                "m-unscored",
                finish_mode="manual",
                finished_at=clock.now(),
                score_pct=0.0,
                estimated_scaled_score=100,
                repeated_scored_count=0,
            )
            uow.attempts.add(
                Attempt(
                    id="att-unscored-1",
                    user_id=user_id,
                    question_id=served_qs[0]["id"],
                    selected=("Z",),
                    correct=False,
                    answered_at=clock.now(),
                    mock_exam_id="m-unscored",
                    scored=False,
                    response_time_seconds=None,
                )
            )
            # 3) Cria 7 revisões vencidas + 1 futura (INV-62: contagem 7, prévia 5)
            all_qs = uow.questions.list_active()[:8]
            for idx, q in enumerate(all_qs[:7]):
                uow.review_states.upsert(
                    ReviewState(
                        user_id=user_id,
                        question_id=q.id,
                        box=1,
                        due_at=clock.now() - timedelta(hours=7 - idx),
                    )
                )
            uow.review_states.upsert(
                ReviewState(
                    user_id=user_id,
                    question_id=all_qs[7].id,
                    box=2,
                    due_at=clock.now() + timedelta(days=2),
                )
            )
            uow.commit()

        data = client.get(f"/users/{user_id}/progress").json()

        # RN-10 / D-52 item 2:
        # - total_answered conta todas (2 avulsas pontuadas + 1 não pontuada = 3)
        assert data["total_answered"] == 3
        # - overall_accuracy_pct usa só pontuadas (2/2 = 100%)
        assert data["overall_accuracy_pct"] == 100.0
        # - by_domain usa só pontuadas (cloud_concepts: 2/2 = 100%)
        dom_cc = next(d for d in data["by_domain"] if d["domain"] == "cloud_concepts")
        assert dom_cc["answered"] == 2
        assert dom_cc["correct"] == 2
        assert dom_cc["accuracy_pct"] == 100.0
        # - by_topic inclui não pontuadas (cloud_benefits: 3 respondidas, 2 certas = 66.67%)
        #   e média de tempo considera apenas estudo avulso com tempo ((10 + 30) / 2 = 20.0)
        top_cb = next(t for t in data["by_topic"] if t["topic"] == "cloud_benefits")
        assert top_cb["answered"] == 3
        assert top_cb["correct"] == 2
        assert top_cb["accuracy_pct"] == 66.67
        assert top_cb["avg_response_time_seconds"] == 20.0
        # - ponto fraco por tópico reflete a não pontuada (66.67% < 70% em 3 respostas!)
        assert any(
            w["kind"] == "topic" and w["id"] == "cloud_benefits" for w in data["weak_points"]
        )

        # INV-62: 7 vencidas -> due_reviews_count == 7 e prévia com 5 itens sem texto nem proibidos
        assert data["due_reviews_count"] == 7
        assert len(data["due_reviews_preview"]) == 5
        for item in data["due_reviews_preview"]:
            assert set(item.keys()) == {"question_id", "domain", "topic", "due_at"}


def test_progresso_historico_simulados_taxa_aprovacao_rf32_e_isolamento(tmp_path: Path) -> None:
    clock = MutableClock(datetime(2026, 11, 29, 12, 0, tzinfo=UTC))
    client, app = _make_client(tmp_path, clock, db_name="mocks_and_isolation.db")

    with client:
        user_a = _create_user(client, name="Aluno A")
        user_b = _create_user(client, name="Aluno B")

        with app.state.uow_factory() as uow:
            correct_map = {q.id: list(q.correct_keys) for q in uow.questions.list_active()}

        # Simulado 1 (completo, aprovado: acerta todas)
        m1 = client.post(f"/users/{user_a}/mock-exams", json={"kind": "full"}).json()
        clock.advance(minutes=10)
        m1_res = client.post(
            f"/users/{user_a}/mock-exams/{m1['id']}/submit",
            json={
                "answers": {q["id"]: correct_map[q["id"]] for q in m1["questions"]},
                "finish_mode": "manual",
            },
        ).json()
        assert m1_res["passed"] is True
        assert m1_res["repeated_scored_count"] == 0
        assert m1_res["repeated_warning"] is None

        # Simulado 2 (completo, aprovado: com 130 questões, 2º simulado completo não repete nada)
        clock.advance(minutes=5)
        m2 = client.post(f"/users/{user_a}/mock-exams", json={"kind": "full"}).json()
        clock.advance(minutes=10)
        m2_res = client.post(
            f"/users/{user_a}/mock-exams/{m2['id']}/submit",
            json={
                "answers": {q["id"]: correct_map[q["id"]] for q in m2["questions"]},
                "finish_mode": "manual",
            },
        ).json()
        assert m2_res["passed"] is True
        assert m2_res["repeated_scored_count"] == 0
        assert m2_res["repeated_warning"] is None

        # Simulado 3 (completo, reprovado: tudo em branco -> 0%, 50 repetidas -> aviso RF-32)
        clock.advance(minutes=5)
        m3 = client.post(f"/users/{user_a}/mock-exams", json={"kind": "full"}).json()
        clock.advance(minutes=10)
        m3_res = client.post(
            f"/users/{user_a}/mock-exams/{m3['id']}/submit",
            json={"answers": {}, "finish_mode": "manual"},
        ).json()
        assert m3_res["passed"] is False
        assert m3_res["repeated_scored_count"] == 50
        assert m3_res["repeated_warning"] == "estimativa menos confiável: questões repetidas"

        # Simulado 4 (domínio, finalizado: não entra na taxa de aprovação e não tem aviso RF-32)
        clock.advance(minutes=5)
        m4 = client.post(
            f"/users/{user_a}/mock-exams",
            json={"kind": "domain", "domain": "cloud_concepts"},
        ).json()
        clock.advance(minutes=5)
        m4_res = client.post(
            f"/users/{user_a}/mock-exams/{m4['id']}/submit",
            json={"answers": {}, "finish_mode": "manual"},
        ).json()
        assert m4_res["passed"] is None

        # Simulado 5 (completo, abandonado: avança 95 min sem submeter)
        clock.advance(minutes=5)
        client.post(f"/users/{user_a}/mock-exams", json={"kind": "full"})
        clock.advance(minutes=95)

        # Simulado 6 (completo, em andamento: deve aparecer em active_mock_exam)
        m6 = client.post(f"/users/{user_a}/mock-exams", json={"kind": "full"}).json()

        prog_a = client.get(f"/users/{user_a}/progress").json()

        # INV-57: 2 aprovados / 3 completos finalizados = 66.67% (domínio e abandonado fora)
        assert prog_a["mock_pass_rate_pct"] == 66.67

        # D-49 + INV-69: simulado em andamento com deadline_at, sem marcador `scored`
        assert prog_a["active_mock_exam"] is not None
        assert prog_a["active_mock_exam"]["id"] == m6["id"]
        assert prog_a["active_mock_exam"]["deadline_at"] == m6["deadline_at"]

        # RF-30 + RF-32 + INV-60 + INV-73: histórico dos 4 finalizados (mais recente ao mais antigo)
        history = prog_a["mock_history"]
        assert [h["id"] for h in history] == [m4["id"], m3["id"], m2["id"], m1["id"]]

        # Domínio sem nota estimada, sem passed, sem aviso RF-32
        assert history[0]["kind"] == "domain"
        assert history[0]["estimated_scaled_score"] is None
        assert history[0]["estimate_warning"] is None
        assert history[0]["passed"] is None
        assert history[0]["repeated_scored_count"] is None
        assert history[0]["repeated_warning"] is None

        # Completos com mesmos valores de RF-32 gravados no resultado
        assert history[1]["estimated_scaled_score"] == m3_res["estimated_scaled_score"]
        assert history[1]["passed"] is False
        assert history[1]["repeated_scored_count"] == m3_res["repeated_scored_count"]
        assert history[1]["repeated_warning"] == m3_res["repeated_warning"]
        assert history[1]["estimate_warning"]

        assert history[2]["estimated_scaled_score"] == m2_res["estimated_scaled_score"]
        assert history[2]["passed"] is True
        assert history[2]["repeated_scored_count"] == m2_res["repeated_scored_count"]
        assert history[2]["repeated_warning"] == m2_res["repeated_warning"]

        assert history[3]["estimated_scaled_score"] == m1_res["estimated_scaled_score"]
        assert history[3]["passed"] is True
        assert history[3]["repeated_scored_count"] == m1_res["repeated_scored_count"]
        assert history[3]["repeated_warning"] == m1_res["repeated_warning"]

        # INV-10 + INV-69: varredura do JSON bruto sem campos proibidos nem marcador não pontuada
        all_keys = _collect_keys(prog_a)
        assert all_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
        assert all_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)

        # Isolamento: Aluno B não vê nada do Aluno A
        prog_b = client.get(f"/users/{user_b}/progress").json()
        assert prog_b["total_answered"] == 0
        assert prog_b["mock_history"] == []
        assert prog_b["active_mock_exam"] is None
        assert prog_b["mock_pass_rate_pct"] is None
