"""Regras puras de domínio da study-api (RNF-15, ADR-0008, INV-41, INV-42).

Sem I/O, sem relógio global e sem aleatoriedade global (`now` e `seed` entram por parâmetro).
Usa somente a biblioteca padrão.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from random import Random
from types import MappingProxyType
from typing import Literal

from app.domain.entities import (
    MAX_LEITNER_BOX,
    MIN_LEITNER_BOX,
    Attempt,
    MockExamItem,
    MockExamKind,
    Question,
    ReviewState,
)
from app.domain.errors import ConflictError, ValidationError
from app.domain.exam_spec import (
    DOMAIN_IDS,
    DOMAINS,
    DOMAINS_BY_ID,
    PASSING_SCALED_SCORE,
    SCALE_MAX,
    SCALE_MIN,
    SCORED_QUESTIONS,
    TOPICS_BY_ID,
    UNSCORED_QUESTIONS,
    DomainId,
    TopicId,
)

DomainBand = Literal["forte", "atencao", "fraco"]
ReadinessLevel = Literal["inicial", "em_progresso", "quase_pronto"]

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

#: Quantidade padrão de questões do simulado de domínio (D-51).
DOMAIN_MOCK_EXAM_SIZE = 10

#: Cortes ajustáveis da faixa por domínio (D-09, PD-19, INV-55).
DOMAIN_STRONG_MIN_PCT = 85.0
DOMAIN_ATTENTION_MIN_PCT = 70.0
DOMAIN_LOW_SAMPLE_MIN = 10

#: Constantes ajustáveis de ponto fraco (D-06, PD-18, INV-52).
WEAK_TOPIC_MIN_ANSWERS = 3
WEAK_DOMAIN_MIN_ANSWERS = 10
WEAK_ACCURACY_THRESHOLD_PCT = 70.0
MAX_WEAK_POINTS = 3
INSUFFICIENT_DATA_MESSAGE = "ainda sem dados suficientes"

#: Limiar ajustável de questões repetidas no simulado completo (RF-32, D-59, INV-73).
REPEATED_SCORED_THRESHOLD = 10
REPEATED_WARNING_MESSAGE = "estimativa menos confiável: questões repetidas"

#: Limiares ajustáveis de prontidão (RF-12, Q-09, INV-40).
READINESS_EM_PROGRESSO_MIN_TOTAL = 10
READINESS_EM_PROGRESSO_ACCURACY = 50.0
READINESS_QUASE_PRONTO_MIN_PER_DOMAIN = 10
READINESS_QUASE_PRONTO_ACCURACY = 75.0
READINESS_FINAL_SPRINT_DAYS = 7
READINESS_FINAL_SPRINT_ACCURACY = 80.0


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


def _validate_leitner_box(box: int) -> None:
    if (
        isinstance(box, bool)
        or not isinstance(box, int)
        or not (MIN_LEITNER_BOX <= box <= MAX_LEITNER_BOX)
    ):
        raise ValidationError(
            f"Caixa de Leitner inválida: {box!r}. "
            f"Deve estar entre {MIN_LEITNER_BOX} e {MAX_LEITNER_BOX}."
        )


def update_leitner(
    box: int | None,
    correct: bool,
) -> int:
    """Calcula a nova caixa de Leitner após uma resposta (INV-18, INV-19, INV-20).

    Primeira resposta (`box is None`) parte de `CAIXA_INICIAL` (1, D-04):
    acertou -> caixa 2; errou -> caixa 1.
    Evento de domínio associado: `RevisaoAgendada` (EV-08, somente documentado — D-16).
    """
    current = CAIXA_INICIAL if box is None else box
    _validate_leitner_box(current)
    if correct:
        return min(current + 1, MAX_LEITNER_BOX)
    return MIN_LEITNER_BOX


def next_due(
    box: int,
    now: datetime,
) -> datetime:
    """Calcula a data da próxima revisão (`now + intervalo(box)`) (INV-20, INV-21).

    Evento de domínio associado: `RevisaoAgendada` (EV-08, somente documentado — D-16).
    """
    _validate_leitner_box(box)
    return now + timedelta(days=LEITNER_INTERVAL_DAYS[box])


# --- Composição e seleção de simulado (RN-05, RN-10, D-11, D-51, D-57, INV-24/26/59/67/68)


def mock_exam_composition(total: int, weights: Mapping[str, int]) -> dict[str, int]:
    """Distribui `total` pelos pesos usando o método do maior resto (INV-24, RN-05).

    Política para pesos que não somam 100: rejeita com `ValidationError` (INV-51).
    Desempate determinístico por `(-remainder, -weight, domain_id)`.
    """
    if total < 0:
        raise ValidationError("Total de questões do simulado não pode ser negativo.")
    if not weights:
        raise ValidationError("Mapa de pesos não pode ser vazio.")
    if any(w <= 0 for w in weights.values()):
        raise ValidationError("Todos os pesos devem ser positivos.")
    if sum(weights.values()) != 100:
        raise ValidationError("Os pesos dos domínios devem somar exatamente 100 (INV-51).")

    quotas: dict[str, int] = {dom: (total * w) // 100 for dom, w in weights.items()}
    remainders: dict[str, int] = {dom: (total * w) % 100 for dom, w in weights.items()}
    leftover = total - sum(quotas.values())

    order = sorted(weights.keys(), key=lambda dom: (-remainders[dom], -weights[dom], dom))
    for dom in order[:leftover]:
        quotas[dom] += 1
    return quotas


def full_mock_exam_targets() -> tuple[
    dict[DomainId, int], dict[DomainId, int], dict[DomainId, int]
]:
    """Retorna `(pontuadas, nao_pontuadas, total)` por domínio a partir do `exam_spec` (D-57/58)."""
    weights: dict[str, int] = {d.id: d.weight for d in DOMAINS}
    scored_raw = mock_exam_composition(SCORED_QUESTIONS, weights)
    unscored_raw = mock_exam_composition(UNSCORED_QUESTIONS, weights)
    scored: dict[DomainId, int] = {d.id: scored_raw[d.id] for d in DOMAINS}
    unscored: dict[DomainId, int] = {d.id: unscored_raw[d.id] for d in DOMAINS}
    total: dict[DomainId, int] = {d.id: scored[d.id] + unscored[d.id] for d in DOMAINS}
    return scored, unscored, total


def _rank_least_seen(
    pool: list[Question],
    last_seen_by_qid: Mapping[str, datetime],
    rng: Random,
) -> list[Question]:
    unseen = [q for q in pool if q.id not in last_seen_by_qid]
    seen = [q for q in pool if q.id in last_seen_by_qid]
    rng.shuffle(unseen)
    seen.sort(key=lambda q: (last_seen_by_qid[q.id], q.id))
    return [*unseen, *seen]


def select_mock_exam_items(
    questions: Sequence[Question],
    attempts: Sequence[Attempt],
    *,
    kind: MockExamKind,
    seed: int,
    domain: DomainId | None = None,
    excluded_question_ids: Collection[str] = (),
    deprioritized_question_ids: Collection[str] = (),
    domain_exam_size: int = DOMAIN_MOCK_EXAM_SIZE,
) -> tuple[MockExamItem, ...]:
    """Seleciona e embaralha os itens do simulado preferindo questões menos vistas (D-11, INV-26).

    Exclui inativas (INV-64) e `excluded_question_ids` (INV-59).
    `deprioritized_question_ids` (questões em simulados de domínio em andamento) entram por
    último no simulado completo somente quando faltam livres (exceção da INV-59).
    """
    rng = Random(seed)  # nosec B311  # PRNG determinístico para sorteio pedagógico
    excluded = frozenset(excluded_question_ids)
    deprioritized = frozenset(deprioritized_question_ids)

    last_seen: dict[str, datetime] = {}
    for attempt in attempts:
        prev = last_seen.get(attempt.question_id)
        if prev is None or attempt.answered_at > prev:
            last_seen[attempt.question_id] = attempt.answered_at

    eligible = sorted(
        (q for q in questions if q.is_active and q.id not in excluded),
        key=lambda q: q.id,
    )

    def _ordered_for_domain(dom: DomainId) -> list[Question]:
        free = [q for q in eligible if q.domain == dom and q.id not in deprioritized]
        dep = [q for q in eligible if q.domain == dom and q.id in deprioritized]
        return [*_rank_least_seen(free, last_seen, rng), *_rank_least_seen(dep, last_seen, rng)]

    raw_items: list[tuple[str, bool]] = []
    if kind == "full":
        scored_counts, _, total_counts = full_mock_exam_targets()
        for dom in DOMAIN_IDS:
            needed = total_counts[dom]
            ordered = _ordered_for_domain(dom)
            if len(ordered) < needed:
                raise ConflictError(
                    f"Banco insuficiente no domínio {dom}: precisa de {needed}, há {len(ordered)}."
                )
            chosen = ordered[:needed]
            rng.shuffle(chosen)
            scored_n = scored_counts[dom]
            for idx, q in enumerate(chosen):
                raw_items.append((q.id, idx < scored_n))
    else:
        if domain is None:
            raise ValidationError("Simulado de domínio exige o parâmetro `domain`.")
        ordered = _ordered_for_domain(domain)
        for q in ordered[:domain_exam_size]:
            raw_items.append((q.id, True))

    rng.shuffle(raw_items)
    return tuple(
        MockExamItem(position=pos, question_id=qid, scored=scored)
        for pos, (qid, scored) in enumerate(raw_items, start=1)
    )


# --- Correção determinística e nota estimada (RF-06, RF-10, RN-03, RN-04, ADR-0009) ---


def grade(question: Question, selected: Sequence[str]) -> bool:
    """Corrige uma resposta de forma exata, sem nota parcial e sem ordem (INV-13, INV-14)."""
    cleaned = [k.strip() for k in selected]
    invalid = [k for k in cleaned if k not in question.options]
    if invalid:
        raise ValidationError(f"Alternativa(s) fora das opções da questão: {invalid}.")
    if not cleaned:
        return False
    return frozenset(cleaned) == frozenset(question.correct_keys)


@dataclass(frozen=True)
class ExamScore:
    """Resultado numérico do simulado completo (estimativa linear, nunca nota oficial AWS)."""

    score_pct: float
    estimated_scaled_score: int
    passed: bool


def score_exam(correct: int, total: int) -> ExamScore:
    """Calcula percentual e nota estimada linear 100–1000 sobre as pontuadas (ADR-0009, INV-31).

    Arredondamento: `score_pct` usa 2 casas decimais e `estimated_scaled_score` usa `round()`
    padrão do Python (arredondamento metade-para-o-par, ex.: `score_exam(1, 8)` → `212`).
    """
    if total <= 0:
        raise ValidationError("Total de questões pontuadas deve ser maior que zero.")
    if correct < 0 or correct > total:
        raise ValidationError("Número de acertos deve estar entre 0 e total.")

    ratio = correct / total
    score_pct = round(ratio * 100.0, 2)
    estimated = round(SCALE_MIN + ratio * (SCALE_MAX - SCALE_MIN))
    return ExamScore(
        score_pct=score_pct,
        estimated_scaled_score=estimated,
        passed=estimated >= PASSING_SCALED_SCORE,
    )


@dataclass(frozen=True)
class DomainBandResult:
    """Percentual e faixa por domínio, sem nota de 100 a 1000 (D-09, PD-19, INV-55)."""

    accuracy_pct: float
    band: DomainBand
    low_sample_warning: bool


def evaluate_domain_band(
    correct: int,
    total: int,
    *,
    low_sample_threshold: int = DOMAIN_LOW_SAMPLE_MIN,
) -> DomainBandResult:
    """Classifica o acerto de um domínio em `forte`, `atencao` ou `fraco` (PD-19, INV-55)."""
    if total == 0:
        return DomainBandResult(accuracy_pct=0.0, band="fraco", low_sample_warning=True)

    raw_pct = (correct / total) * 100.0
    if raw_pct >= DOMAIN_STRONG_MIN_PCT:
        band: DomainBand = "forte"
    elif raw_pct >= DOMAIN_ATTENTION_MIN_PCT:
        band = "atencao"
    else:
        band = "fraco"
    return DomainBandResult(
        accuracy_pct=round(raw_pct, 2),
        band=band,
        low_sample_warning=total < low_sample_threshold,
    )


def evaluate_full_mock_exam(
    items: Sequence[MockExamItem],
    graded_by_qid: Mapping[str, bool],
    domain_by_qid: Mapping[str, DomainId],
) -> tuple[ExamScore, dict[DomainId, DomainBandResult]]:
    """Calcula nota estimada e faixas por domínio usando **apenas** os itens pontuados (INV-70)."""
    scored_items = [item for item in items if item.scored]
    total_correct = sum(1 for item in scored_items if graded_by_qid.get(item.question_id, False))
    exam_score = score_exam(total_correct, len(scored_items))

    domain_counts: dict[DomainId, list[int]] = {}
    for item in scored_items:
        dom = domain_by_qid[item.question_id]
        counts = domain_counts.setdefault(dom, [0, 0])
        counts[0] += 1
        if graded_by_qid.get(item.question_id, False):
            counts[1] += 1

    by_domain = {
        dom: evaluate_domain_band(counts[1], counts[0]) for dom, counts in domain_counts.items()
    }
    return exam_score, by_domain


# --- Ponto fraco, repetidas e prontidão (D-06, RF-32, RF-12, INV-40, INV-52, INV-73) --


@dataclass(frozen=True)
class WeakPoint:
    """Ponto fraco detectado por domínio ou tópico (D-06, INV-52)."""

    kind: Literal["domain", "topic"]
    id: str
    name_pt: str
    answered: int
    accuracy_pct: float


def detect_weak_points(
    domain_stats: Mapping[DomainId, DomainAccuracy],
    topic_stats: Mapping[TopicId, DomainAccuracy],
    *,
    min_topic_answers: int = WEAK_TOPIC_MIN_ANSWERS,
    min_domain_answers: int = WEAK_DOMAIN_MIN_ANSWERS,
    threshold_pct: float = WEAK_ACCURACY_THRESHOLD_PCT,
    max_items: int = MAX_WEAK_POINTS,
) -> tuple[list[WeakPoint], str | None]:
    """Lista até `max_items` pontos fracos (pior ao melhor) ou mensagem de dados insuficientes."""
    candidates: list[WeakPoint] = []
    has_eligible_sample = False

    for dom, stats in domain_stats.items():
        if stats.answered >= min_domain_answers:
            has_eligible_sample = True
            raw_pct = stats.accuracy * 100.0
            if raw_pct < threshold_pct:
                candidates.append(
                    WeakPoint(
                        kind="domain",
                        id=dom,
                        name_pt=DOMAINS_BY_ID[dom].name_pt,
                        answered=stats.answered,
                        accuracy_pct=round(raw_pct, 2),
                    )
                )

    for top, stats in topic_stats.items():
        if stats.answered >= min_topic_answers:
            has_eligible_sample = True
            raw_pct = stats.accuracy * 100.0
            if raw_pct < threshold_pct:
                candidates.append(
                    WeakPoint(
                        kind="topic",
                        id=top,
                        name_pt=TOPICS_BY_ID[top].name_pt,
                        answered=stats.answered,
                        accuracy_pct=round(raw_pct, 2),
                    )
                )

    if not has_eligible_sample:
        return [], INSUFFICIENT_DATA_MESSAGE

    candidates.sort(key=lambda wp: (wp.accuracy_pct, wp.kind, wp.id))
    return candidates[:max_items], None


def repeated_questions_warning(
    repeated_scored_count: int,
    *,
    threshold: int = REPEATED_SCORED_THRESHOLD,
) -> str | None:
    """Retorna o rótulo de estimativa menos confiável a partir do limiar (RF-32, D-59, INV-73)."""
    if repeated_scored_count < 0:
        raise ValidationError("Contagem de questões repetidas não pode ser negativa.")
    if repeated_scored_count >= threshold:
        return REPEATED_WARNING_MESSAGE
    return None


def readiness(
    overall_accuracy_pct: float | None,
    scored_answered_by_domain: Mapping[DomainId, int],
    days_to_exam: int | None,
) -> ReadinessLevel:
    """Classifica prontidão em `inicial`, `em_progresso` ou `quase_pronto` (RF-12, Q-09, INV-40).

    Limiares (decisão da F1-07):
    - `inicial`: sem histórico, menos de 10 respostas pontuadas no total ou acerto geral < 50%.
    - `quase_pronto`: acerto geral >= 75% (ou >= 80% se faltarem 0 a 7 dias para a prova) e pelo
      menos 10 respostas pontuadas em cada um dos 4 domínios do exame.
    - `em_progresso`: demais casos com >= 10 respostas pontuadas e acerto geral >= 50%.
    """
    total_scored = sum(scored_answered_by_domain.values())
    if overall_accuracy_pct is None or total_scored < READINESS_EM_PROGRESSO_MIN_TOTAL:
        return "inicial"
    if overall_accuracy_pct < READINESS_EM_PROGRESSO_ACCURACY:
        return "inicial"

    all_domains_covered = all(
        scored_answered_by_domain.get(dom, 0) >= READINESS_QUASE_PRONTO_MIN_PER_DOMAIN
        for dom in DOMAIN_IDS
    )
    if all_domains_covered and overall_accuracy_pct >= READINESS_QUASE_PRONTO_ACCURACY:
        in_final_sprint = (
            days_to_exam is not None and 0 <= days_to_exam <= READINESS_FINAL_SPRINT_DAYS
        )
        if not in_final_sprint or overall_accuracy_pct >= READINESS_FINAL_SPRINT_ACCURACY:
            return "quase_pronto"
    return "em_progresso"


# --- Relatório do banco: faixas de uso por questão (RF-34, D-60, issue #85) ------------

#: Amostra mínima de alunos reais para ativar classificação automática por faixa (D-60).
BANK_REPORT_MIN_SAMPLE = 5
#: Acerto na 1ª tentativa estritamente abaixo deste percentual sinaliza questão muito difícil.
BANK_REPORT_LOW_ACCURACY_PCT = 20.0
#: Acerto na 1ª tentativa estritamente acima deste percentual sinaliza questão fácil demais.
BANK_REPORT_HIGH_ACCURACY_PCT = 95.0

QuestionUsageFlag = Literal["low_accuracy", "high_accuracy", "distractor_beats_key"]


def classify_question_usage_flags(
    sample_size: int,
    correct_count: int,
    option_distribution: Mapping[str, int],
    correct_keys: Sequence[str],
    *,
    min_sample: int = BANK_REPORT_MIN_SAMPLE,
    low_accuracy_pct: float = BANK_REPORT_LOW_ACCURACY_PCT,
    high_accuracy_pct: float = BANK_REPORT_HIGH_ACCURACY_PCT,
) -> tuple[QuestionUsageFlag, ...]:
    """Classifica sinais de revisão de uma questão ativa (RF-34, D-60).

    - Abaixo de `min_sample` (padrão 5 alunos): retorna `()` (D-60: desligado no MVP
      com poucos alunos; a lista sai ordenada pelo acerto e a pessoa decide).
    - Com `sample_size >= min_sample`:
      - `low_accuracy`: acerto < `low_accuracy_pct` (padrão 20%);
      - `high_accuracy`: acerto > `high_accuracy_pct` (padrão 95%);
      - `distractor_beats_key`: alguma alternativa errada foi mais escolhida que o gabarito
        (em múltipla escolha, mais escolhida que a chave correta menos votada).
    """
    if sample_size < min_sample or sample_size <= 0:
        return ()

    # Compara as contagens exatas (acerto% = correct_count * 100 / sample_size) sem arredondar:
    # 94,996% não vira 95,00% antes do corte. O arredondamento é só da exibição.
    flags: list[QuestionUsageFlag] = []
    if correct_count * 100 < low_accuracy_pct * sample_size:
        flags.append("low_accuracy")
    if correct_count * 100 > high_accuracy_pct * sample_size:
        flags.append("high_accuracy")

    correct_set = set(correct_keys)
    if not correct_set:
        # Gabarito vazio é dado corrompido; falhar alto em vez de omitir a flag em silêncio.
        raise ValueError("gabarito (correct_keys) vazio")
    min_correct_votes = min(option_distribution.get(k, 0) for k in correct_set)
    wrong_votes = [cnt for k, cnt in option_distribution.items() if k not in correct_set]
    if wrong_votes and max(wrong_votes) > min_correct_votes:
        flags.append("distractor_beats_key")

    return tuple(flags)
