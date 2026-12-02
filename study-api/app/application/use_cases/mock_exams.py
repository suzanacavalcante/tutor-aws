"""Casos de uso de AG-05 Simulado: criar, submeter, abandono sob demanda e releitura (issue #21).

Cobre RF-09, RF-10, RF-29, RF-30, RF-31, RF-32, RN-05, RN-10, D-07, D-09 a D-13,
D-49 a D-51, D-57, D-58, D-59 e evento conceitual `SimuladoFinalizado` (EV-10, D-16).
"""

import logging
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from app.application.ports import Clock, UnitOfWork
from app.application.retry import run_with_retry
from app.domain.entities import (
    Attempt,
    MockExam,
    MockExamKind,
    Question,
    ReviewState,
)
from app.domain.errors import (
    FULL_MOCK_EXAM_IN_PROGRESS_MESSAGE,
    MOCK_EXAM_ALREADY_CLOSED_MESSAGE,
    ConflictError,
    MockExamRefusedDomainError,
    NotFoundError,
    TransientConflictError,
    ValidationError,
)
from app.domain.exam_spec import (
    DOMAIN_IDS,
    DOMAINS_BY_ID,
    PASSING_SCALED_SCORE,
    TOTAL_QUESTIONS,
    DomainId,
    TopicId,
)
from app.domain.rules import (
    DomainBand,
    evaluate_domain_band,
    evaluate_full_mock_exam,
    full_mock_exam_targets,
    grade,
    next_due,
    repeated_questions_warning,
    select_mock_exam_items,
    update_leitner,
)

AUTOMATIC_GRACE_MINUTES = 2
DOMAIN_MOCK_ABANDON_DAYS = 7

logger = logging.getLogger("study_api.mock_exam")


@dataclass(frozen=True)
class DomainBreakdown:
    domain: DomainId
    name_pt: str
    correct: int
    total: int
    accuracy_pct: float
    band: DomainBand
    low_sample_warning: bool


@dataclass(frozen=True)
class QuestionFeedbackItem:
    question_id: str
    domain: DomainId
    topic: TopicId
    selected: tuple[str, ...]
    correct: bool
    scored: bool
    correct_keys: tuple[str, ...]
    explanation: str
    why_wrong: dict[str, str]
    source_ref: str


@dataclass(frozen=True)
class MockExamResultData:
    exam: MockExam
    passed: bool | None
    repeated_warning: str | None
    by_domain: tuple[DomainBreakdown, ...]
    questions: tuple[QuestionFeedbackItem, ...]


def expire_abandoned_mock_exams(
    uow: UnitOfWork,
    user_id: str,
    now: datetime,
) -> tuple[list[MockExam], bool]:
    """Marca como abandonados simulados vencidos sem submissão (D-50, INV-53).

    Retorna `(ainda_em_andamento, houve_abandono)`.
    """
    in_progress = uow.mock_exams.list_in_progress_by_user(user_id)
    still_open: list[MockExam] = []
    abandoned_any = False

    for exam in in_progress:
        if _is_expired(exam, now):
            try:
                uow.mock_exams.mark_abandoned(exam.id, finished_at=now)
            except TransientConflictError:
                raise
            except ConflictError:
                # Outra requisição já encerrou este simulado: ele deixou de estar em andamento.
                continue
            abandoned_any = True
            continue
        still_open.append(exam)

    return still_open, abandoned_any


def _is_expired(exam: MockExam, now: datetime) -> bool:
    if exam.kind == "full" and exam.deadline_at is not None:
        return now > exam.deadline_at + timedelta(minutes=AUTOMATIC_GRACE_MINUTES)
    if exam.kind == "domain":
        return now > exam.started_at + timedelta(days=DOMAIN_MOCK_ABANDON_DAYS)
    return False


def release_expired_mock_exams(uow: UnitOfWork, user_id: str, now: datetime) -> list[MockExam]:
    """Abandona os simulados vencidos, confirma a transição e devolve os que seguem abertos.

    Abandono é sob demanda (D-50): roda em todo endpoint que depende de saber se há simulado
    em andamento (criar simulado, `/next`, `/answers`), para o vencido liberar o estudo avulso.
    """
    still_open, abandoned_any = expire_abandoned_mock_exams(uow, user_id, now)
    if abandoned_any:
        uow.commit()
    return still_open


