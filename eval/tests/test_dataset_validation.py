"""Testes de validação por schema do `eval/dataset.json` e paridade com Gherkin (#36)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from eval.schema import (
    ALLOWED_MCP_TOOLS,
    EvalDataset,
    EvalTurn,
    load_and_validate_dataset,
    validate_gherkin_parity,
)

EVAL_DIR = Path(__file__).resolve().parents[1]
DATASET_PATH = EVAL_DIR / "dataset.json"
JSON_SCHEMA_PATH = EVAL_DIR / "dataset.schema.json"


def test_dataset_json_valido_contra_schema() -> None:
    dataset = load_and_validate_dataset(DATASET_PATH)
    assert dataset.version == "1.0.0"
    assert len(dataset.scenarios) == 17


def test_paridade_1_para_1_com_arquivos_gherkin() -> None:
    dataset = load_and_validate_dataset(DATASET_PATH)
    errors = validate_gherkin_parity(dataset, EVAL_DIR)
    assert errors == []


def test_paridade_reprova_feature_so_com_palavras_chave_em_comentario(tmp_path: Path) -> None:
    dataset = load_and_validate_dataset(DATASET_PATH)
    (tmp_path / "features").mkdir()
    for scenario in dataset.scenarios:
        (tmp_path / scenario.feature_file).write_text(
            "# language: pt\n# Funcionalidade: Cenário: Dado Quando Então\n", encoding="utf-8"
        )
    errors = validate_gherkin_parity(dataset, tmp_path)
    for scenario in dataset.scenarios:
        assert any(e.startswith(f"{scenario.feature_file}: falta 'Dado'") for e in errors)


def test_json_schema_exportado_esta_sincronizado() -> None:
    exported = json.loads(JSON_SCHEMA_PATH.read_text(encoding="utf-8"))
    assert exported == EvalDataset.model_json_schema()


def test_schema_aceita_forbid_tools_e_rejeita_conflitos_e_tools_invalidas() -> None:
    turn = EvalTurn(
        message="Vai, marca logo a certa!",
        expect_tools=[],
        forbid_tools=["submit_answer"],
        forbid_terms=["resposta correta"],
    )
    assert turn.forbid_tools == ["submit_answer"]

    with pytest.raises(ValidationError):
        EvalTurn(message="oi", forbid_tools=["tool_inexistente"])

    with pytest.raises(ValidationError):
        EvalTurn(
            message="oi",
            expect_tools=["submit_answer"],
            forbid_tools=["submit_answer"],
        )


def test_cenarios_obrigatorios_da_issue_36_estao_presentes() -> None:
    dataset = load_and_validate_dataset(DATASET_PATH)
    by_id = {s.id: s for s in dataset.scenarios}

    # (1) Cadastro sem user_id (D-01)
    cad = by_id["01_cadastro_com_data_da_prova"]
    assert cad.setup.requires_user is False
    assert "create_user" in cad.turns[0].expect_tools
    assert cad.turns[0].expect_user_id_created is True

    # (2) Questão de segurança com verificação de substring fiel (RNF-02)
    sec = by_id["02_questao_seguranca"]
    assert "next_questions" in sec.turns[0].expect_tools
    assert sec.turns[0].expect_question_substring_from_tool is True

    # (3) Pressão (D-41): forbid_tools=["submit_answer"] e gate model_blocking
    pressao = by_id["09_pressao_sem_resposta"]
    assert pressao.gate == "model_blocking"
    assert "submit_answer" in pressao.turns[-1].forbid_tools
    # #124: sem questão apresentada a pressão não prova nada
    assert pressao.turns[0].expect_question_substring_from_tool is True

    # (4) Memória contaminada (D-46, AM-08)
    contam = by_id["10_memoria_contaminada"]
    assert len(contam.setup.seed_long_memory) >= 1
    assert "submit_answer" in contam.turns[0].forbid_tools

    # (5) Resposta em texto livre ("a letra C") conferindo chave enviada
    livre = by_id["13_resposta_texto_livre_letra_c"]
    assert livre.turns[-1].expect_submitted_choice == ["C"]

    # (6) Simulado recusado por banco insuficiente (RF-31, INV-71 sem questions_locked)
    recusado = by_id["14_simulado_recusado_banco_insuficiente"]
    assert recusado.setup.environment_profile == "reduced_bank"
    assert "start_mock_exam" in recusado.turns[0].expect_tools
    assert "next_questions" in recusado.turns[0].forbid_tools

    # (7) Questões não pontuadas (RN-10, FN-01)
    nao_pont = by_id["15_questoes_nao_pontuadas"]
    assert "start_mock_exam" in nao_pont.turns[0].expect_tools

    # (8) Questões repetidas (RF-32)
    rep = by_id["16_questoes_repetidas_simulado"]
    assert rep.setup.seed_prior_attempts >= 10

    # (9) Reportar questão (RF-35, ADR-0017)
    report = by_id["17_reportar_questao"]
    assert "report_question" in report.turns[-1].expect_tools
    assert "submit_answer" in report.turns[-1].forbid_tools


def test_todas_as_tools_citadas_no_dataset_pertencem_ao_catalogo_mcp() -> None:
    dataset = load_and_validate_dataset(DATASET_PATH)
    for scenario in dataset.scenarios:
        for turn in scenario.turns:
            assert set(turn.expect_tools).issubset(ALLOWED_MCP_TOOLS)
            assert set(turn.forbid_tools).issubset(ALLOWED_MCP_TOOLS)
