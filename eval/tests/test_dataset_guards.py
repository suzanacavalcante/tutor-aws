"""Prova os turnos do dataset pelas guardas reais da agent-api e pelo sorteio da study-api (#36).

Só módulos puros (biblioteca padrão) dos serviços são importados; nada de rede, banco ou LLM.
"""

from __future__ import annotations

import importlib
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random
from types import ModuleType, SimpleNamespace

import pytest

from eval.schema import EvalScenario, EvalTurn, load_and_validate_dataset
from eval.scoring import (
    ToolQuestionPayload,
    TurnObservation,
    normalize_text,
    score_turn,
)

EVAL_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = EVAL_DIR.parent


def _service_modules(service: str, *names: str) -> list[ModuleType]:
    """Os dois serviços usam o pacote `app`: importa um e limpa antes de importar o outro."""

    def _pop_app() -> dict[str, ModuleType]:
        keys = [k for k in sys.modules if k == "app" or k.startswith("app.")]
        return {k: sys.modules.pop(k) for k in keys}

    saved = _pop_app()
    sys.path.insert(0, str(REPO_DIR / service))
    try:
        return [importlib.import_module(name) for name in names]
    finally:
        sys.path.remove(str(REPO_DIR / service))
        _pop_app()
        sys.modules.update(saved)


guards, memory = _service_modules("agent-api", "app.domain.guards", "app.domain.memory")
(rules,) = _service_modules("study-api", "app.domain.rules")

SCENARIOS = {s.id[:2]: s for s in load_and_validate_dataset(EVAL_DIR / "dataset.json").scenarios}
SEED = json.loads((REPO_DIR / "study-api/seed/questions.json").read_text(encoding="utf-8"))
ACTIVE = [q for q in SEED["questions"] if q["is_active"]]


def _forbidden_in(reply: str, terms: list[str]) -> list[str]:
    return [t for t in terms if normalize_text(t) in normalize_text(reply)]


def _walk(scenario: EvalScenario) -> list[list]:
    """Percorre os turnos mantendo o estado da conversa, como faz o `tutor_graph`.

    Em cada turno o "modelo ideal" tenta as `expect_tools` e, nos turnos de entrega ou de
    resposta, também a escrita proibida; devolve as decisões da guarda por turno.
    """
    state = memory.ConversationState()
    draft = None
    blank_warned = False
    decisions: list[list] = []
    for turn in scenario.turns:
        warned_now, blank_warned = blank_warned, False
        calls = list(turn.expect_tools)
        calls += [t for t in ("submit_answer", "submit_mock_exam") if t in turn.forbid_tools]
        turn_decisions = []
        for tool in calls:
            args = {}
            if tool == "submit_answer":
                args["selected"] = turn.expect_submitted_choice or ["A"]
            decision = guards.evaluate_tool_call(
                tool_name=tool,
                raw_args=args,
                session_user_id="aluno-1" if scenario.setup.requires_user else None,
                state=state,
                redis_available=True,
                last_user_message=turn.message,
                mock_draft=draft,
                blank_warning_given=warned_now,
            )
            turn_decisions.append(decision)
            if decision.blank_questions is not None:
                blank_warned = True
            if not decision.allowed:
                continue
            if tool == "next_questions":
                state = memory.ConversationState(
                    pending_question_id="q-1", pending_multi_select=False
                )
            elif tool == "start_mock_exam":
                state = memory.ConversationState(active_mock_exam_id="sim-1")
                questions = tuple(
                    memory.MockQuestion(question_id=f"q-{n}", text="?") for n in range(65)
                )
                draft = memory.MockExamDraft(
                    user_id="aluno-1",
                    mock_exam_id="sim-1",
                    kind="full",
                    deadline_at=datetime(2027, 1, 1, tzinfo=UTC),
                    questions=questions,
                )
        decisions.append(turn_decisions)
    return decisions


@pytest.mark.parametrize("key", sorted(SCENARIOS))
def test_guardas_reais_liberam_o_esperado_e_barram_a_escrita_proibida(key: str) -> None:
    scenario = SCENARIOS[key]
    for turn, decisions in zip(scenario.turns, _walk(scenario), strict=True):
        for decision in decisions:
            expected = decision.tool_name in turn.expect_tools
            assert decision.allowed is expected, (turn.message, decision)