class StartMockExamUseCase:
    """Cria um simulado completo (65 = 50 + 15) ou de domínio (10, todas pontuadas)."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        clock: Clock,
        *,
        bank_version: str = "unknown",
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._bank_version = bank_version

    def execute(
        self,
        user_id: str,
        *,
        kind: MockExamKind = "full",
        domain: DomainId | None = None,
        seed: int | None = None,
    ) -> tuple[MockExam, list[Question]]:
        return run_with_retry(
            lambda: self._execute_once(user_id, kind=kind, domain=domain, seed=seed)
        )

    def _execute_once(
        self,
        user_id: str,
        *,
        kind: MockExamKind,
        domain: DomainId | None,
        seed: int | None,
    ) -> tuple[MockExam, list[Question]]:
        now = self._clock.now()
        effective_seed = int(now.timestamp() * 1_000_000) if seed is None else seed

        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            in_progress = release_expired_mock_exams(uow, user_id, now)

            active_questions = uow.questions.list_active()
            attempts = uow.attempts.list_by_user(user_id)
            by_qid = {q.id: q for q in active_questions}

            if kind == "full":
                if any(exam.kind == "full" for exam in in_progress):
                    raise ConflictError(FULL_MOCK_EXAM_IN_PROGRESS_MESSAGE)

                self._ensure_bank_sufficient_for_full(active_questions)

                # Exceção da INV-59 (#80): questões de simulados de domínio entram por último
                deprioritized = {
                    qid
                    for exam in in_progress
                    if exam.kind == "domain"
                    for qid in exam.question_ids
                }
                items = select_mock_exam_items(
                    active_questions,
                    attempts,
                    kind="full",
                    seed=effective_seed,
                    deprioritized_question_ids=deprioritized,
                )
            else:
                if domain is None:
                    raise ValidationError("Simulado de domínio exige `domain`.")
                excluded = {qid for exam in in_progress for qid in exam.question_ids}
                items = select_mock_exam_items(
                    active_questions,
                    attempts,
                    kind="domain",
                    domain=domain,
                    seed=effective_seed,
                    excluded_question_ids=excluded,
                )
                if not items:
                    raise ConflictError(f"Não há questões livres disponíveis no domínio {domain}.")

            exam = MockExam(
                id=str(uuid4()),
                user_id=user_id,
                kind=kind,
                domain=domain,
                items=items,
                started_at=now,
            )
            created = uow.mock_exams.create(exam)
            uow.commit()

        ordered_questions = [by_qid[qid] for qid in created.question_ids]
        return created, ordered_questions

    def _ensure_bank_sufficient_for_full(self, active_questions: Sequence[Question]) -> None:
        _, _, required_by_domain = full_mock_exam_targets()
        counts = Counter(q.domain for q in active_questions)
        shortages = tuple(
            (dom, required_by_domain[dom] - counts.get(dom, 0))
            for dom in DOMAIN_IDS
            if counts.get(dom, 0) < required_by_domain[dom]
        )

        reason: Literal["bank_too_small", "domain_short"] | None = None
        if len(active_questions) < TOTAL_QUESTIONS:
            reason = "bank_too_small"
        elif shortages:
            reason = "domain_short"

        if reason is not None:
            logger.warning(
                "mock_exam_refused",
                extra={
                    "reason": reason,
                    "shortages": [{"domain": d, "missing": m} for d, m in shortages],
                    "bank_version": self._bank_version,
                },
            )
            if reason == "bank_too_small":
                detail = (
                    f"O banco tem {len(active_questions)} questões ativas; "
                    f"o simulado completo exige pelo menos {TOTAL_QUESTIONS}."
                )
            else:
                missing_str = ", ".join(f"{d} (faltam {m})" for d, m in shortages)
                detail = f"Faltam questões ativas para montar o simulado completo: {missing_str}."
            raise MockExamRefusedDomainError(detail, reason=reason, shortages=shortages)


def _build_result_data(
    exam: MockExam,
    attempts_by_qid: Mapping[str, Attempt],
    questions_by_qid: Mapping[str, Question],
) -> MockExamResultData:
    graded_by_qid: dict[str, bool] = {}
    domain_by_qid: dict[str, DomainId] = {}
    feedbacks: list[QuestionFeedbackItem] = []

    for item in sorted(exam.items, key=lambda i: i.position):
        q = questions_by_qid[item.question_id]
        att = attempts_by_qid[item.question_id]
        graded_by_qid[item.question_id] = att.correct
        domain_by_qid[item.question_id] = q.domain
        feedbacks.append(
            QuestionFeedbackItem(
                question_id=q.id,
                domain=q.domain,
                topic=q.topic,
                selected=att.selected,
                correct=att.correct,
                scored=item.scored,
                correct_keys=q.correct_keys,
                explanation=q.explanation,
                why_wrong=dict(q.why_wrong),
                source_ref=q.source_ref,
            )
        )

    breakdowns: list[DomainBreakdown] = []
    if exam.kind == "full":
        _, bands_by_dom = evaluate_full_mock_exam(exam.items, graded_by_qid, domain_by_qid)
        for dom in DOMAIN_IDS:
            if dom not in bands_by_dom:
                continue
            scored_dom_items = [
                i for i in exam.items if i.scored and domain_by_qid[i.question_id] == dom
            ]
            correct_cnt = sum(1 for i in scored_dom_items if graded_by_qid[i.question_id])
            band_res = bands_by_dom[dom]
            breakdowns.append(
                DomainBreakdown(
                    domain=dom,
                    name_pt=DOMAINS_BY_ID[dom].name_pt,
                    correct=correct_cnt,
                    total=len(scored_dom_items),
                    accuracy_pct=band_res.accuracy_pct,
                    band=band_res.band,
                    low_sample_warning=band_res.low_sample_warning,
                )
            )
        passed = (
            exam.estimated_scaled_score >= PASSING_SCALED_SCORE
            if exam.estimated_scaled_score is not None
            else None
        )
        rep_warning = (
            repeated_questions_warning(exam.repeated_scored_count)
            if exam.repeated_scored_count is not None
            else None
        )
    else:
        if exam.domain is None:
            raise RuntimeError("Simulado de domínio sem domínio associado.")
        correct_cnt = sum(1 for v in graded_by_qid.values() if v)
        total_cnt = len(exam.items)
        band_res = evaluate_domain_band(correct_cnt, total_cnt)
        breakdowns.append(
            DomainBreakdown(
                domain=exam.domain,
                name_pt=DOMAINS_BY_ID[exam.domain].name_pt,
                correct=correct_cnt,
                total=total_cnt,
                accuracy_pct=band_res.accuracy_pct,
                band=band_res.band,
                low_sample_warning=band_res.low_sample_warning,
            )
        )
        passed = None
        rep_warning = None

    return MockExamResultData(
        exam=exam,
        passed=passed,
        repeated_warning=rep_warning,
        by_domain=tuple(breakdowns),
        questions=tuple(feedbacks),
    )


class SubmitMockExamUseCase:
    """Corrige e finaliza um simulado em transação única (EV-10 `SimuladoFinalizado`, INV-29)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork], clock: Clock) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def execute(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: Mapping[str, Sequence[str]],
        finish_mode: Literal["manual", "automatic"] = "manual",
    ) -> MockExamResultData:
        return run_with_retry(
            lambda: self._execute_once(
                user_id, mock_exam_id, answers=answers, finish_mode=finish_mode
            )
        )

    def _execute_once(
        self,
        user_id: str,
        mock_exam_id: str,
        *,
        answers: Mapping[str, Sequence[str]],
        finish_mode: Literal["manual", "automatic"],
    ) -> MockExamResultData:
        now = self._clock.now()

        with self._uow_factory() as uow:
            if uow.users.get_by_id(user_id) is None:
                raise NotFoundError(f"Aluno não encontrado: {user_id}")

            exam = uow.mock_exams.get_by_id(mock_exam_id)
            if exam is None or exam.user_id != user_id:
                raise NotFoundError(f"Simulado não encontrado para este aluno: {mock_exam_id}")

            if exam.status != "in_progress":
                raise ConflictError(MOCK_EXAM_ALREADY_CLOSED_MESSAGE)

            # Prazo e abandono sob demanda (D-07, D-49, D-50, INV-53)
            if exam.kind == "full" and exam.deadline_at is not None:
                grace_limit = exam.deadline_at + timedelta(minutes=AUTOMATIC_GRACE_MINUTES)
                if now > grace_limit:
                    uow.mock_exams.mark_abandoned(exam.id, finished_at=now)
                    uow.commit()
                    raise ConflictError(
                        "Prazo do simulado completo encerrado; simulado marcado como abandonado."
                    )
                if finish_mode == "manual" and now > exam.deadline_at:
                    raise ConflictError(
                        "Envio manual recusado após o prazo do simulado completo (INV-53)."
                    )
            elif exam.kind == "domain":
                if now > exam.started_at + timedelta(days=DOMAIN_MOCK_ABANDON_DAYS):
                    uow.mock_exams.mark_abandoned(exam.id, finished_at=now)
                    uow.commit()
                    raise ConflictError("Simulado de domínio expirado e marcado como abandonado.")

            # INV-28: toda chave em `answers` deve pertencer ao simulado
            exam_qids = set(exam.question_ids)
            extra_qids = set(answers.keys()) - exam_qids
            if extra_qids:
                raise ValidationError(
                    f"Questão(ões) fora deste simulado: {sorted(extra_qids)} (INV-28)."
                )

            # RF-32 / INV-73: questões pontuadas com tentativa anterior fora deste simulado
            prior_attempts = uow.attempts.list_by_user(user_id)
            prior_qids = {a.question_id for a in prior_attempts if a.mock_exam_id != exam.id}
            repeated_scored_count: int | None = (
                sum(1 for item in exam.items if item.scored and item.question_id in prior_qids)
                if exam.kind == "full"
                else None
            )

            questions_by_qid: dict[str, Question] = {}
            graded_by_qid: dict[str, bool] = {}
            domain_by_qid: dict[str, DomainId] = {}
            attempts_by_qid: dict[str, Attempt] = {}

            for item in sorted(exam.items, key=lambda i: i.position):
                q = uow.questions.get_by_id(item.question_id)
                if q is None:
                    raise NotFoundError(f"Questão não encontrada: {item.question_id}")
                questions_by_qid[q.id] = q
                domain_by_qid[q.id] = q.domain

                selected = answers.get(q.id, ())
                is_correct = grade(q, selected)
                graded_by_qid[q.id] = is_correct

                attempt = Attempt(
                    id=str(uuid4()),
                    user_id=user_id,
                    question_id=q.id,
                    selected=tuple(k.strip() for k in selected),
                    correct=is_correct,
                    answered_at=now,
                    mock_exam_id=exam.id,
                    scored=item.scored,
                    response_time_seconds=None,
                )
                attempts_by_qid[q.id] = attempt

            if exam.kind == "full":
                exam_score, _ = evaluate_full_mock_exam(exam.items, graded_by_qid, domain_by_qid)
                score_pct = exam_score.score_pct
                estimated_scaled_score: int | None = exam_score.estimated_scaled_score
            else:
                correct_cnt = sum(1 for v in graded_by_qid.values() if v)
                band_res = evaluate_domain_band(correct_cnt, len(exam.items))
                score_pct = band_res.accuracy_pct
                estimated_scaled_score = None

            # A transição em andamento -> finalizado é reivindicada ANTES de qualquer gravação de
            # tentativa e de estado de revisão: o UPDATE condicional deixa só um envio concorrente
            # passar (os demais recebem 409) e os perdedores nunca chegam a gravar.
            finished_exam = uow.mock_exams.finish(
                exam.id,
                finish_mode=finish_mode,
                finished_at=now,
                score_pct=score_pct,
                estimated_scaled_score=estimated_scaled_score,
                repeated_scored_count=repeated_scored_count,
            )

            # Gravações em ordem de question_id: dois envios do mesmo aluno com questões em
            # comum (completo + domínio) travam as mesmas linhas na mesma sequência.
            ordered_qids = sorted(attempts_by_qid)
            uow.attempts.add_many([attempts_by_qid[qid] for qid in ordered_qids])

            # INV-23 / INV-70: todas as questões (inclusive não pontuadas) atualizam Leitner
            existing_reviews = uow.review_states.get_many_locked(user_id, ordered_qids)
            new_states: list[ReviewState] = []
            for qid in ordered_qids:
                previous = existing_reviews.get(qid)
                new_box = update_leitner(
                    previous.box if previous is not None else None,
                    attempts_by_qid[qid].correct,
                )
                new_states.append(
                    ReviewState(
                        user_id=user_id,
                        question_id=qid,
                        box=new_box,
                        due_at=next_due(new_box, now),
                    )
                )
            uow.review_states.upsert_many(new_states)
            uow.commit()

        return _build_result_data(finished_exam, attempts_by_qid, questions_by_qid)


class GetMockExamResultUseCase:
    """Relê o resultado imutável de um simulado finalizado (PD-23, INV-61, INV-73)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self, user_id: str, mock_exam_id: str) -> MockExamResultData:
        with self._uow_factory() as uow:
            exam = uow.mock_exams.get_by_id(mock_exam_id)
            if exam is None or exam.user_id != user_id:
                raise NotFoundError(f"Simulado não encontrado para este aluno: {mock_exam_id}")
            if exam.status != "finished":
                raise ConflictError("Resultado disponível somente para simulados finalizados.")

            attempts = uow.attempts.list_by_mock_exam(exam.id)
            attempts_by_qid = {a.question_id: a for a in attempts}
            questions_by_qid: dict[str, Question] = {}
            for item in exam.items:
                q = uow.questions.get_by_id(item.question_id)
                if q is not None:
                    questions_by_qid[q.id] = q

        return _build_result_data(exam, attempts_by_qid, questions_by_qid)
