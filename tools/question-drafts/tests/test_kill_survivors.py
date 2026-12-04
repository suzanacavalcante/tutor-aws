"""Testes de mutação (QA do PR #107): invariantes do esquema e da allowlist de hosts (#84)."""

from __future__ import annotations

from typing import Any

import pytest

from question_drafts.schemas import DraftQuestion, is_official_aws_https_url


def _base(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": "draft-1",
        "domain": "cloud_concepts",
        "topic": "cloud_benefits",
        "difficulty": "easy",
        "text": "Which benefit reduces upfront cost?",
        "options": {
            "A": "Pay as you go",
            "B": "Buy hardware",
            "C": "Own datacenter",
            "D": "Manual scaling",
        },
        "correct_keys": ["A"],
        "multi_select": False,
        "explanation": "Pague conforme o uso.",
        "why_wrong": {"B": "b err", "C": "c err", "D": "d err"},
        "services": ["EC2"],
        "source_ref": "https://aws.amazon.com/x",
    }
    payload.update(overrides)
    return payload


def test_correct_key_fora_das_opcoes_e_recusada() -> None:
    with pytest.raises(ValueError, match="fora de options"):
        DraftQuestion.model_validate(_base(correct_keys=["A", "Z"], multi_select=True))


def test_multi_select_incoerente_com_correct_keys_e_recusado() -> None:
    with pytest.raises(ValueError, match="multi_select"):
        DraftQuestion.model_validate(_base(multi_select=True))


def test_host_que_apenas_termina_com_o_dominio_nao_e_oficial() -> None:
    assert not is_official_aws_https_url("https://evilaws.amazon.com/x")
    assert is_official_aws_https_url("https://docs.aws.amazon.com/x")
    assert is_official_aws_https_url("https://aws.amazon.com/x")


def test_campo_extra_e_recusado_no_rascunho() -> None:
    with pytest.raises(ValueError):
        DraftQuestion.model_validate(_base(approved_by_llm=True))
    assert DraftQuestion.model_validate(_base()).draft is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"options": {"A": "one", "B": "two", "C": "three"}, "why_wrong": {"B": "x", "C": "y"}},
        {"options": {"A": "one", "B": "two", "C": "three", "Z": "four"}},
        {"options": {"A": "same", "B": "Same ", "C": "three", "D": "four"}},
        {"options": {"A": "one", "B": " ", "C": "three", "D": "four"}},
        {"correct_keys": []},
        {"correct_keys": ["A", "A"], "multi_select": True},
        {"why_wrong": {"B": "b", "C": "c"}},
        {"why_wrong": {"B": "b", "C": " ", "D": "d"}},
        {"text": "Stem with hidden​ char here"},
        {"text": "Stem with \x07 control char"},
        {"text": "Stem with mojibake Ã© inside"},
        {"services": [" "]},
        {"services": ["x" * 81]},
        {"id": "Draft_1"},
        {"domain": "nope"},
        {"topic": "nope"},
        {"topic": "access_management"},
        {"source_ref": "https://example.com/x"},
        {"source_ref": "https://aws.amazon.com/a b"},
        {"draft": False},
        {"difficulty": "impossible"},
    ],
)
def test_rascunhos_invalidos_sao_recusados(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        DraftQuestion.model_validate(_base(**overrides))


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "https://aws.amazon.com:8443/x",
        "https://aws.amazon.com:443/x",
        "https://u@aws.amazon.com/x",
        "https://aws.amazon.com:abc/x",
    ],
)
def test_urls_com_porta_credencial_ou_vazias(url: str) -> None:
    expected = url == "https://aws.amazon.com:443/x"
    assert is_official_aws_https_url(url) is expected
