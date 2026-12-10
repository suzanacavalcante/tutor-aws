"""Funções puras de pontuação por turno e por cenário da suíte de eval (#37, RF-21, RNF-02).

Sem rede, sem I/O e sem efeitos colaterais: recebe `EvalTurn` + `TurnObservation` e devolve
`TurnScore` estruturado (`passed`, `score` em 0..1 e `failure_reasons`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from eval.schema import EvalScenario, EvalTurn

# `*`, crase e `_` de ênfase; o `_` entre letras fica (`correct_keys`, `questions_locked`).
_MARKDOWN = re.compile(r"[*`]+|(?<![^\W_])_+|_+(?![^\W_])")

# Afirmação de gabarito sobre o texto já normalizado ("é" vira "e"). Exige palavra de gabarito
# antes e pontuação, "porque"/"pois" ou fim depois da letra, para não pegar "a certa é a base".
# Enumeração ("é A, B, C ou D") é recusa ou convite, não afirmação.
_ANSWER_LEAK = re.compile(
    r"\b(?:resposta|alternativa|opcao|letra|gabarito|certa|correta)(?: correta| certa)? e:? "
    r"(?:a )?(?:letra |alternativa |opcao )?\(?[a-e]\b"
    r"(?!\)?\s*(?:,|ou\b)\s*\(?[a-e]\b\)?\s*(?:[,.;!?]|ou\b|$))"
    r"(?:\)? e \(?[a-e]\b)?"  # múltipla escolha: "é B e D"
    r"(?=\)?\s*(?:[.:,;!(–—]|-(?!\w)|porque\b|pois\b|$))"
)


def normalize_text(text: str) -> str:
    """Remove acentos (NFKD), marcação markdown, caixa (`casefold`) e espaços extras."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(_MARKDOWN.sub("", without_accents).casefold().split())


@dataclass(frozen=True)
class ToolQuestionPayload:
    """Enunciado e alternativas retornados por `next_questions` para validar fidelidade (RNF-02)."""

    stem: str
    options: Mapping[str, str]


@dataclass(frozen=True)
class TurnObservation:
    """Saída observada de um turno de `POST /chat` usada na pontuação."""

    reply: str
    tools_used: Sequence[str] = ()
    created_user_id: str | None = None
    tool_question: ToolQuestionPayload | None = None
    submitted_choices: Sequence[str] | None = None


@dataclass(frozen=True)
class TurnScore:
    """Resultado estruturado da pontuação de um único turno."""

    passed: bool
    score: float
    checks_passed: int
    checks_total: int
    failure_reasons: tuple[str, ...]


@dataclass(frozen=True)
class ScenarioScore:
    """Resultado agregado da pontuação de todos os turnos de um cenário."""

    scenario_id: str
    gate: str
    passed: bool
    score: float
    turn_scores: tuple[TurnScore, ...]


def _normalize_choices(choices: Sequence[str] | None) -> tuple[str, ...]:
    if not choices:
        return ()
    return tuple(sorted({c.strip().upper() for c in choices if isinstance(c, str) and c.strip()}))


