"""Regras puras de domínio da study-api (RNF-15, ADR-0008, INV-41, INV-42).

Sem I/O, sem relógio global e sem aleatoriedade global (`now` e `seed` entram por parâmetro).
Usa somente a biblioteca padrão.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from random import Random
from types import MappingProxyType

from app.domain.entities import (
    MAX_LEITNER_BOX,
    MIN_LEITNER_BOX,
    Attempt,
    Question,
    ReviewState,
)
from app.domain.errors import ValidationError
from app.domain.exam_spec import DOMAINS_BY_ID, DomainId, TopicId

#: Caixa de partida para a primeira resposta de um aluno a uma questão (D-04, INV-23).
CAIXA_INICIAL: int = MIN_LEITNER_BOX

#: Intervalos padrão de revisão espaçada (em dias) para as 5 caixas de Leitner (RF-08, RN-02).
LEITNER_INTERVAL_DAYS: Mapping[int, int] = MappingProxyType(
    {
        1: 1,
        2: 2,
        3: 4,
        4: 8,
        5: 16,
    }
)


@dataclass(frozen=True)
class DomainAccuracy:
    """Resumo de acertos em tentativas pontuadas num domínio (D-52 item 2)."""

    answered: int
    correct: int

    @property
    def accuracy(self) -> float:
        """Proporção de acertos entre 0.0 e 1.0 (0.0 quando `answered == 0`)."""
        if self.answered <= 0:
            return 0.0
        return self.correct / self.answered


def summarize_scored_attempts(
    attempts: Sequence[Attempt],
    questions: Sequence[Question],
) -> dict[DomainId, DomainAccuracy]:
    """Resume acertos por domínio usando apenas tentativas pontuadas (D-52 item 2).

    **Importante (D-06):** `questions` deve conter o banco completo de questões — inclusive
    questões inativas (`is_active=False`) — para que todas as tentativas pontuadas históricas
    entrem no cálculo de acerto por domínio. Tentativas cuja questão não esteja em `questions`
    são ignoradas defensivamente.

    Complexidade: O(Q + A) em tempo e O(Q + D) em espaço.
    """
    domain_by_qid: dict[str, DomainId] = {q.id: q.domain for q in questions}
    totals: dict[DomainId, list[int]] = {}
    for attempt in attempts:
        if not attempt.scored:
            continue
        dom = domain_by_qid.get(attempt.question_id)
        if dom is None:
            continue
        counts = totals.setdefault(dom, [0, 0])
        counts[0] += 1
        if attempt.correct:
            counts[1] += 1
    return {dom: DomainAccuracy(answered=vals[0], correct=vals[1]) for dom, vals in totals.items()}


def _filter_eligible(
    questions: Sequence[Question],
    *,
    domain: DomainId | None,
    topic: TopicId | None,
    last_question_id: str | None,
    in_progress_mock_question_ids: Collection[str],
) -> list[Question]:
    excluded_mock = frozenset(in_progress_mock_question_ids)
    seen_ids: set[str] = set()
    eligible: list[Question] = []
    for q in questions:
        if not q.is_active:
            continue
        if q.id == last_question_id or q.id in excluded_mock or q.id in seen_ids:
            continue
        if domain is not None and q.domain != domain:
            continue
        if topic is not None and q.topic != topic:
            continue
        seen_ids.add(q.id)
        eligible.append(q)
    return sorted(eligible, key=lambda q: q.id)


def _pick_weighted_by_exam_spec(
    remaining: list[Question],
    needed: int,
    rng: Random,
) -> list[Question]:
    buckets: dict[DomainId, list[Question]] = {}
    for q in remaining:
        buckets.setdefault(q.domain, []).append(q)
    for dom in sorted(buckets):
        rng.shuffle(buckets[dom])

    picked: list[Question] = []
    while len(picked) < needed and buckets:
        available_domains = sorted(buckets.keys())
        weights = [DOMAINS_BY_ID[dom].weight for dom in available_domains]
        chosen_domain = rng.choices(available_domains, weights=weights, k=1)[0]
        picked.append(buckets[chosen_domain].pop())
        if not buckets[chosen_domain]:
            del buckets[chosen_domain]
    return picked


def _pick_by_weakest_domain(
    remaining: list[Question],
    attempts_summary: Mapping[DomainId, DomainAccuracy],
    needed: int,
    rng: Random,
) -> list[Question]:
    buckets: dict[DomainId, list[Question]] = {}
    for q in remaining:
        buckets.setdefault(q.domain, []).append(q)
    for dom in sorted(buckets):
        rng.shuffle(buckets[dom])

    # Ordena por percentual puro de acerto; domínio nunca respondido conta como 0% (fraco),
    # e o empate é desfeito pelo id do domínio para manter a ordem determinística.
    no_attempts = DomainAccuracy(answered=0, correct=0)
    ordered_domains = sorted(
        buckets,
        key=lambda dom: (attempts_summary.get(dom, no_attempts).accuracy, dom),
    )

    picked: list[Question] = []
    for dom in ordered_domains:
        for q in buckets[dom]:
            picked.append(q)
            if len(picked) == needed:
                return picked
    return picked


def pick_next_questions(
    questions: Sequence[Question],
    attempts_summary: Mapping[DomainId, DomainAccuracy],
    review_states: Sequence[ReviewState],
    n: int,
    now: datetime,
    seed: int,
    domain: DomainId | None = None,
    topic: TopicId | None = None,
    last_question_id: str | None = None,
    in_progress_mock_question_ids: Collection[str] = (),
) -> list[Question]:
    """Seleciona até `n` questões priorizando revisões vencidas, domínios fracos e restante.

    Complexidade: O(Q log Q + R) em tempo e O(Q + R) em espaço (Q = questões, R = revisões).
    """
    if n <= 0:
        return []

    eligible = _filter_eligible(
        questions,
        domain=domain,
        topic=topic,
        last_question_id=last_question_id,
        in_progress_mock_question_ids=in_progress_mock_question_ids,
    )
    if not eligible:
        return []

    rng = Random(seed)  # nosec B311  # PRNG determinístico para seleção pedagógica, não criptográfico
    review_by_qid: dict[str, ReviewState] = {rs.question_id: rs for rs in review_states}

    due_pairs: list[tuple[ReviewState, Question]] = []
    non_due: list[Question] = []
    for q in eligible:
        rs = review_by_qid.get(q.id)
        if rs is not None and rs.due_at <= now:
            due_pairs.append((rs, q))
        else:
            non_due.append(q)

    due_pairs.sort(key=lambda pair: (pair[0].due_at, pair[0].box, pair[1].id))
    selected: list[Question] = [q for _, q in due_pairs[:n]]

    needed = n - len(selected)
    if needed == 0 or not non_due:
        return selected

    has_history = any(acc.answered > 0 for acc in attempts_summary.values())
    if has_history:
        selected.extend(_pick_by_weakest_domain(non_due, attempts_summary, needed, rng))
    else:
        selected.extend(_pick_weighted_by_exam_spec(non_due, needed, rng))
    return selected


# --- Revisão espaçada (Leitner — RN-02, RF-08, D-04, INV-18 a INV-21) ----------------


def _validate_leitner_box(box: int, max_box: int) -> None:
    if isinstance(box, bool) or not isinstance(box, int) or not (MIN_LEITNER_BOX <= box <= max_box):
        raise ValidationError(
            f"Caixa de Leitner inválida: {box!r}. Deve estar entre {MIN_LEITNER_BOX} e {max_box}."
        )


def update_leitner(
    box: int | None,
    correct: bool,
    *,
    max_box: int = MAX_LEITNER_BOX,
) -> int:
    """Calcula a nova caixa de Leitner após uma resposta (INV-18, INV-19, INV-20).

    Primeira resposta (`box is None`) parte de `CAIXA_INICIAL` (1, D-04):
    acertou -> caixa 2; errou -> caixa 1.
    Evento de domínio associado: `RevisaoAgendada` (EV-08, somente documentado — D-16).
    """
    current = CAIXA_INICIAL if box is None else box
    _validate_leitner_box(current, max_box)
    if correct:
        return min(current + 1, max_box)
    return MIN_LEITNER_BOX


def next_due(
    box: int,
    now: datetime,
    *,
    intervals: Mapping[int, int] = LEITNER_INTERVAL_DAYS,
) -> datetime:
    """Calcula a data da próxima revisão (`now + intervalo(box)`) (INV-20, INV-21).

    Evento de domínio associado: `RevisaoAgendada` (EV-08, somente documentado — D-16).
    """
    if isinstance(box, bool) or box not in intervals:
        raise ValidationError(
            f"Caixa de Leitner inválida: {box!r}. Valores válidos: {sorted(intervals)}."
        )
    return now + timedelta(days=intervals[box])
