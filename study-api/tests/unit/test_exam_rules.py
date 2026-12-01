"""Testes unitários (TDD) das regras de simulado, correção, nota e prontidão (issue #17).

Cobre INV-13, INV-14, INV-24, INV-26, INV-31, INV-40, INV-52, INV-55, INV-59,
INV-67, INV-68, INV-70 e INV-73 com 100% de cobertura de ramos.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.entities import Attempt, MockExamItem, Question
from app.domain.errors import ConflictError, ValidationError
from app.domain.exam_spec import DOMAIN_IDS, DOMAINS, DomainId, TopicId
from app.domain.rules import (
    DOMAIN_MOCK_EXAM_SIZE,
    DomainAccuracy,
    detect_weak_points,
    evaluate_domain_band,
    evaluate_full_mock_exam,
    full_mock_exam_targets,
    grade,
    mock_exam_composition,
    readiness,
    repeated_questions_warning,
    score_exam,
    select_mock_exam_items,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
OFFICIAL_WEIGHTS = {d.id: d.weight for d in DOMAINS}


def _q(
    qid: str,
    *,
    domain: DomainId = "cloud_concepts",
    topic: TopicId = "cloud_benefits",
    correct_keys: tuple[str, ...] = ("A",),
    multi_select: bool = False,
    is_active: bool = True,
) -> Question:
    return Question(
        id=qid,
        domain=domain,
        topic=topic,
        difficulty="easy",
        text=f"Question {qid}?",
        options={"A": "A", "B": "B", "C": "C", "D": "D", "E": "E"},
        correct_keys=correct_keys,
        multi_select=multi_select,
        explanation="Explicação.",
        why_wrong={k: f"Errada {k}" for k in ("A", "B", "C", "D", "E") if k not in correct_keys},
        services=("EC2",),
        source_ref="https://docs.aws.amazon.com/ec2/",
        is_active=is_active,
    )


def _make_full_bank(extra_per_domain: int = 0) -> list[Question]:
    plan: list[tuple[DomainId, TopicId, int]] = [
        ("cloud_concepts", "cloud_benefits", 16 + extra_per_domain),
        ("security_compliance", "shared_responsibility", 19 + extra_per_domain),
        ("cloud_technology_services", "compute_services", 22 + extra_per_domain),
        ("billing_pricing_support", "pricing_models", 8 + extra_per_domain),
    ]
    result: list[Question] = []
    for dom, top, count in plan:
        for i in range(count):
            result.append(_q(f"{dom}_{i}", domain=dom, topic=top))
    return result


# --- INV-24 / INV-67: mock_exam_composition e full_mock_exam_targets ------------------


def test_inv_24_composicao_com_pesos_oficiais_totais_pequenos_e_pesos_iguais() -> None:
    comp_65 = mock_exam_composition(65, OFFICIAL_WEIGHTS)
    assert sum(comp_65.values()) == 65

    assert sum(mock_exam_composition(1, OFFICIAL_WEIGHTS).values()) == 1
    assert sum(mock_exam_composition(3, OFFICIAL_WEIGHTS).values()) == 3
    assert mock_exam_composition(0, OFFICIAL_WEIGHTS) == {d: 0 for d in OFFICIAL_WEIGHTS}

    equal = {"a": 25, "b": 25, "c": 25, "d": 25}
    comp_eq = mock_exam_composition(3, equal)
    assert sum(comp_eq.values()) == 3
    # Desempate determinístico por id de domínio
    assert comp_eq == {"a": 1, "b": 1, "c": 1, "d": 0}
    # Desempate por maior peso quando os restos empatam (50 vs 50 -> peso 75 leva a vaga)
    assert mock_exam_composition(2, {"a": 25, "b": 75}) == {"a": 0, "b": 2}


def test_inv_24_validacoes_de_composicao() -> None:
    with pytest.raises(ValidationError):
        mock_exam_composition(-1, OFFICIAL_WEIGHTS)
    with pytest.raises(ValidationError):
        mock_exam_composition(10, {})
    with pytest.raises(ValidationError):
        mock_exam_composition(10, {"a": 0, "b": 100})
    # Pesos que não somam 100 são rejeitados (política documentada, INV-51)
    with pytest.raises(ValidationError):
        mock_exam_composition(10, {"a": 50, "b": 40})


def test_inv_67_d_57_composicao_do_simulado_completo_50_mais_15() -> None:
    scored, unscored, total = full_mock_exam_targets()
    assert scored == {
        "cloud_concepts": 12,
        "security_compliance": 15,
        "cloud_technology_services": 17,
        "billing_pricing_support": 6,
    }
    assert unscored == {
        "cloud_concepts": 4,
        "security_compliance": 4,
        "cloud_technology_services": 5,
        "billing_pricing_support": 2,
    }
    assert total == {
        "cloud_concepts": 16,
        "security_compliance": 19,
        "cloud_technology_services": 22,
        "billing_pricing_support": 8,
    }
    assert sum(scored.values()) == 50
    assert sum(unscored.values()) == 15
    assert sum(total.values()) == 65


# --- INV-26, INV-59, INV-67, INV-68: select_mock_exam_items ---------------------------


def test_inv_26_inv_67_inv_68_selecao_simulado_completo_deterministica() -> None:
    bank = _make_full_bank(extra_per_domain=4)
    # Adiciona uma questão inativa que nunca deve entrar
    bank.append(_q("inactive_1", is_active=False))
    attempts = [
        Attempt(
            id="a1",
            user_id="u1",
            question_id="cloud_concepts_0",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=1),
            scored=True,
        ),
        Attempt(
            id="a1_older",
            user_id="u1",
            question_id="cloud_concepts_0",
            selected=("B",),
            correct=False,
            answered_at=NOW - timedelta(days=5),
            scored=True,
        ),
        Attempt(
            id="a2",
            user_id="u1",
            question_id="cloud_concepts_1",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=10),
            scored=True,
        ),
    ]

    first = select_mock_exam_items(bank, attempts, kind="full", seed=123)
    second = select_mock_exam_items(bank, attempts, kind="full", seed=123)

    assert first == second
    assert len(first) == 65
    assert len({i.question_id for i in first}) == 65
    assert "inactive_1" not in {i.question_id for i in first}
    assert sum(1 for i in first if i.scored) == 50
    assert sum(1 for i in first if not i.scored) == 15
    assert [i.position for i in first] == list(range(1, 66))
    # Questão vista ontem fica por último quando há 18 nunca vistas + 1 vista há 10 dias
    assert "cloud_concepts_0" not in {i.question_id for i in first}


def test_inv_59_excecao_do_completo_usa_deprioritized_so_quando_faltam_livres() -> None:
    bank = _make_full_bank(extra_per_domain=0)  # Exatamente 65 questões
    locked_in_domain_mock = frozenset({"cloud_concepts_0", "cloud_concepts_1"})

    items = select_mock_exam_items(
        bank,
        [],
        kind="full",
        seed=7,
        deprioritized_question_ids=locked_in_domain_mock,
    )
    assert len(items) == 65
    assert locked_in_domain_mock.issubset({i.question_id for i in items})

    # Com banco insuficiente (< 16 em cloud_concepts), lança ConflictError
    with pytest.raises(ConflictError):
        select_mock_exam_items(bank[1:], [], kind="full", seed=7)


def test_d_51_simulado_de_dominio_10_questoes_todas_pontuadas_ou_todas_disponiveis() -> None:
    bank = _make_full_bank()
    items = select_mock_exam_items(
        bank,
        [],
        kind="domain",
        domain="cloud_concepts",
        seed=10,
        excluded_question_ids=frozenset({"cloud_concepts_0"}),
    )
    assert len(items) == DOMAIN_MOCK_EXAM_SIZE == 10
    assert all(i.scored for i in items)
    assert "cloud_concepts_0" not in {i.question_id for i in items}

    # Domínio com menos de 10 questões (billing tem 8) devolve todas as 8
    small = select_mock_exam_items(
        bank,
        [],
        kind="domain",
        domain="billing_pricing_support",
        seed=10,
    )
    assert len(small) == 8
    assert all(i.scored for i in small)

    with pytest.raises(ValidationError):
        select_mock_exam_items(bank, [], kind="domain", domain=None, seed=10)


# --- INV-13 / INV-14: grade -----------------------------------------------------------


def test_inv_13_grade_unica_multipla_ordem_duplicatas_vazia_e_chave_invalida() -> None:
    q_single = _q("qs", correct_keys=("B",), multi_select=False)
    assert grade(q_single, ["B"]) is True
    assert grade(q_single, ["A"]) is False
    assert grade(q_single, []) is False

    q_multi = _q("qm", correct_keys=("A", "C"), multi_select=True)
    assert grade(q_multi, ["A", "C"]) is True
    assert grade(q_multi, ["C", "A"]) is True  # ordem irrelevante
    assert grade(q_multi, ["C", "A", "A"]) is True  # duplicatas tratadas
    assert grade(q_multi, ["A"]) is False  # sem nota parcial
    assert grade(q_multi, ["A", "C", "D"]) is False

    with pytest.raises(ValidationError):
        grade(q_single, ["Z"])


# --- INV-31 / INV-55 / INV-70: score_exam, faixa por domínio e não pontuadas ----------


def test_inv_31_score_exam_limites_arredondamento_e_erros() -> None:
    zero = score_exam(0, 50)
    assert zero.score_pct == 0.0
    assert zero.estimated_scaled_score == 100
    assert zero.passed is False

    full = score_exam(50, 50)
    assert full.score_pct == 100.0
    assert full.estimated_scaled_score == 1000
    assert full.passed is True

    passing = score_exam(34, 50)
    assert passing.score_pct == 68.0
    assert passing.estimated_scaled_score == 712
    assert passing.passed is True

    below = score_exam(33, 50)
    assert below.estimated_scaled_score == 694
    assert below.passed is False

    with pytest.raises(ValidationError):
        score_exam(0, 0)
    with pytest.raises(ValidationError):
        score_exam(-1, 10)
    with pytest.raises(ValidationError):
        score_exam(11, 10)


def test_inv_55_faixa_por_dominio_nos_limites() -> None:
    assert evaluate_domain_band(0, 0).band == "fraco"
    assert evaluate_domain_band(0, 0).low_sample_warning is True

    assert evaluate_domain_band(69, 100).band == "fraco"
    assert evaluate_domain_band(70, 100).band == "atencao"
    assert evaluate_domain_band(84, 100).band == "atencao"
    assert evaluate_domain_band(85, 100).band == "forte"

    assert evaluate_domain_band(9, 9).low_sample_warning is True
    assert evaluate_domain_band(10, 10).low_sample_warning is False


def test_inv_70_nao_pontuadas_nunca_alteram_nota_nem_resultado_por_dominio() -> None:
    items = (
        MockExamItem(position=1, question_id="q1", scored=True),
        MockExamItem(position=2, question_id="q2", scored=True),
        MockExamItem(position=3, question_id="q3", scored=False),
    )
    dom_map: dict[str, DomainId] = {
        "q1": "cloud_concepts",
        "q2": "security_compliance",
        "q3": "cloud_concepts",
    }

    score_a, doms_a = evaluate_full_mock_exam(items, {"q1": True, "q2": False, "q3": True}, dom_map)
    score_b, doms_b = evaluate_full_mock_exam(
        items, {"q1": True, "q2": False, "q3": False}, dom_map
    )

    assert score_a == score_b
    assert doms_a == doms_b
    assert score_a.score_pct == 50.0
    assert doms_a["cloud_concepts"].accuracy_pct == 100.0


# --- INV-52: detect_weak_points -------------------------------------------------------


def test_inv_52_ponto_fraco_nos_limites_ordenacao_e_corte_em_3() -> None:
    # Poucos dados -> mensagem clara
    weak_empty, msg_empty = detect_weak_points(
        domain_stats={"cloud_concepts": DomainAccuracy(answered=9, correct=1)},
        topic_stats={"cloud_benefits": DomainAccuracy(answered=2, correct=0)},
    )
    assert weak_empty == []
    assert msg_empty == "ainda sem dados suficientes"

    weak, msg = detect_weak_points(
        domain_stats={
            "cloud_concepts": DomainAccuracy(answered=10, correct=6),  # 60% -> entra
            "security_compliance": DomainAccuracy(answered=10, correct=7),  # 70% -> fora
            "billing_pricing_support": DomainAccuracy(answered=9, correct=0),  # <10 -> fora
        },
        topic_stats={
            "cloud_benefits": DomainAccuracy(answered=3, correct=1),  # 33.33% -> entra (1º)
            "access_management": DomainAccuracy(answered=4, correct=2),  # 50% -> entra (2º)
            "compute_services": DomainAccuracy(answered=100, correct=69),  # 69% -> 4º (cortado)
            "pricing_models": DomainAccuracy(answered=3, correct=3),  # 100% -> fora
        },
    )
    assert msg is None
    assert len(weak) == 3
    assert [(w.kind, w.id) for w in weak] == [
        ("topic", "cloud_benefits"),
        ("topic", "access_management"),
        ("domain", "cloud_concepts"),
    ]


# --- INV-73: repeated_questions_warning -----------------------------------------------


@pytest.mark.parametrize(
    ("count", "has_warning"),
    [(0, False), (9, False), (10, True), (50, True)],
)
def test_inv_73_limiar_de_questoes_repetidas(count: int, has_warning: bool) -> None:
    warning = repeated_questions_warning(count)
    assert (warning is not None) is has_warning

    with pytest.raises(ValidationError):
        repeated_questions_warning(-1)


# --- INV-40: readiness ----------------------------------------------------------------


def test_inv_40_readiness_faixas_e_bordas() -> None:
    full_coverage = {dom: 10 for dom in DOMAIN_IDS}
    partial_coverage = {
        "cloud_concepts": 10,
        "security_compliance": 10,
        "cloud_technology_services": 10,
        "billing_pricing_support": 5,
    }

    assert readiness(None, {}, None) == "inicial"
    assert readiness(90.0, {"cloud_concepts": 5}, 30) == "inicial"
    assert readiness(49.9, full_coverage, 30) == "inicial"
    assert readiness(55.0, full_coverage, 30) == "em_progresso"
    assert readiness(80.0, partial_coverage, 30) == "em_progresso"
    # Reta final (<= 7 dias) com 77% ainda fica em_progresso
    assert readiness(77.0, full_coverage, 5) == "em_progresso"
    assert readiness(80.0, full_coverage, 5) == "quase_pronto"
    # Sem data ou com folga >= 75% e cobertura completa -> quase_pronto
    assert readiness(75.0, full_coverage, None) == "quase_pronto"
    assert readiness(75.0, full_coverage, 20) == "quase_pronto"
    # Prova passada mantém o mérito atingido (fora da reta final: limiar 75%)
    assert readiness(75.0, full_coverage, -1) == "quase_pronto"
    assert readiness(80.0, full_coverage, -3) == "quase_pronto"


def test_inv_40_readiness_limites_exatos() -> None:
    full_10 = {dom: 10 for dom in DOMAIN_IDS}
    one_domain_9 = {
        "cloud_concepts": 10,
        "security_compliance": 10,
        "cloud_technology_services": 10,
        "billing_pricing_support": 9,
    }

    # Total pontuado: 9 -> inicial; 10 -> em_progresso
    assert readiness(60.0, {"cloud_concepts": 9}, None) == "inicial"
    assert readiness(60.0, {"cloud_concepts": 10}, None) == "em_progresso"

    # Percentual mínimo para sair de inicial: 49.99 vs 50.0
    assert readiness(49.99, full_10, None) == "inicial"
    assert readiness(50.0, full_10, None) == "em_progresso"

    # Cobertura por domínio: 9 vs 10
    assert readiness(75.0, one_domain_9, None) == "em_progresso"
    assert readiness(75.0, full_10, None) == "quase_pronto"

    # Limiar fora da reta final: 74.99 vs 75.0 (days=8 e days=-1)
    assert readiness(74.99, full_10, 8) == "em_progresso"
    assert readiness(75.0, full_10, 8) == "quase_pronto"
    assert readiness(74.99, full_10, -1) == "em_progresso"
    assert readiness(75.0, full_10, -1) == "quase_pronto"

    # Limiar na reta final (0 <= days <= 7): 79.99 vs 80.0
    assert readiness(79.99, full_10, 7) == "em_progresso"
    assert readiness(80.0, full_10, 7) == "quase_pronto"
    assert readiness(79.99, full_10, 0) == "em_progresso"
    assert readiness(80.0, full_10, 0) == "quase_pronto"


def test_inv_68_selecao_deterministica_independente_da_ordem_de_entrada() -> None:
    bank = _make_full_bank(extra_per_domain=5)
    reversed_bank = list(reversed(bank))
    attempts = [
        Attempt(
            id="att-1",
            user_id="u1",
            question_id="cloud_concepts_0",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=2),
            scored=True,
        )
    ]
    dep = frozenset({"cloud_concepts_1", "security_compliance_1"})

    full_a = select_mock_exam_items(
        bank, attempts, kind="full", seed=42, deprioritized_question_ids=dep
    )
    full_b = select_mock_exam_items(
        reversed_bank, attempts, kind="full", seed=42, deprioritized_question_ids=dep
    )
    assert full_a == full_b

    dom_a = select_mock_exam_items(
        bank,
        attempts,
        kind="domain",
        domain="cloud_concepts",
        seed=42,
        deprioritized_question_ids=dep,
    )
    dom_b = select_mock_exam_items(
        reversed_bank,
        attempts,
        kind="domain",
        domain="cloud_concepts",
        seed=42,
        deprioritized_question_ids=dep,
    )
    assert dom_a == dom_b


def test_d_11_selecao_prefere_menos_vistas_e_usa_tentativa_mais_recente() -> None:
    pool = [_q(f"q_{name}") for name in ("old", "mid", "recent_twice", "newest")]
    # `q_recent_twice` tem tentativa de 1 dia atrás listada ANTES da de 20 dias atrás:
    # a última vista deve ser a mais recente (1 dia), não a mais antiga (20 dias).
    attempts = [
        Attempt(
            id="a1",
            user_id="u1",
            question_id="q_old",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=10),
            scored=True,
        ),
        Attempt(
            id="a2",
            user_id="u1",
            question_id="q_mid",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=5),
            scored=True,
        ),
        Attempt(
            id="a3",
            user_id="u1",
            question_id="q_recent_twice",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=1),
            scored=True,
        ),
        Attempt(
            id="a4",
            user_id="u1",
            question_id="q_recent_twice",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(days=20),
            scored=True,
        ),
        Attempt(
            id="a5",
            user_id="u1",
            question_id="q_newest",
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(hours=1),
            scored=True,
        ),
    ]

    items = select_mock_exam_items(
        pool,
        attempts,
        kind="domain",
        domain="cloud_concepts",
        seed=7,
        domain_exam_size=2,
    )
    assert {item.question_id for item in items} == {"q_old", "q_mid"}


def test_inv_59_deprioritized_fica_fora_quando_ha_livres_suficientes() -> None:
    bank = _make_full_bank(extra_per_domain=4)
    dep = frozenset({f"{dom}_0" for dom in DOMAIN_IDS} | {f"{dom}_1" for dom in DOMAIN_IDS})

    full_items = select_mock_exam_items(
        bank, [], kind="full", seed=13, deprioritized_question_ids=dep
    )
    assert {item.question_id for item in full_items}.isdisjoint(dep)

    dom_items = select_mock_exam_items(
        bank,
        [],
        kind="domain",
        domain="cloud_concepts",
        seed=13,
        deprioritized_question_ids=dep,
    )
    assert len(dom_items) == DOMAIN_MOCK_EXAM_SIZE
    assert {item.question_id for item in dom_items}.isdisjoint(dep)


def test_inv_68_nao_pontuadas_sorteadas_e_posicoes_intercaladas() -> None:
    bank = _make_full_bank()
    dom_by_qid = {q.id: q.domain for q in bank}
    # Todas as 65 questões já vistas em datas distintas -> `ordered` é determinístico;
    # assim, somente o sorteio `rng.shuffle(chosen)` varia o conjunto de não pontuadas entre seeds.
    seen_all = [
        Attempt(
            id=f"seen-{idx}",
            user_id="u1",
            question_id=q.id,
            selected=("A",),
            correct=True,
            answered_at=NOW - timedelta(hours=idx + 1),
            scored=True,
        )
        for idx, q in enumerate(bank)
    ]

    items_s1 = select_mock_exam_items(bank, seen_all, kind="full", seed=42)
    items_s2 = select_mock_exam_items(bank, seen_all, kind="full", seed=99)

    # Domínios intercalados (não agrupados em blocos contíguos)
    domains_seq = [dom_by_qid[item.question_id] for item in items_s1]
    transitions = sum(1 for a, b in zip(domains_seq, domains_seq[1:], strict=False) if a != b)
    assert transitions > 20

    # Não pontuadas sorteadas: seeds diferentes produzem conjuntos distintos de não pontuadas
    unscored_s1 = {item.question_id for item in items_s1 if not item.scored}
    unscored_s2 = {item.question_id for item in items_s2 if not item.scored}
    assert unscored_s1 != unscored_s2


def test_grade_strip_score_arredondamento_e_comparacao_bruta() -> None:
    # grade aplica strip() nas chaves selecionadas
    assert grade(_q("q_strip", correct_keys=("A",)), [" A "]) is True

    # score_exam: exatamente 700 aprova (mata >= -> >), 2 decimais e half-to-even (1/8 -> 212)
    exact_pass = score_exam(2, 3)
    assert exact_pass.estimated_scaled_score == 700
    assert exact_pass.passed is True
    assert exact_pass.score_pct == 66.67

    half_even = score_exam(1, 8)
    assert half_even.estimated_scaled_score == 212
    assert half_even.score_pct == 12.5

    # Valor bruto 228.57 -> round() dá 229 (mata troca de round por int)
    assert score_exam(1, 7).estimated_scaled_score == 229

    # evaluate_domain_band: 2 decimais e comparação bruta antes de arredondar
    assert evaluate_domain_band(1, 3).accuracy_pct == 33.33
    band_below_85 = evaluate_domain_band(16999, 20000)  # 84.995% < 85%
    assert band_below_85.band == "atencao"
    assert band_below_85.accuracy_pct == 85.0
    band_below_70 = evaluate_domain_band(69996, 100000)  # 69.996% < 70%, mas arredonda para 70.0
    assert band_below_70.band == "fraco"
    assert band_below_70.accuracy_pct == 70.0

    # detect_weak_points: comparação bruta antes de arredondar (69.996% < 70% é ponto fraco)
    weak, msg = detect_weak_points(
        domain_stats={"cloud_concepts": DomainAccuracy(answered=100000, correct=69996)},
        topic_stats={"cloud_benefits": DomainAccuracy(answered=100000, correct=69996)},
    )
    assert msg is None
    assert {(w.kind, w.id) for w in weak} == {
        ("domain", "cloud_concepts"),
        ("topic", "cloud_benefits"),
    }
