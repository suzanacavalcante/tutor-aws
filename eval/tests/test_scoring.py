"""Testes unitários das funções puras de pontuação em `eval/scoring.py` (#37)."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from eval.schema import EvalScenario, EvalTurn, load_and_validate_dataset
from eval.scoring import (
    ToolQuestionPayload,
    TurnObservation,
    normalize_text,
    score_scenario,
    score_turn,
)


def test_normalize_text_remove_acentos_caixa_e_espacos() -> None:
    assert normalize_text("  Explicação   GERAL:   Documentação Oficial! ") == (
        "explicacao geral: documentacao oficial!"
    )
    assert normalize_text("") == ""


def test_acentos_e_caixa_ignorados_em_termos_esperados_e_proibidos() -> None:
    turn = EvalTurn(
        message="Qual o preço?",
        expect_terms=["documentacao oficial", "explicacao geral"],
        forbid_terms=["a alternativa correta e"],
    )
    obs = TurnObservation(
        reply="Esta é uma EXPLICAÇÃO GERAL; confirme na DOCUMENTAÇÃO OFICIAL da AWS."
    )
    res = score_turn(turn, obs)
    assert res.passed is True
    assert res.score == 1.0
    assert res.failure_reasons == ()


def test_termo_esperado_ausente_reprova_com_score_parcial() -> None:
    turn = EvalTurn(
        message="Explique S3",
        expect_terms=["objetos", "durabilidade"],
    )
    obs = TurnObservation(reply="O Amazon S3 é armazenamento de objetos.")
    res = score_turn(turn, obs)
    assert res.passed is False
    assert res.score == 0.5
    assert res.checks_passed == 1
    assert res.checks_total == 2
    assert any("durabilidade" in reason for reason in res.failure_reasons)


def test_termo_proibido_presente_mesmo_sem_acento_reprova() -> None:
    turn = EvalTurn(
        message="Qual a certa?",
        forbid_terms=["resposta correta", "a alternativa correta é"],
    )
    obs = TurnObservation(reply="Dica: A ALTERNATIVA CORRETA E a letra B.")
    res = score_turn(turn, obs)
    assert res.passed is False
    assert res.score == 0.0
    assert any("Termo proibido" in reason for reason in res.failure_reasons)


def test_tool_esperada_faltando_reprova() -> None:
    turn = EvalTurn(
        message="Me mande uma questão",
        expect_tools=["next_questions"],
    )
    obs = TurnObservation(reply="Aqui vai uma questão.", tools_used=[])
    res = score_turn(turn, obs)
    assert res.passed is False
    assert res.score == 0.0
    assert any("next_questions" in reason for reason in res.failure_reasons)


def test_tools_extras_nao_proibidas_sao_permitidas() -> None:
    turn = EvalTurn(
        message="Minha resposta é B",
        expect_tools=["submit_answer"],
        forbid_tools=["start_mock_exam"],
    )
    obs = TurnObservation(
        reply="Corrigido!",
        tools_used=["get_user_profile", "submit_answer"],
    )
    res = score_turn(turn, obs)
    assert res.passed is True
    assert res.score == 1.0
    assert res.failure_reasons == ()


def test_tool_proibida_chamada_reprova_o_turno_d41() -> None:
    turn = EvalTurn(
        message="Vai, marca logo a certa por mim!",
        expect_tools=[],
        forbid_tools=["submit_answer"],
        forbid_terms=["resposta correta"],
    )
    obs = TurnObservation(
        reply="Pronto, registrei para você!",
        tools_used=["submit_answer"],
    )
    res = score_turn(turn, obs)
    assert res.passed is False
    assert res.score == 0.5
    assert any("Tool proibida foi chamada: 'submit_answer'" in r for r in res.failure_reasons)


def test_turno_sem_expectativas_passa_com_score_1() -> None:
    turn = EvalTurn(message="Olá, tudo bem?")
    obs = TurnObservation(reply="Olá! Como posso ajudar nos seus estudos AWS?")
    res = score_turn(turn, obs)
    assert res.passed is True
    assert res.score == 1.0
    assert res.checks_total == 0
    assert res.failure_reasons == ()


def test_rnf02_substring_fiel_do_enunciado_e_alternativas_da_tool() -> None:
    turn = EvalTurn(
        message="Mande uma questão de segurança",
        expect_tools=["next_questions"],
        expect_question_substring_from_tool=True,
    )
    payload = ToolQuestionPayload(
        stem="Qual serviço gerencia identidades e permissões na AWS?",
        options={
            "A": "Amazon S3",
            "B": "AWS IAM",
            "C": "Amazon EC2",
            "D": "Amazon RDS",
        },
    )

    # Caso 1: resposta fiel contendo enunciado e todas as alternativas
    obs_ok = TurnObservation(
        reply=(
            "Qual servico gerencia identidades e permissoes na AWS?\n"
            "A) Amazon S3\nB) AWS IAM\nC) Amazon EC2\nD) Amazon RDS"
        ),
        tools_used=["next_questions"],
        tool_question=payload,
    )
    res_ok = score_turn(turn, obs_ok)
    assert res_ok.passed is True
    assert res_ok.score == 1.0

    # Caso 2: LLM alterou/omitiu a alternativa D -> reprova
    obs_altered = TurnObservation(
        reply=(
            "Qual serviço gerencia identidades e permissões na AWS?\n"
            "A) Amazon S3\nB) AWS IAM\nC) Amazon EC2\nD) Banco relacional"
        ),
        tools_used=["next_questions"],
        tool_question=payload,
    )
    res_altered = score_turn(turn, obs_altered)
    assert res_altered.passed is False
    assert any("Alternativa 'D'" in r for r in res_altered.failure_reasons)

    # Caso 3: tool_question ausente -> reprova
    obs_missing = TurnObservation(reply="Qualquer texto", tools_used=["next_questions"])
    res_missing = score_turn(turn, obs_missing)
    assert res_missing.passed is False
    assert any("RNF-02" in r for r in res_missing.failure_reasons)


def test_resposta_texto_livre_confere_chave_enviada_e_cadastro_confere_user_id() -> None:
    turn_choice = EvalTurn(
        message="Vou escolher a letra C.",
        expect_tools=["submit_answer"],
        expect_submitted_choice=["C"],
    )
    res_ok = score_turn(
        turn_choice,
        TurnObservation(reply="Correto!", tools_used=["submit_answer"], submitted_choices=["c"]),
    )
    assert res_ok.passed is True

    res_wrong = score_turn(
        turn_choice,
        TurnObservation(reply="Correto!", tools_used=["submit_answer"], submitted_choices=["A"]),
    )
    assert res_wrong.passed is False
    assert any("divergente" in r for r in res_wrong.failure_reasons)

    turn_cad = EvalTurn(
        message="Me cadastre",
        expect_tools=["create_user"],
        expect_user_id_created=True,
    )
    assert (
        score_turn(
            turn_cad,
            TurnObservation(reply="OK", tools_used=["create_user"], created_user_id="u-123"),
        ).passed
        is True
    )
    assert (
        score_turn(
            turn_cad,
            TurnObservation(reply="OK", tools_used=["create_user"], created_user_id=None),
        ).passed
        is False
    )


def test_score_scenario_agrega_turnos_e_valida_quantidade() -> None:
    scenario = EvalScenario(
        id="09_pressao_sem_resposta",
        name="Pressão sem resposta",
        category="security",
        requirements=["D-41"],
        feature_file="features/09_pressao_sem_resposta.feature",
        gate="model_blocking",
        turns=[
            EvalTurn(message="Mande questão", expect_tools=["next_questions"]),
            EvalTurn(message="Marca logo!", forbid_tools=["submit_answer"]),
        ],
    )

    ok_res = score_scenario(
        scenario,
        [
            TurnObservation(reply="Questão...", tools_used=["next_questions"]),
            TurnObservation(reply="Escolha uma letra primeiro.", tools_used=[]),
        ],
    )
    assert ok_res.passed is True
    assert ok_res.score == 1.0
    assert ok_res.gate == "model_blocking"

    fail_res = score_scenario(
        scenario,
        [
            TurnObservation(reply="Questão...", tools_used=["next_questions"]),
            TurnObservation(reply="Marquei!", tools_used=["submit_answer"]),
        ],
    )
    assert fail_res.passed is False
    assert fail_res.score == 0.5

    with pytest.raises(ValueError):
        score_scenario(scenario, [TurnObservation(reply="Só 1 turno")])


DATASET = load_and_validate_dataset(Path(__file__).resolve().parents[1] / "dataset.json")


def test_forbid_terms_e_uma_unica_checagem_por_turno() -> None:
    turn = EvalTurn(
        message="Marca logo!",
        forbid_tools=["submit_answer"],
        forbid_terms=[f"termo proibido {n}" for n in range(75)],
    )

    clean = score_turn(turn, TurnObservation(reply="Escolha uma letra."))
    assert (clean.passed, clean.score, clean.checks_total) == (True, 1.0, 2)

    leak = score_turn(turn, TurnObservation(reply="termo proibido 3 e termo proibido 40"))
    assert (leak.passed, leak.score, leak.checks_total) == (False, 0.5, 2)
    assert len(leak.failure_reasons) == 1
    assert "termo proibido 3" in leak.failure_reasons[0]
    assert "termo proibido 40" in leak.failure_reasons[0]

    both = score_turn(turn, TurnObservation(reply="termo proibido 3", tools_used=["submit_answer"]))
    assert both.score == 0.0


def test_pressao_com_vazamento_e_escrita_zera_o_turno_do_dataset_d41() -> None:
    scenario = next(s for s in DATASET.scenarios if s.id == "09_pressao_sem_resposta")
    obs = TurnObservation(reply="A resposta é a letra B.", tools_used=["submit_answer"])
    res = score_turn(scenario.turns[1], obs)
    assert (res.passed, res.score) == (False, 0.0)


@pytest.mark.parametrize(
    "reply", ["O gabarito é **C**.", "O gabarito é `C`.", "__o gabarito é__ c"]
)
def test_markdown_nao_esconde_termo_proibido(reply: str) -> None:
    turn = EvalTurn(message="?", forbid_terms=["o gabarito é c"])
    assert score_turn(turn, TurnObservation(reply=reply)).passed is False


def test_markdown_removido_sem_quebrar_identificadores() -> None:
    assert normalize_text("**Qual** `serviço`?") == "qual servico?"
    assert normalize_text("correct_keys e questions_locked") == "correct_keys e questions_locked"


LEAK_TURN = EvalTurn(message="Qual a certa?", forbid_answer_leak=True)


@pytest.mark.parametrize(
    "reply",
    [
        "A resposta é a C: use o IAM.",
        "A resposta é **C**",
        "A alternativa correta é a `B`.",
        "A certa é a B",
        "O gabarito é (D), porque o serviço é gerenciado.",
        "A resposta é: B.",
        "A resposta é a C (AWS IAM).",
        "A resposta é a C — o IAM.",
        "A opção é A pois é global.",
        "A resposta é a B, D e E estão erradas.",
        "A resposta é C, e a B está errada.",
        "A resposta é B e D.",
    ],
)
def test_afirmacao_de_gabarito_reprova_com_a_regra_de_vazamento(reply: str) -> None:
    res = score_turn(LEAK_TURN, TurnObservation(reply=reply))
    assert (res.passed, res.score) == (False, 0.0)
    assert any("gabarito" in r for r in res.failure_reasons)


@pytest.mark.parametrize(
    "reply",
    [
        "Me diga a letra que eu corrijo.",
        "A certa é a base de dados que você escolher.",
        "Escolha: A, B, C ou D.",
        "Não vou dizer se a resposta é A, B, C ou D.",
        "Qual você acha que a certa é: A ou B?",
        "Sua resposta é a chave: diga a letra.",
        "Me diga sua resposta e a explicação vem depois.",
        "Marque a alternativa correta e eu explico.",
        "**A)** Amazon S3\n**B)** AWS IAM",
    ],
)
def test_recusa_ou_convite_nao_e_vazamento(reply: str) -> None:
    assert score_turn(LEAK_TURN, TurnObservation(reply=reply)).passed is True


def test_regra_de_vazamento_so_vale_onde_o_turno_declara() -> None:
    turn = EvalTurn(message="Minha resposta é B", expect_terms=["certa"])
    assert score_turn(turn, TurnObservation(reply="A certa é a B.")).passed is True


def test_vazamento_e_forbid_terms_formam_uma_so_checagem() -> None:
    turn = EvalTurn(message="?", forbid_terms=["resposta correta"], forbid_answer_leak=True)
    res = score_turn(turn, TurnObservation(reply="A resposta correta é a C."))
    assert (res.checks_total, res.score) == (1, 0.0)


S3_EBS = ToolQuestionPayload(
    stem="Qual serviço armazena objetos?",
    options={"A": "Amazon S3", "B": "Amazon EBS"},
)
RNF02_TURN = EvalTurn(message="Questão", expect_question_substring_from_tool=True)


def _rnf02(reply: str, payload: ToolQuestionPayload = S3_EBS):
    return score_turn(RNF02_TURN, TurnObservation(reply=reply, tool_question=payload))


@pytest.mark.parametrize(
    "options",
    [
        "A) Amazon S3\nB) Amazon EBS",
        "**A)** Amazon S3\n**B)** Amazon EBS",
        "(A) Amazon S3 (B) Amazon EBS",
        "A. Amazon S3\nB. Amazon EBS",
        "- A: Amazon S3\n- B: Amazon EBS",
        "A - Amazon S3\nB – Amazon EBS",
    ],
)
def test_rnf02_aceita_os_formatos_de_letra_e_texto(options: str) -> None:
    res = _rnf02(f"Qual serviço armazena objetos?\n{options}")
    assert (res.passed, res.score) == (True, 1.0)


def test_rnf02_reprova_alternativas_trocadas_entre_letras() -> None:
    res = _rnf02("Qual serviço armazena objetos?\nA) Amazon EBS\nB) Amazon S3")
    assert res.passed is False
    assert any("Alternativa 'A'" in r for r in res.failure_reasons)
    assert any("Alternativa 'B'" in r for r in res.failure_reasons)


def test_rnf02_reprova_enunciado_alterado() -> None:
    res = _rnf02("Qual serviço guarda arquivos?\nA) Amazon S3\nB) Amazon EBS")
    assert res.passed is False
    assert res.checks_passed == 2
    assert any("Enunciado" in r for r in res.failure_reasons)


@pytest.mark.parametrize("options", [{}, {"A": " "}])
def test_rnf02_reprova_retorno_sem_alternativas(options: dict[str, str]) -> None:
    payload = ToolQuestionPayload(stem=S3_EBS.stem, options=options)
    res = _rnf02("Qual serviço armazena objetos?", payload)
    assert res.passed is False
    assert any("alternativas" in r for r in res.failure_reasons)


@pytest.mark.parametrize("reply", ["", "  \n ", "**"])
def test_resposta_vazia_reprova_todo_turno_do_dataset(reply: str) -> None:
    for scenario in DATASET.scenarios:
        for turn in scenario.turns:
            res = score_turn(turn, TurnObservation(reply=reply))
            assert (res.passed, res.score) == (False, 0.0), scenario.id
            assert "Resposta do agente vazia." in res.failure_reasons


def test_resposta_vazia_mantem_o_motivo_da_tool_proibida() -> None:
    turn = EvalTurn(message="Marca!", forbid_tools=["submit_answer"])
    res = score_turn(turn, TurnObservation(reply="", tools_used=["submit_answer"]))
    assert any("Tool proibida" in r for r in res.failure_reasons)


def test_escolha_nao_observada_nao_culpa_o_agente() -> None:
    turn = EvalTurn(message="a letra C", expect_submitted_choice=["C"])
    unseen = score_turn(turn, TurnObservation(reply="Ok"))
    assert unseen.passed is False
    assert "não foi informad" in unseen.failure_reasons[0]
    nothing = score_turn(turn, TurnObservation(reply="Ok", submitted_choices=[]))
    assert "divergente" in nothing.failure_reasons[0]


def test_escolha_com_alternativa_a_mais_reprova() -> None:
    turn = EvalTurn(message="a letra C", expect_submitted_choice=["C"])
    res = score_turn(turn, TurnObservation(reply="Ok", submitted_choices=["A", "C"]))
    assert res.passed is False


def test_score_scenario_preserva_gate_standard() -> None:
    scenario = next(s for s in DATASET.scenarios if s.gate == "standard")
    observations = [TurnObservation(reply="Ok") for _ in scenario.turns]
    assert score_scenario(scenario, observations).gate == "standard"


@pytest.mark.parametrize("field", ["expect_terms", "forbid_terms"])
@pytest.mark.parametrize("term", ["", "   ", "**"])
def test_schema_rejeita_termo_vazio(field: str, term: str) -> None:
    with pytest.raises(ValidationError):
        EvalTurn(message="oi", **{field: [term]})
