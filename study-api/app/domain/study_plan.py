"""Cronograma de estudo calculado pelo progresso (issue #133, RF-37, ADR-0018).

Função pura: sem I/O, sem relógio e sem LLM. Os dias até a prova chegam prontos (quem chama
calcula com o relógio injetado). A mesma entrada gera sempre o mesmo plano. Usa só a biblioteca
padrão e os valores do exame (`exam_spec`).

Regra, em resumo:

1. **Estado de cada tópico.** Com menos de `MIN_ANSWERS` respostas não há evidência: ``a_estudar``
   (``novo`` se não há nenhuma, ``pouca_pratica`` se há 1 ou 2). Com evidência, ``revisar`` se o
   acerto está abaixo de `MASTERY_PCT` (``acuracia_baixa``) ou se há revisão vencida
   (``revisao_vencida``); senão ``visto`` (``dominado``).
2. **Prioridade do que falta.** (a) ``revisar`` por acerto baixo, pontos fracos e domínios fracos
   primeiro, depois do pior acerto ao melhor; (b) ``revisar`` só por revisão vencida; (c)
   ``a_estudar``, domínio fraco antes, depois maior peso do exame, depois quem já começou, por
   fim a ordem do guia. O desempate final é sempre a ordem do guia (determinismo).
3. **Calendário.** Até 7 dias: um período por dia com `TOPICS_PER_DAY` tópicos; o que não cabe
   fica em ``unscheduled`` (priorizamos os fracos). A partir de 8 dias: semanas (até `MAX_WEEKS`),
   com o trabalho dividido de forma pareja. Sem data: semanas de `TOPICS_PER_WEEK_NO_DATE`
   tópicos. Prova passada: sem períodos, só o resumo.
"""

from dataclasses import dataclass
from math import ceil
from typing import Literal

from app.domain.exam_spec import DOMAINS_BY_ID, TOPICS, TOPICS_BY_ID, DomainId, TopicId

#: Respostas mínimas para haver evidência sobre um tópico (mesmo mínimo dos pontos fracos).
MIN_ANSWERS = 3
#: Acerto (%) a partir do qual o tópico conta como visto (mesmo limiar dos pontos fracos).
MASTERY_PCT = 70.0
#: Até esta quantidade de dias o plano é diário.
DAILY_MAX_DAYS = 7
TOPICS_PER_DAY = 2
#: Teto de semanas do plano: prova distante não vira um plano de meses.
MAX_WEEKS = 8
TOPICS_PER_WEEK_NO_DATE = 3

PlanMode = Literal["sem_data", "prova_passada", "diario", "semanal"]
TopicStatus = Literal["a_estudar", "revisar", "visto"]
TopicReason = Literal["novo", "pouca_pratica", "acuracia_baixa", "revisao_vencida", "dominado"]
PeriodKind = Literal["dia", "semana"]

NOTICE_NO_DATE = (
    "Sem data da prova cadastrada: o ritmo é fixo. Informe a data da prova ao tutor para ajustar "
    "o cronograma."
)
NOTICE_PAST = "A data da prova já passou. Informe uma nova data ao tutor para gerar um cronograma."
NOTICE_ALL_COVERED = (
    "Você cobriu todos os tópicos. Mantenha as revisões em dia e faça simulados para treinar o "
    "tempo de prova."
)
NOTICE_SHORT = (
    "Poucos dias até a prova: os tópicos mais fracos vêm primeiro e o que não cabe fica de fora."
)
NOTICE_FAR = (
    f"Prova distante: o plano mostra as próximas {MAX_WEEKS} semanas e muda conforme você estuda."
)


@dataclass(frozen=True)
class TopicSnapshot:
    """Desempenho do aluno em um tópico."""

    topic: TopicId
    answered: int
    correct: int

    def __post_init__(self) -> None:
        if self.answered < 0 or not 0 <= self.correct <= self.answered:
            raise ValueError("Contagens do tópico inválidas.")

    @property
    def accuracy_pct(self) -> float:
        return round(self.correct / self.answered * 100.0, 2) if self.answered else 0.0


@dataclass(frozen=True)
class PlanItem:
    topic: TopicId
    domain: DomainId
    name_pt: str
    status: TopicStatus
    reason: TopicReason
    answered: int
    accuracy_pct: float


@dataclass(frozen=True)
class PlanPeriod:
    kind: PeriodKind
    index: int
    items: tuple[PlanItem, ...]


@dataclass(frozen=True)
class PlanSummary:
    total: int
    seen: int
    to_review: int
    to_study: int
    unscheduled: int


@dataclass(frozen=True)
class StudyPlan:
    mode: PlanMode
    days_to_exam: int | None
    horizon_weeks: int | None
    summary: PlanSummary
    periods: tuple[PlanPeriod, ...]
    #: O que não cabe no prazo (só no modo diário), na ordem de prioridade.
    unscheduled: tuple[PlanItem, ...]
    #: Já visto: tópicos com evidência, acerto bom e sem revisão vencida.
    covered: tuple[PlanItem, ...]
    notice: str | None


