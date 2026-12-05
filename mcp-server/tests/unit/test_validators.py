"""Testes unitários dos validadores locais das 10 tools MCP (RF-14, D-12, D-51, issue #27)."""

import pytest

from app.domain.validators import (
    validate_create_user_args,
    validate_exam_date,
    validate_identifier,
    validate_level,
    validate_name,
    validate_next_questions_args,
    validate_start_mock_exam_args,
    validate_submit_answer_args,
    validate_submit_mock_exam_args,
    validate_update_user_args,
)


@pytest.mark.parametrize("bad_id", ["", "   ", ".", "..", "a/b", "a\\b", "u\n1", "x" * 129, 123])
def test_validate_identifier_rejeita_invalidos(bad_id: object) -> None:
    assert validate_identifier(bad_id, "user_id") is not None


def test_validate_identifier_aceita_valido() -> None:
    assert validate_identifier("user-123_abc", "user_id") is None


def test_validate_create_e_update_user() -> None:
    assert validate_create_user_args("Suzana", "iniciante", "2027-01-15") is None
    assert validate_create_user_args("Suzana", "intermediario", None) is None
    assert validate_name("") is not None
    assert validate_name("a" * 51) is not None
    assert validate_name("Ana\x00") is not None
    assert validate_level("avancado") is not None
    assert validate_exam_date("2027-13-45") is not None
    assert validate_update_user_args("u1", "Ana", "intermediario", "2027-02-01", False) is None
    assert (
        validate_update_user_args("u1", None, None, "2027-02-01", True) is not None
    )  # conflito clear_exam_date + exam_date


@pytest.mark.parametrize("bad_n", [0, -1, 11, True, False, 1.5, "3"])
def test_validate_next_questions_rejeita_n_invalido(bad_n: object) -> None:
    assert validate_next_questions_args("u1", bad_n, None, None) is not None


def test_validate_next_questions_dominios_e_topicos() -> None:
    assert validate_next_questions_args("u1", 1, None, None) is None
    assert validate_next_questions_args("u1", 10, "cloud_concepts", "cloud_benefits") is None
    assert validate_next_questions_args("u1", 3, "invalido", None) is not None
    assert validate_next_questions_args("u1", 3, None, "topico_invalido") is not None
    # Tópico de outro domínio
    assert validate_next_questions_args("u1", 3, "cloud_concepts", "access_management") is not None


def test_validate_submit_answer() -> None:
    assert validate_submit_answer_args("u1", "cc-001", ["A"]) is None
    assert validate_submit_answer_args("u1", "cc-001", []) is not None
    assert validate_submit_answer_args("u1", "cc-001", [""]) is not None
    assert validate_submit_answer_args("u1", "..", ["A"]) is not None


def test_validate_start_e_submit_mock_exam() -> None:
    assert validate_start_mock_exam_args("u1", "full", None) is None
    assert validate_start_mock_exam_args("u1", "domain", "billing_pricing_support") is None
    assert validate_start_mock_exam_args("u1", "domain", None) is not None
    assert validate_start_mock_exam_args("u1", "full", "cloud_concepts") is not None
    assert validate_start_mock_exam_args("u1", "outro", None) is not None

    assert validate_submit_mock_exam_args("u1", "m1", {"cc-001": ["A"]}, "manual") is None
    assert validate_submit_mock_exam_args("u1", "m1", {}, "automatic") is None
    assert validate_submit_mock_exam_args("u1", "m1", {"cc-001": ["A"]}, "invalido") is not None
    assert validate_submit_mock_exam_args("u1", "m1", {"": ["A"]}, "manual") is not None
    assert validate_submit_mock_exam_args("u1", "m1", {"cc-001": [""]}, "manual") is not None
