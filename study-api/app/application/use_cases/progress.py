"""Caso de uso `GetProgressUseCase` (`GET /users/{id}/progress`, issue #22).

Cobre RF-11, RF-12, RF-28, RF-30, RF-32, RN-10, D-05, D-06, D-19, D-49, D-52, D-53,
INV-03, INV-38, INV-39, INV-40, INV-52, INV-57, INV-60, INV-62, INV-66, INV-69 e INV-73.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.application.ports import Clock, DueReviewPreviewRow, UnitOfWork
from app.application.use_cases.mock_exams import DomainBreakdown, expire_abandoned_mock_exams
from app.domain.entities import MockExamKind
from app.domain.errors import NotFoundError
from app.domain.exam_spec import (
    DOMAIN_IDS,
    DOMAINS,
    DOMAINS_BY_ID,
    PASSING_SCALED_SCORE,
    TOPICS,
    DomainId,
    TopicId,
)
from app.domain.rules import (
    DomainAccuracy,
    ReadinessLevel,
    WeakPoint,
    detect_weak_points,
    evaluate_domain_band,
    readiness,
    repeated_questions_warning,
)
from app.domain.study_plan import StudyPlan, TopicSnapshot, build_study_plan

SAO_PAULO_TZ = ZoneInfo("America/Sao_Paulo")
REVIEW_PREVIEW_LIMIT = 5
MOCK_HISTORY_LIMIT = 10


@dataclass(frozen=True)
class DomainProgressData:
    domain: DomainId
    name_pt: str
    answered: int
    correct: int
    accuracy_pct: float


@dataclass(frozen=True)
class TopicProgressData:
    topic: TopicId
    domain: DomainId
    name_pt: str
    answered: int
    correct: int
    accuracy_pct: float
    avg_response_time_seconds: float | None


@dataclass(frozen=True)
class ActiveMockExamData:
    id: str
    kind: MockExamKind
    domain: DomainId | None
    started_at: datetime
    deadline_at: datetime | None


@dataclass(frozen=True)
class MockExamHistoryData:
    id: str
    kind: MockExamKind
    domain: DomainId | None
    finished_at: datetime
    score_pct: float
    estimated_scaled_score: int | None
    passed: bool | None
    repeated_scored_count: int | None
    repeated_warning: str | None
    by_domain: tuple[DomainBreakdown, ...]


@dataclass(frozen=True)
class ProgressData:
    user_id: str
    total_answered: int
    overall_accuracy_pct: float | None
    mock_pass_rate_pct: float | None
    days_to_exam: int | None
    exam_date_passed: bool
    readiness: ReadinessLevel
    by_domain: tuple[DomainProgressData, ...]
    by_topic: tuple[TopicProgressData, ...]
    weak_points: tuple[WeakPoint, ...]
    weak_points_message: str | None
    due_reviews_count: int
    due_reviews_preview: tuple[DueReviewPreviewRow, ...]
    active_mock_exam: ActiveMockExamData | None
    mock_history: tuple[MockExamHistoryData, ...]
    server_time: datetime
    study_plan: StudyPlan


class GetProgressUseCase:
    """Agrega o progresso completo do aluno via consultas SQL sem N+1."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(self, user_id: str) -> ProgressData:
        now = self._clock.now()
        with self._uow_factory() as uow:
            user = uow.users.get_by_id(user_id)
            if user is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            still_open, abandoned_any = expire_abandoned_mock_exams(uow, user_id, now)
            # O abandono sob demanda escreve; a leitura que segue não. Fechar a transação aqui
            # e abrir outra em snapshot único evita somas divergentes sob escrita simultânea.
            if abandoned_any:
                uow.commit()
            else:
                uow.rollback()
            uow.progress.begin_snapshot()

            totals = uow.progress.get_attempt_totals(user_id)
            scored_domain_stats = uow.progress.get_scored_domain_stats(user_id)
            topic_stats_raw = uow.progress.get_topic_stats(user_id)
            due_count, due_preview = uow.progress.get_due_reviews_summary(
                user_id,
                now,
                preview_limit=REVIEW_PREVIEW_LIMIT,
            )
            finished_full_count, passed_full_count = uow.progress.get_full_mock_pass_stats(
                user_id,
                passing_score=PASSING_SCALED_SCORE,
            )
            recent_exams = uow.progress.list_recent_finished_mock_exams(
                user_id,
                limit=MOCK_HISTORY_LIMIT,
            )
            history_domain_stats = uow.progress.get_scored_domain_stats_by_mock_exams(
                [exam.id for exam in recent_exams]
            )

        # Acerto geral (somente tentativas pontuadas, avulsas e de simulado — D-05, D-52, RN-10)
        overall_accuracy_pct: float | None = (
            round((totals.scored_correct / totals.scored_answered) * 100.0, 2)
            if totals.scored_answered > 0
            else None
        )

        # Taxa de aprovação nos simulados completos finalizados (INV-57)
        mock_pass_rate_pct: float | None = (
            round((passed_full_count / finished_full_count) * 100.0, 2)
            if finished_full_count > 0
            else None
        )

        # Dias até a prova (INV-03, INV-39): prova passada -> days_to_exam=None, passed=True
        today_sp = now.astimezone(SAO_PAULO_TZ).date()
        if user.exam_date is None:
            days_to_exam: int | None = None
            exam_date_passed = False
        else:
            delta_days = (user.exam_date - today_sp).days
            if delta_days < 0:
                days_to_exam = None
                exam_date_passed = True
            else:
                days_to_exam = delta_days
                exam_date_passed = False

        # Domínios (todos os 4 sempre presentes, somente pontuadas — INV-38, RN-10)
        by_domain = tuple(
            DomainProgressData(
                domain=spec.id,
                name_pt=spec.name_pt,
                answered=(stats := scored_domain_stats.get(spec.id, (0, 0)))[0],
                correct=stats[1],
                accuracy_pct=round((stats[1] / stats[0]) * 100.0, 2) if stats[0] > 0 else 0.0,
            )
            for spec in DOMAINS
        )

        # Tópicos (inclui não pontuadas + tempo médio no estudo avulso — RN-10, D-53, INV-66)
        by_topic_list: list[TopicProgressData] = []
        for topic_spec in TOPICS:
            agg = topic_stats_raw.get(topic_spec.id)
            answered = agg.answered if agg is not None else 0
            correct = agg.correct if agg is not None else 0
            accuracy_pct = round((correct / answered) * 100.0, 2) if answered > 0 else 0.0
            by_topic_list.append(
                TopicProgressData(
                    topic=topic_spec.id,
                    domain=topic_spec.domain_id,
                    name_pt=topic_spec.name_pt,
                    answered=answered,
                    correct=correct,
                    accuracy_pct=accuracy_pct,
                    avg_response_time_seconds=(
                        agg.avg_response_time_seconds if agg is not None else None
                    ),
                )
            )

        # Pontos fracos (domínio só pontuadas; tópico todas — INV-52, D-52 item 2)
        domain_acc = {
            dom: DomainAccuracy(answered=ans, correct=cor)
            for dom, (ans, cor) in scored_domain_stats.items()
        }
        topic_acc = {
            top: DomainAccuracy(answered=agg.answered, correct=agg.correct)
            for top, agg in topic_stats_raw.items()
        }
        weak_points, weak_points_message = detect_weak_points(domain_acc, topic_acc)

        # Cronograma (RF-37, ADR-0018): função pura sobre os mesmos números já calculados acima.
        # A fila de revisão entra pela prévia (até 5 itens): é o que o painel já expõe.
        study_plan = build_study_plan(
            [
                TopicSnapshot(topic=t.topic, answered=t.answered, correct=t.correct)
                for t in by_topic_list
            ],
            days_to_exam=days_to_exam,
            exam_date_passed=exam_date_passed,
            weak_topic_ids=frozenset(wp.id for wp in weak_points if wp.kind == "topic"),
            weak_domain_ids=frozenset(wp.id for wp in weak_points if wp.kind == "domain"),
            due_topic_ids=frozenset(row.topic for row in due_preview),
        )

        # Prontidão (usa apenas tentativas pontuadas — RF-12, INV-40, RN-10)
        scored_answered_by_domain = {dom: ans for dom, (ans, _) in scored_domain_stats.items()}
        readiness_level = readiness(overall_accuracy_pct, scored_answered_by_domain, days_to_exam)

        # Simulado em andamento (prioriza completo com deadline_at; sem marcador `scored`, INV-69)
        active_exam_entity = next((e for e in still_open if e.kind == "full"), None)
        if active_exam_entity is None and still_open:
            active_exam_entity = still_open[0]
        active_mock_exam = (
            ActiveMockExamData(
                id=active_exam_entity.id,
                kind=active_exam_entity.kind,
                domain=active_exam_entity.domain,
                started_at=active_exam_entity.started_at,
                deadline_at=active_exam_entity.deadline_at,
            )
            if active_exam_entity is not None
            else None
        )

        # Histórico dos últimos 10 simulados finalizados (RF-30, RF-32, INV-60, INV-73)
        mock_history_list: list[MockExamHistoryData] = []
        for exam in recent_exams:
            per_domain_counts = history_domain_stats.get(exam.id, {})
            exam_by_domain = tuple(
                DomainBreakdown(
                    domain=dom,
                    name_pt=DOMAINS_BY_ID[dom].name_pt,
                    correct=per_domain_counts[dom][1],
                    total=per_domain_counts[dom][0],
                    accuracy_pct=(
                        band_res := evaluate_domain_band(
                            per_domain_counts[dom][1],
                            per_domain_counts[dom][0],
                        )
                    ).accuracy_pct,
                    band=band_res.band,
                    low_sample_warning=band_res.low_sample_warning,
                )
                for dom in DOMAIN_IDS
                if dom in per_domain_counts
            )
            if exam.kind == "full":
                passed: bool | None = (
                    exam.estimated_scaled_score >= PASSING_SCALED_SCORE
                    if exam.estimated_scaled_score is not None
                    else None
                )
                rep_count = exam.repeated_scored_count
                rep_warn = repeated_questions_warning(rep_count) if rep_count is not None else None
                scaled_score = exam.estimated_scaled_score
            else:
                passed = None
                rep_count = None
                rep_warn = None
                scaled_score = None

            mock_history_list.append(
                MockExamHistoryData(
                    id=exam.id,
                    kind=exam.kind,
                    domain=exam.domain,
                    finished_at=exam.finished_at,
                    score_pct=exam.score_pct,
                    estimated_scaled_score=scaled_score,
                    passed=passed,
                    repeated_scored_count=rep_count,
                    repeated_warning=rep_warn,
                    by_domain=exam_by_domain,
                )
            )

        return ProgressData(
            user_id=user.id,
            total_answered=totals.total_answered,
            overall_accuracy_pct=overall_accuracy_pct,
            mock_pass_rate_pct=mock_pass_rate_pct,
            days_to_exam=days_to_exam,
            exam_date_passed=exam_date_passed,
            readiness=readiness_level,
            by_domain=by_domain,
            by_topic=tuple(by_topic_list),
            weak_points=tuple(weak_points),
            weak_points_message=weak_points_message,
            due_reviews_count=due_count,
            due_reviews_preview=tuple(due_preview),
            active_mock_exam=active_mock_exam,
            mock_history=tuple(mock_history_list),
            server_time=now,
            study_plan=study_plan,
        )
