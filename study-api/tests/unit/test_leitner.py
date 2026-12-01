"""Testes unitários (TDD) das regras de Leitner (issue #16; RN-02, RF-08, D-04).

Cobre INV-18, INV-19, INV-20, INV-21 e a primeira resposta sem estado anterior.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.domain.errors import ValidationError
from app.domain.rules import (
    CAIXA_INICIAL,
    LEITNER_INTERVAL_DAYS,
    next_due,
    update_leitner,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def test_constantes_leitner_definidas_e_caixa_inicial_e_1() -> None:
    assert CAIXA_INICIAL == 1
    assert dict(LEITNER_INTERVAL_DAYS) == {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}


@pytest.mark.parametrize(
    ("current_box", "expected_box"),
    [(1, 2), (2, 3), (3, 4), (4, 5), (5, 5)],
)
def test_inv_18_acertou_sobe_uma_caixa_ate_o_teto(current_box: int, expected_box: int) -> None:
    assert update_leitner(current_box, correct=True) == expected_box


@pytest.mark.parametrize("current_box", [1, 2, 3, 4, 5])
def test_inv_19_errou_volta_para_caixa_1_inclusive_no_teto(current_box: int) -> None:
    assert update_leitner(current_box, correct=False) == 1


def test_d_04_primeira_resposta_sem_estado_anterior_parte_de_caixa_inicial() -> None:
    # Acertou na primeira resposta: parte de CAIXA_INICIAL (1) -> vai para caixa 2 (volta em 2 dias)
    box_acerto = update_leitner(None, correct=True)
    assert box_acerto == 2
    assert next_due(box_acerto, NOW) == NOW + timedelta(days=2)

    # Errou na primeira resposta: fica na caixa 1 (volta em 1 dia)
    box_erro = update_leitner(None, correct=False)
    assert box_erro == 1
    assert next_due(box_erro, NOW) == NOW + timedelta(days=1)


@pytest.mark.parametrize("invalid_box", [0, -1, 6, 99, True, False, 1.0, 2.5, "2"])
def test_inv_20_box_fora_de_1_a_5_lanca_erro_claro(invalid_box: Any) -> None:
    with pytest.raises(ValidationError, match="Caixa de Leitner inválida"):
        update_leitner(invalid_box, correct=True)
    with pytest.raises(ValidationError, match="Caixa de Leitner inválida"):
        update_leitner(invalid_box, correct=False)
    with pytest.raises(ValidationError, match="Caixa de Leitner inválida"):
        next_due(invalid_box, NOW)


@pytest.mark.parametrize(
    ("box", "expected_days"),
    [(1, 1), (2, 2), (3, 4), (4, 8), (5, 16)],
)
def test_inv_21_next_due_deterministico_com_now_injetado(box: int, expected_days: int) -> None:
    first = next_due(box, NOW)
    second = next_due(box, NOW)
    assert first == second == NOW + timedelta(days=expected_days)
