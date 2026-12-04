"""Testes unitários das faixas de uso por questão do relatório do banco (RF-34, D-60, #85)."""

import pytest

from app.domain.rules import (
    BANK_REPORT_HIGH_ACCURACY_PCT,
    BANK_REPORT_LOW_ACCURACY_PCT,
    BANK_REPORT_MIN_SAMPLE,
    classify_question_usage_flags,
)


@pytest.mark.parametrize("sample_size", [0, 1, 3, 4])
def test_abaixo_da_amostra_minima_nao_classifica_faixa_d60(sample_size: int) -> None:
    """D-60: com menos de 5 alunos reais, nenhuma classificação automática é emitida."""
    assert BANK_REPORT_MIN_SAMPLE == 5
    flags = classify_question_usage_flags(
        sample_size=sample_size,
        correct_count=0,
        option_distribution={"A": 0, "B": sample_size, "C": 0, "D": 0},
        correct_keys=["A"],
    )
    assert flags == ()


def test_limites_exatos_de_baixa_e_alta_acuracia() -> None:
    assert BANK_REPORT_LOW_ACCURACY_PCT == 20.0
    assert BANK_REPORT_HIGH_ACCURACY_PCT == 95.0

    # Exatamente 20% não dispara low_accuracy; abaixo de 20% dispara
    assert (
        classify_question_usage_flags(
            sample_size=5,
            correct_count=1,
            option_distribution={"A": 1, "B": 1, "C": 1, "D": 1},
            correct_keys=["A"],
        )
        == ()
    )
    assert classify_question_usage_flags(
        sample_size=6,
        correct_count=1,
        option_distribution={"A": 2, "B": 1, "C": 1, "D": 1},
        correct_keys=["A"],
    ) == ("low_accuracy",)

    # Exatamente 95% não dispara high_accuracy; acima de 95% dispara
    assert (
        classify_question_usage_flags(
            sample_size=20,
            correct_count=19,
            option_distribution={"A": 19, "B": 1, "C": 0, "D": 0},
            correct_keys=["A"],
        )
        == ()
    )
    assert classify_question_usage_flags(
        sample_size=25,
        correct_count=24,
        option_distribution={"A": 24, "B": 1, "C": 0, "D": 0},
        correct_keys=["A"],
    ) == ("high_accuracy",)


def test_distrator_mais_escolhido_que_gabarito_e_combinacoes() -> None:
    # Empate (B=2, A=2) não dispara; estritamente maior (B=3 > A=2) dispara
    assert (
        classify_question_usage_flags(
            sample_size=5,
            correct_count=2,
            option_distribution={"A": 2, "B": 2, "C": 1, "D": 0},
            correct_keys=["A"],
        )
        == ()
    )
    assert classify_question_usage_flags(
        sample_size=5,
        correct_count=2,
        option_distribution={"A": 2, "B": 3, "C": 0, "D": 0},
        correct_keys=["A"],
    ) == ("distractor_beats_key",)

    # Baixa acurácia + distrator vencendo o gabarito
    assert classify_question_usage_flags(
        sample_size=6,
        correct_count=1,
        option_distribution={"A": 1, "B": 4, "C": 1, "D": 0},
        correct_keys=["A"],
    ) == ("low_accuracy", "distractor_beats_key")

    # Múltipla escolha: distrator vence a chave correta menos votada (C=1 < D=3)
    assert classify_question_usage_flags(
        sample_size=5,
        correct_count=2,
        option_distribution={"A": 4, "B": 0, "C": 1, "D": 3, "E": 0},
        correct_keys=["A", "C"],
    ) == ("distractor_beats_key",)


def test_classifica_pelas_contagens_exatas_sem_arredondar_antes_do_corte() -> None:
    """94,996% e 20,004% ficam dentro da faixa; 95,004% e 19,996% saem dela (A4).

    Com o acerto arredondado a 2 casas, 95,004% virava 95,00% e 19,996% virava 20,00%,
    e nenhum dos dois cruzaria o corte estrito.
    """
    dist = {"A": 1, "B": 0, "C": 0, "D": 0}
    # 23749/25000 = 94,996% ; 23751/25000 = 95,004%
    assert classify_question_usage_flags(25000, 23749, dist, ["A"]) == ()
    assert "high_accuracy" in classify_question_usage_flags(25000, 23751, dist, ["A"])
    # 5001/25000 = 20,004% ; 4999/25000 = 19,996%
    assert classify_question_usage_flags(25000, 5001, dist, ["A"]) == ()
    assert "low_accuracy" in classify_question_usage_flags(25000, 4999, dist, ["A"])