def _classify(snap: TopicSnapshot, due: bool) -> tuple[TopicStatus, TopicReason]:
    if snap.answered < MIN_ANSWERS:
        return "a_estudar", ("novo" if snap.answered == 0 else "pouca_pratica")
    if snap.accuracy_pct < MASTERY_PCT:
        return "revisar", "acuracia_baixa"
    if due:
        return "revisar", "revisao_vencida"
    return "visto", "dominado"


def build_study_plan(
    snapshots: list[TopicSnapshot],
    *,
    days_to_exam: int | None,
    exam_date_passed: bool,
    weak_topic_ids: frozenset[str],
    weak_domain_ids: frozenset[str],
    due_topic_ids: frozenset[str],
) -> StudyPlan:
    """Monta o cronograma. `days_to_exam` é `None` sem data ou com a prova já passada."""
    if days_to_exam is not None and days_to_exam < 0:
        raise ValueError("days_to_exam não pode ser negativo.")
    by_topic = {s.topic: s for s in snapshots}
    if len(by_topic) != len(snapshots) or set(by_topic) != set(TOPICS_BY_ID):
        raise ValueError("É preciso exatamente um snapshot por tópico do exame.")

    order = {t.id: i for i, t in enumerate(TOPICS)}
    items: dict[str, PlanItem] = {}
    for topic in TOPICS:  # ordem do guia, independente da ordem de entrada
        snap = by_topic[topic.id]
        status, reason = _classify(snap, topic.id in due_topic_ids)
        items[topic.id] = PlanItem(
            topic=topic.id,
            domain=topic.domain_id,
            name_pt=topic.name_pt,
            status=status,
            reason=reason,
            answered=snap.answered,
            accuracy_pct=snap.accuracy_pct,
        )

    def priority(item: PlanItem) -> tuple[float, ...]:
        weak_dom = item.domain in weak_domain_ids
        if item.reason == "acuracia_baixa":
            weak_topic = item.topic in weak_topic_ids
            return (0, not weak_topic, not weak_dom, item.accuracy_pct, order[item.topic])
        if item.status == "revisar":
            return (1, item.accuracy_pct, order[item.topic])
        return (
            2,
            not weak_dom,
            -DOMAINS_BY_ID[item.domain].weight,
            item.answered == 0,
            order[item.topic],
        )

    todo = sorted((i for i in items.values() if i.status != "visto"), key=priority)
    covered = tuple(i for i in items.values() if i.status == "visto")

    def summary(unscheduled: int) -> PlanSummary:
        return PlanSummary(
            total=len(items),
            seen=len(covered),
            to_review=sum(1 for i in items.values() if i.status == "revisar"),
            to_study=sum(1 for i in items.values() if i.status == "a_estudar"),
            unscheduled=unscheduled,
        )

    def done(
        mode: PlanMode,
        periods: tuple[PlanPeriod, ...] = (),
        unscheduled: tuple[PlanItem, ...] = (),
        *,
        weeks: int | None = None,
        notice: str | None = None,
    ) -> StudyPlan:
        return StudyPlan(
            mode=mode,
            days_to_exam=days_to_exam,
            horizon_weeks=weeks,
            summary=summary(len(unscheduled)),
            periods=periods,
            unscheduled=unscheduled,
            covered=covered,
            notice=notice,
        )

    if exam_date_passed:
        return done("prova_passada", notice=NOTICE_PAST)
    if not todo:
        return done(_calendar_mode(days_to_exam), notice=NOTICE_ALL_COVERED)

    if days_to_exam is None:
        periods = _chunk(todo, TOPICS_PER_WEEK_NO_DATE, "semana")
        return done("sem_data", periods, notice=NOTICE_NO_DATE)

    if days_to_exam <= DAILY_MAX_DAYS:
        days = max(days_to_exam, 1)
        capacity = days * TOPICS_PER_DAY
        periods = _chunk(todo[:capacity], TOPICS_PER_DAY, "dia")
        left = tuple(todo[capacity:])
        return done("diario", periods, left, notice=NOTICE_SHORT if left else None)

    weeks = min(ceil(days_to_exam / 7), MAX_WEEKS)
    periods = _chunk(todo, ceil(len(todo) / weeks), "semana")
    return done(
        "semanal", periods, weeks=weeks, notice=NOTICE_FAR if days_to_exam > MAX_WEEKS * 7 else None
    )


def _calendar_mode(days_to_exam: int | None) -> PlanMode:
    if days_to_exam is None:
        return "sem_data"
    return "diario" if days_to_exam <= DAILY_MAX_DAYS else "semanal"


def _chunk(items: list[PlanItem], size: int, kind: PeriodKind) -> tuple[PlanPeriod, ...]:
    return tuple(
        PlanPeriod(kind=kind, index=n + 1, items=tuple(items[start : start + size]))
        for n, start in enumerate(range(0, len(items), size))
    )