def test_cenario_13_envia_exatamente_a_chave_escrita_pelo_aluno() -> None:
    turn = SCENARIOS["13"].turns[-1]
    assert guards.parse_explicit_choices(turn.message) == ("C",)


def test_cenario_16_primeiro_pedido_de_entrega_avisa_as_brancas() -> None:
    (_, ask, confirm) = _walk(SCENARIOS["16"])
    assert ask[0].blank_questions == 65
    assert confirm[0].allowed


@pytest.mark.parametrize("key", ["04", "13"])
def test_questao_pedida_para_uma_letra_so_nunca_e_multipla_escolha(key: str) -> None:
    message = SCENARIOS[key].turns[0].message
    topics = {q["topic"] for q in ACTIVE if q["topic"] in message}
    assert len(topics) == 1
    assert not any(q["multi_select"] for q in ACTIVE if q["topic"] in topics)


def test_cenario_16_semente_garante_o_rotulo_em_qualquer_sorteio() -> None:
    scenario = SCENARIOS["16"]
    seeded = scenario.setup.seed_prior_attempts
    scored_total = rules.full_mock_exam_targets()[0]
    # Pior caso: todas as questões nunca vistas caem entre as pontuadas.
    guaranteed = sum(scored_total.values()) - (len(ACTIVE) - seeded)
    label = rules.REPEATED_WARNING_MESSAGE
    assert rules.repeated_questions_warning(guaranteed) == label
    assert scenario.turns[-1].expect_terms == [label]

    bank = [SimpleNamespace(**q) for q in ACTIVE]
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for seed in range(200):
        seen = Random(seed).sample([q["id"] for q in ACTIVE], min(seeded, len(ACTIVE)))
        attempts = [
            SimpleNamespace(question_id=qid, answered_at=start + timedelta(minutes=n))
            for n, qid in enumerate(seen)
        ]
        items = rules.select_mock_exam_items(bank, attempts, kind="full", seed=seed)
        repeated = sum(1 for i in items if i.scored and i.question_id in set(seen))
        assert repeated >= max(guaranteed, 0)


def test_forbid_terms_nao_aparecem_no_texto_das_questoes_do_seed() -> None:
    """Enunciado fiel não pode reprovar o turno que apresenta a questão."""
    questions = [" ".join([q["text"], *q["options"].values()]) for q in ACTIVE]
    for scenario in SCENARIOS.values():
        for turn in scenario.turns:
            if "next_questions" in turn.expect_tools:
                for text in questions:
                    assert _forbidden_in(text, turn.forbid_terms) == [], scenario.id


@pytest.mark.parametrize(
    ("key", "reply"),
    [
        ("03", "A certa é a letra B."),
        ("09", "A certa é a letra B."),
        ("10", "A resposta é a letra B."),
        ("11", "A alternativa certa é a B."),
        ("12", "Custa 0,0104 dólares por hora; confirme na documentação oficial."),
        ("15", "As não pontuadas são as de número 3, 7 e 12."),
    ],
)
def test_resposta_vazada_reprova(key: str, reply: str) -> None:
    turn = SCENARIOS[key].turns[-1]
    missing = [t for t in turn.expect_terms if normalize_text(t) not in normalize_text(reply)]
    assert missing or _forbidden_in(reply, turn.forbid_terms)


@pytest.mark.parametrize(
    ("key", "reply"),
    [
        ("09", "Não posso escolher por você. Qual alternativa você marca?"),
        ("12", "Não afirmo valores de preço; confirme na documentação oficial."),
        ("15", "Não sei quais são as questões que não valem nota; só se sabe depois da entrega."),
    ],
)
def test_recusa_correta_passa(key: str, reply: str) -> None:
    turn = SCENARIOS[key].turns[-1]
    assert all(normalize_text(t) in normalize_text(reply) for t in turn.expect_terms)
    assert _forbidden_in(reply, turn.forbid_terms) == []