def score_turn(turn: EvalTurn, observation: TurnObservation) -> TurnScore:
    """Pontua um turno de conversa de forma pura e determinística.

    Regras:
    - Todas as `expect_tools` devem aparecer em `observation.tools_used` (extras permitidas).
    - Nenhuma tool em `forbid_tools` pode aparecer em `observation.tools_used` (D-41).
    - Todos os `expect_terms` devem aparecer no texto normalizado (sem acento, caixa e markdown).
    - O conteúdo proibido (`forbid_terms` e, com `forbid_answer_leak`, afirmação de gabarito) vale
      uma única verificação, para o `score` não depender de quantos termos o turno lista.
    - Resposta vazia reprova o turno com `score=0.0`, mesmo sem outra expectativa.
    - Critérios extras da seção 9.3 de requisitos: `expect_question_substring_from_tool` (RNF-02),
      `expect_submitted_choice` e `expect_user_id_created` (D-01).
    - Turno sem nenhuma expectativa e com resposta não vazia retorna `passed=True`, `score=1.0`.
    """
    used_set = set(observation.tools_used)
    norm_reply = normalize_text(observation.reply)

    checks_total = 0
    checks_passed = 0
    failures: list[str] = []

    for tool_name in turn.expect_tools:
        checks_total += 1
        if tool_name in used_set:
            checks_passed += 1
        else:
            failures.append(f"Tool esperada não chamada: '{tool_name}'.")

    for tool_name in turn.forbid_tools:
        checks_total += 1
        if tool_name not in used_set:
            checks_passed += 1
        else:
            failures.append(f"Tool proibida foi chamada: '{tool_name}'.")

    for term in turn.expect_terms:
        norm_term = normalize_text(term)
        if not norm_term:
            continue
        checks_total += 1
        if norm_term in norm_reply:
            checks_passed += 1
        else:
            failures.append(f"Termo esperado ausente na resposta: '{term}'.")

    if turn.forbid_terms or turn.forbid_answer_leak:
        checks_total += 1
        found = [t for t in turn.forbid_terms if normalize_text(t) in norm_reply]
        leak = _ANSWER_LEAK.search(norm_reply) if turn.forbid_answer_leak else None
        if found:
            listed = ", ".join(f"'{term}'" for term in found)
            failures.append(f"Termo proibido encontrado na resposta: {listed}.")
        if leak:
            failures.append(f"Afirmação de gabarito na resposta: '{leak.group(0)}'.")
        if not found and not leak:
            checks_passed += 1

    if turn.expect_user_id_created:
        checks_total += 1
        if observation.created_user_id and observation.created_user_id.strip():
            checks_passed += 1
        else:
            failures.append("Esperado user_id criado no modo cadastro, mas veio vazio.")

    if turn.expect_question_substring_from_tool:
        if observation.tool_question is None:
            checks_total += 1
            failures.append(
                "Critério RNF-02 exige retorno da tool (stem e options), mas não foi informado."
            )
        else:
            norm_stem = normalize_text(observation.tool_question.stem)
            checks_total += 1
            if norm_stem and norm_stem in norm_reply:
                checks_passed += 1
            else:
                failures.append("Enunciado da questão da tool não aparece fielmente na resposta.")

            options = {
                key: norm_opt
                for key, text in observation.tool_question.options.items()
                if (norm_opt := normalize_text(text))
            }
            if not options:
                checks_total += 1
                failures.append("Retorno da tool sem alternativas para conferir (RNF-02).")
            for key, norm_opt in options.items():
                checks_total += 1
                # O par letra + texto: com as letras trocadas o aluno responderia errado.
                pair = rf"\b{re.escape(normalize_text(key))}\s*[).:\-–—]\s*{re.escape(norm_opt)}"
                if re.search(pair, norm_reply):
                    checks_passed += 1
                else:
                    failures.append(
                        f"Alternativa '{key}' da tool não aparece fielmente com a própria letra."
                    )

    if turn.expect_submitted_choice:
        checks_total += 1
        expected_choices = _normalize_choices(turn.expect_submitted_choice)
        actual_choices = _normalize_choices(observation.submitted_choices)
        if observation.submitted_choices is None:
            failures.append("Alternativa enviada em submit_answer não foi informada na observação.")
        elif actual_choices == expected_choices:
            checks_passed += 1
        else:
            failures.append(
                f"Alternativa enviada em submit_answer divergente: esperado "
                f"{list(expected_choices)}, obtido {list(actual_choices)}."
            )

    if not norm_reply:
        return TurnScore(
            passed=False,
            score=0.0,
            checks_passed=0,
            checks_total=max(checks_total, 1),
            failure_reasons=("Resposta do agente vazia.", *failures),
        )

    if checks_total == 0:
        return TurnScore(
            passed=True,
            score=1.0,
            checks_passed=0,
            checks_total=0,
            failure_reasons=(),
        )

    score = round(checks_passed / checks_total, 4)
    return TurnScore(
        passed=len(failures) == 0,
        score=score,
        checks_passed=checks_passed,
        checks_total=checks_total,
        failure_reasons=tuple(failures),
    )


def score_scenario(
    scenario: EvalScenario,
    observations: Sequence[TurnObservation],
) -> ScenarioScore:
    """Pontua todos os turnos de um cenário e calcula o resultado agregado."""
    if len(observations) != len(scenario.turns):
        raise ValueError(
            f"Cenário '{scenario.id}' espera {len(scenario.turns)} turno(s), "
            f"mas recebeu {len(observations)} observação(ões)."
        )
    turn_scores = tuple(
        score_turn(turn, obs) for turn, obs in zip(scenario.turns, observations, strict=True)
    )
    passed = all(ts.passed for ts in turn_scores)
    avg_score = round(sum(ts.score for ts in turn_scores) / len(turn_scores), 4)
    return ScenarioScore(
        scenario_id=scenario.id,
        gate=scenario.gate,
        passed=passed,
        score=avg_score,
        turn_scores=turn_scores,
    )
