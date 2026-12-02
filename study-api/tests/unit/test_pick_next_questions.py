"""Testes unitários (TDD) de `pick_next_questions` e `summarize_scored_attempts` (issue #15).

Cobre INV-35, INV-36, INV-37, INV-64, D-08 e D-52 item 2 com 100% de cobertura de ramos.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta

from app.domain.entities import Attempt, Question, ReviewState
from app.domain.exam_spec import DomainId, TopicId
from app.domain.rules import (
    DomainAccuracy,
    pick_next_questions,
    summarize_scored_attempts,
)


def _q(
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
        text=f"Question {qid}?",
        options={"A": "Opt A", "B": "Opt B"},
        correct_keys=("A",),
        multi_select=False,
        explanation="Explicação.",
        why_wrong={"B": "Motivo B"},
        services=("EC2",),
        source_ref="https://docs.aws.amazon.com/ec2/",
        is_active=is_active,
    )


NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def test_revisoes_vencidas_vem_primeiro() -> None:
    questions = [
        _q("q1", domain="cloud_concepts"),
        _q("q2", domain="security_compliance", topic="shared_responsibility"),
        _q("q3", domain="billing_pricing_support", topic="pricing_models"),
    ]
    reviews = [
        ReviewState(user_id="u1", question_id="q3", box=1, due_at=NOW - timedelta(hours=5)),
        ReviewState(user_id="u1", question_id="q2", box=2, due_at=NOW),
        ReviewState(user_id="u1", question_id="q1", box=2, due_at=NOW + timedelta(days=1)),
    ]

    picked = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=reviews,
        n=2,
        now=NOW,
        seed=42,
    )
    assert [q.id for q in picked] == ["q3", "q2"]


def test_sem_revisoes_prioriza_dominio_com_menor_acerto_e_depois_restante() -> None:
    questions = [
        _q("q_strong", domain="cloud_concepts"),
        _q("q_weak", domain="security_compliance", topic="shared_responsibility"),
        _q("q_unseen", domain="billing_pricing_support", topic="pricing_models"),
    ]
    summary = {
        "cloud_concepts": DomainAccuracy(answered=10, correct=9),  # 90%
        "security_compliance": DomainAccuracy(answered=10, correct=4),  # 40%
    }

    picked = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=3,
        now=NOW,
        seed=7,
    )
    # Domínio nunca respondido conta como 0% e vem antes dos demais
    assert [q.id for q in picked] == ["q_unseen", "q_weak", "q_strong"]

    # Também cobre n maior que o disponível quando o aluno tem histórico
    picked_all = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=10,
        now=NOW,
        seed=7,
    )
    assert [q.id for q in picked_all] == ["q_unseen", "q_weak", "q_strong"]


def test_dominio_sem_tentativa_conta_como_zero_e_vem_antes_de_acerto_positivo() -> None:
    questions = [
        _q("q_low", domain="cloud_concepts"),
        _q("q_unseen", domain="cloud_technology_services", topic="compute_services"),
    ]
    summary = {"cloud_concepts": DomainAccuracy(answered=10, correct=1)}  # 10%

    for seed in range(20):
        picked = pick_next_questions(
            questions=questions,
            attempts_summary=summary,
            review_states=[],
            n=1,
            now=NOW,
            seed=seed,
        )
        assert [q.id for q in picked] == ["q_unseen"]


def test_empate_em_zero_por_cento_resolvido_pelo_id_do_dominio() -> None:
    questions = [
        # Ids das questões em ordem contrária à dos domínios, para o desempate não vir dos ids
        _q("q_3_bp", domain="billing_pricing_support", topic="pricing_models"),
        _q("q_1_sc", domain="security_compliance", topic="shared_responsibility"),
        _q("q_2_ct", domain="cloud_technology_services", topic="compute_services"),
        _q("q_0_cc", domain="cloud_concepts"),
    ]
    summary = {
        "security_compliance": DomainAccuracy(answered=5, correct=0),  # 0% com tentativas
        "cloud_concepts": DomainAccuracy(answered=4, correct=2),  # 50%
        "cloud_technology_services": DomainAccuracy(answered=0, correct=0),  # sem tentativa
    }

    # billing (sem tentativa), cloud_technology (answered=0) e security (0/5) empatam em 0%:
    # o desempate é pelo id do domínio, igual para qualquer seed
    for seed in range(20):
        picked = pick_next_questions(
            questions=questions,
            attempts_summary=summary,
            review_states=[],
            n=4,
            now=NOW,
            seed=seed,
        )
        assert [q.id for q in picked] == ["q_3_bp", "q_2_ct", "q_1_sc", "q_0_cc"]


def test_resumo_so_com_answered_zero_equivale_a_usuario_sem_historico() -> None:
    questions = [
        _q("q_cc", domain="cloud_concepts", topic="cloud_benefits"),
        _q("q_sc", domain="security_compliance", topic="shared_responsibility"),
        _q("q_ct", domain="cloud_technology_services", topic="compute_services"),
        _q("q_bp", domain="billing_pricing_support", topic="pricing_models"),
    ]
    zero_summary = {"cloud_concepts": DomainAccuracy(answered=0, correct=0)}

    for seed in range(20):
        with_zero = pick_next_questions(
            questions=questions,
            attempts_summary=zero_summary,
            review_states=[],
            n=4,
            now=NOW,
            seed=seed,
        )
        empty = pick_next_questions(
            questions=questions,
            attempts_summary={},
            review_states=[],
            n=4,
            now=NOW,
            seed=seed,
        )
        assert [q.id for q in with_zero] == [q.id for q in empty]


def test_usuario_novo_distribui_pelos_pesos_do_exam_spec() -> None:
    questions = [
        _q("q_cc", domain="cloud_concepts", topic="cloud_benefits"),
        _q("q_sc", domain="security_compliance", topic="shared_responsibility"),
        _q("q_ct", domain="cloud_technology_services", topic="compute_services"),
        _q("q_bp", domain="billing_pricing_support", topic="pricing_models"),
    ]

    # Com muitas seeds, o domínio de maior peso (34%) deve ser escolhido mais vezes que o de 12%
    counts: Counter[str] = Counter()
    for s in range(400):
        chosen = pick_next_questions(
            questions=questions,
            attempts_summary={},
            review_states=[],
            n=1,
            now=NOW,
            seed=s,
        )
        counts[chosen[0].domain] += 1

    assert counts["cloud_technology_services"] > counts["billing_pricing_support"]
    assert counts["security_compliance"] > counts["billing_pricing_support"]


def test_filtros_de_dominio_e_topico_sao_respeitados() -> None:
    questions = [
        _q("q1", domain="cloud_concepts", topic="cloud_benefits"),
        _q("q2", domain="cloud_concepts", topic="cloud_economics"),
        _q("q3", domain="security_compliance", topic="shared_responsibility"),
    ]

    by_domain = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=5,
        now=NOW,
        seed=1,
        domain="cloud_concepts",
    )
    assert {q.id for q in by_domain} == {"q1", "q2"}

    by_topic = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=5,
        now=NOW,
        seed=1,
        topic="cloud_economics",
    )
    assert [q.id for q in by_topic] == ["q2"]


def test_sem_questoes_disponiveis_ou_n_zero_retorna_lista_vazia() -> None:
    q1 = _q("q1")
    assert (
        pick_next_questions(
            questions=[],
            attempts_summary={},
            review_states=[],
            n=3,
            now=NOW,
            seed=1,
        )
        == []
    )
    assert (
        pick_next_questions(
            questions=[q1],
            attempts_summary={},
            review_states=[],
            n=0,
            now=NOW,
            seed=1,
        )
        == []
    )


def test_n_maior_que_disponivel_e_sem_duplicatas() -> None:
    q1 = _q("q1")
    q2 = _q("q2")
    picked = pick_next_questions(
        questions=[q1, q1, q2],
        attempts_summary={},
        review_states=[],
        n=10,
        now=NOW,
        seed=1,
    )
    assert len(picked) == 2
    assert {q.id for q in picked} == {"q1", "q2"}


def test_nunca_devolve_last_question_id_nem_inativas() -> None:
    questions = [
        _q("q_last"),
        _q("q_inactive", is_active=False),
        _q("q_ok"),
    ]
    picked = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=5,
        now=NOW,
        seed=1,
        last_question_id="q_last",
    )
    assert [q.id for q in picked] == ["q_ok"]


def test_mesma_seed_e_mesmo_now_dao_mesmo_resultado() -> None:
    questions = [
        _q(f"q{i}", domain="cloud_concepts" if i % 2 == 0 else "security_compliance")
        for i in range(12)
    ]
    summary = {"cloud_concepts": DomainAccuracy(answered=5, correct=2)}

    first = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    second = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    assert [q.id for q in first] == [q.id for q in second]


def test_questoes_de_simulado_em_andamento_ficam_fora_e_voltam_depois() -> None:
    questions = [_q("q_mock"), _q("q_free")]

    during_mock = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=5,
        now=NOW,
        seed=1,
        in_progress_mock_question_ids=frozenset({"q_mock"}),
    )
    assert [q.id for q in during_mock] == ["q_free"]

    after_mock = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=5,
        now=NOW,
        seed=1,
        in_progress_mock_question_ids=frozenset(),
    )
    assert {q.id for q in after_mock} == {"q_mock", "q_free"}


def test_d_52_questao_nao_pontuada_nao_altera_prioridade_por_dominio() -> None:
    q_cc = _q("q_cc", domain="cloud_concepts")
    q_sc = _q("q_sc", domain="security_compliance", topic="shared_responsibility")
    questions = [q_cc, q_sc]

    attempts = [
        # Pontuada em cloud_concepts: errou (0%)
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q_cc",
            selected=("B",),
            correct=False,
            answered_at=NOW - timedelta(days=2),
            scored=True,
        ),
        # Pontuada em security_compliance: acertou (100%)
        Attempt(
            id="a2",
            user_id="u1",
            question_id="q_sc",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=2),
            scored=True,
        ),
        # Três NÃO pontuadas erradas em security_compliance (não devem contar!)
        Attempt(
            id="a3",
            user_id="u1",
            question_id="q_sc",
            selected=("B",),
            correct=False,
            answered_at=NOW - timedelta(days=1),
            mock_exam_id="m1",
            scored=False,
        ),
        Attempt(
            id="a4",
            user_id="u1",
            question_id="q_sc",
            selected=("B",),
            correct=False,
            answered_at=NOW - timedelta(days=1),
            mock_exam_id="m1",
            scored=False,
        ),
        # Tentativa de questão inexistente no catálogo é ignorada defensivamente
        Attempt(
            id="a5",
            user_id="u1",
            question_id="q_deleted",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=1),
            scored=True,
        ),
    ]

    summary = summarize_scored_attempts(attempts, questions)
    assert summary["cloud_concepts"] == DomainAccuracy(answered=1, correct=0)
    assert summary["security_compliance"] == DomainAccuracy(answered=1, correct=1)
    assert summary["cloud_concepts"].accuracy == 0.0
    assert DomainAccuracy(answered=0, correct=0).accuracy == 0.0

    picked = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=2,
        now=NOW,
        seed=1,
    )
    assert [q.id for q in picked] == ["q_cc", "q_sc"]


def test_determinismo_independente_da_ordem_de_entrada() -> None:
    questions = [
        _q(f"q{i:02d}", domain="cloud_concepts" if i % 2 == 0 else "security_compliance")
        for i in range(12)
    ]
    permuted = list(reversed(questions))
    summary = {"cloud_concepts": DomainAccuracy(answered=5, correct=2)}

    # Com histórico
    res_a = pick_next_questions(
        questions=questions,
        attempts_summary=summary,
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    res_b = pick_next_questions(
        questions=permuted,
        attempts_summary=summary,
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    assert [q.id for q in res_a] == [q.id for q in res_b]

    # Sem histórico (aluno novo, ponderado pelos pesos do exam_spec)
    new_a = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    new_b = pick_next_questions(
        questions=permuted,
        attempts_summary={},
        review_states=[],
        n=6,
        now=NOW,
        seed=99,
    )
    assert [q.id for q in new_a] == [q.id for q in new_b]


def test_summarize_scored_attempts_inclui_tentativa_em_questao_inativa() -> None:
    q_active = _q("q_active", domain="cloud_concepts", is_active=True)
    q_inactive = _q("q_inactive", domain="cloud_concepts", is_active=False)

    attempts = [
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q_active",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=2),
            scored=True,
        ),
        Attempt(
            id="a2",
            user_id="u1",
            question_id="q_inactive",
            selected=("B",),
            correct=False,
            answered_at=NOW - timedelta(days=1),
            scored=True,
        ),
    ]

    summary = summarize_scored_attempts(attempts, [q_active, q_inactive])
    assert summary["cloud_concepts"] == DomainAccuracy(answered=2, correct=1)
    assert summary["cloud_concepts"].accuracy == 0.5


def test_revisao_com_due_at_igual_a_now_e_considerada_vencida() -> None:
    q_due_exact = _q("q_due_exact", domain="billing_pricing_support", topic="pricing_models")
    q_weak_other = _q("q_weak_other", domain="cloud_concepts")
    summary = {
        "cloud_concepts": DomainAccuracy(answered=10, correct=1),  # 10% (domínio mais fraco)
        "billing_pricing_support": DomainAccuracy(answered=10, correct=10),  # 100%
    }
    reviews = [
        ReviewState(user_id="u1", question_id="q_due_exact", box=1, due_at=NOW),
    ]

    picked = pick_next_questions(
        questions=[q_weak_other, q_due_exact],
        attempts_summary=summary,
        review_states=reviews,
        n=1,
        now=NOW,
        seed=1,
    )
    assert [q.id for q in picked] == ["q_due_exact"]


def test_mais_revisoes_vencidas_que_n_corta_exatamente_em_n() -> None:
    questions = [_q(f"q{i}") for i in range(1, 5)]
    reviews = [
        ReviewState(user_id="u1", question_id="q4", box=1, due_at=NOW - timedelta(hours=1)),
        ReviewState(user_id="u1", question_id="q2", box=1, due_at=NOW - timedelta(hours=4)),
        ReviewState(user_id="u1", question_id="q3", box=1, due_at=NOW - timedelta(hours=3)),
        ReviewState(user_id="u1", question_id="q1", box=1, due_at=NOW - timedelta(hours=2)),
    ]

    picked = pick_next_questions(
        questions=questions,
        attempts_summary={},
        review_states=reviews,
        n=2,
        now=NOW,
        seed=42,
    )
    assert [q.id for q in picked] == ["q2", "q3"]