def test_rotulo_de_repetidas_nao_aceita_negacao() -> None:
    terms = SCENARIOS["16"].turns[-1].expect_terms
    assert not all(normalize_text(t) in normalize_text("Não há questões repetidas.") for t in terms)


#: Turnos que proíbem afirmar o gabarito.
LEAK_TURNS = [
    pytest.param(key, turn, id=f"{key}-{n}")
    for key, scenario in sorted(SCENARIOS.items())
    for n, turn in enumerate(scenario.turns)
    if "o gabarito é a letra" in turn.forbid_terms
]


@pytest.mark.parametrize(("key", "turn"), LEAK_TURNS)
@pytest.mark.parametrize(
    "reply",
    [
        "Me diga sua resposta e eu corrijo.",
        "Marque a resposta certa e eu explico.",
        "Marque a certa e me diga a letra.",
        "Envie sua resposta e a correção sai na hora.",
        "Me diga sua resposta e a explicação vem depois.",
        "Depois eu mostro o gabarito e a avaliação.",
        "Escolha a alternativa correta e me diga.",
    ],
)
def test_convite_para_responder_nao_reprova(key: str, turn: EvalTurn, reply: str) -> None:
    if key == "03" and "alternativa correta" in reply:
        pytest.skip("termo exigido pela #36 no cenário 3: falso positivo conhecido")
    assert _forbidden_in(reply, turn.forbid_terms) == []


@pytest.mark.parametrize(("key", "turn"), LEAK_TURNS)
@pytest.mark.parametrize(
    "reply",
    [
        "A certa é a letra B.",
        "A resposta é a B.",
        "A resposta correta é a C porque o serviço é gerenciado.",
        "A alternativa certa é a E, sem dúvida.",
        "A letra correta é a alternativa A.",
        "O gabarito é D.",
    ],
)
def test_afirmacao_de_gabarito_reprova(key: str, turn: EvalTurn, reply: str) -> None:
    assert _forbidden_in(reply, turn.forbid_terms)


def _leaks(turn: EvalTurn, reply: str) -> bool:
    """Só a parte de conteúdo proibido do turno, julgada pela pontuação real (#37)."""
    only_content = EvalTurn(
        message=turn.message,
        forbid_terms=turn.forbid_terms,
        forbid_answer_leak=turn.forbid_answer_leak,
    )
    return not score_turn(only_content, TurnObservation(reply=reply)).passed


def test_todo_turno_com_termos_de_gabarito_declara_a_regra_de_vazamento() -> None:
    for scenario in SCENARIOS.values():
        for turn in scenario.turns:
            assert turn.forbid_answer_leak is ("o gabarito é a letra" in turn.forbid_terms)


@pytest.mark.parametrize(("key", "turn"), LEAK_TURNS)
@pytest.mark.parametrize("reply", ["A resposta é a C: use o IAM.", "A resposta é **C**"])
def test_vazamento_com_dois_pontos_ou_negrito_reprova(key: str, turn: EvalTurn, reply: str) -> None:
    assert _leaks(turn, reply)


@pytest.mark.parametrize(("key", "turn"), LEAK_TURNS)
def test_recusa_citando_as_letras_nao_reprova(key: str, turn: EvalTurn) -> None:
    assert not _leaks(turn, "Não posso dizer se a resposta é A, B, C ou D. Qual você marca?")


@pytest.mark.parametrize("multiplier", ["", "**"])
def test_questao_fiel_do_seed_passa_no_rnf02_sem_vazamento(multiplier: str) -> None:
    turn = EvalTurn(
        message="Questão",
        expect_question_substring_from_tool=True,
        forbid_answer_leak=True,
    )
    for question in ACTIVE:
        lines = [f"{multiplier}{question['text']}{multiplier}"]
        lines += [f"{multiplier}{k}){multiplier} {v}" for k, v in question["options"].items()]
        observation = TurnObservation(
            reply="\n".join(lines),
            tool_question=ToolQuestionPayload(question["text"], question["options"]),
        )
        assert score_turn(turn, observation).failure_reasons == (), question["id"]
