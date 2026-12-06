"""Caso de uso do relatório do banco de questões (RF-33, RF-34, D-60, RNF-30, issue #85).

Somente leitura, sem HTTP e sem nome de aluno:
- Por domínio (RF-33): questões ativas, quantos alunos já responderam todas as ativas do domínio
  e a média de questões repetidas nos simulados completos finalizados (RF-32).
- Por questão ativa (RF-34): acerto na primeira tentativa de cada aluno, tamanho da amostra e
  distribuição das alternativas escolhidas, ordenado pelo menor acerto na primeira tentativa (D-60).
- Questões inativas ficam fora das contagens e da lista (INV-64).
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from app.application.ports import BankReportQueryRepository, FirstAttemptGroup
from app.domain.errors import InconsistentDataError
from app.domain.exam_spec import DOMAIN_IDS, DOMAINS_BY_ID, DomainId, TopicId
from app.domain.rules import (
    BANK_REPORT_HIGH_ACCURACY_PCT,
    BANK_REPORT_LOW_ACCURACY_PCT,
    BANK_REPORT_MIN_SAMPLE,
    QuestionUsageFlag,
    classify_question_usage_flags,
)


@dataclass(frozen=True)
class DomainBankReportItem:
    """Resumo de desgaste do banco em um domínio (RF-33)."""

    domain: DomainId
    name_pt: str
    active_questions: int
    students_exhausted: int


@dataclass(frozen=True)
class QuestionBankReportItem:
    """Estatística de uso de uma questão ativa baseada só na 1ª tentativa por aluno (RF-34)."""

    question_id: str
    domain: DomainId
    topic: TopicId
    sample_size: int
    first_attempt_accuracy_pct: float | None
    option_distribution: dict[str, int]
    correct_keys: tuple[str, ...]
    flags: tuple[QuestionUsageFlag, ...]
    reports_by_category: dict[str, int]


@dataclass(frozen=True)
class BankReport:
    """Relatório agregado do banco de questões (sem dados pessoais de alunos, RNF-30)."""

    total_active_questions: int
    finished_full_mocks_count: int
    avg_repeated_scored_in_full_mocks: float | None
    by_domain: tuple[DomainBankReportItem, ...]
    by_question: tuple[QuestionBankReportItem, ...]


class GenerateBankReportUseCase:
    """Calcula o relatório do banco a partir de consultas SQL agregadas somente leitura."""

    def __init__(
        self,
        query_repo: BankReportQueryRepository,
        *,
        min_sample: int = BANK_REPORT_MIN_SAMPLE,
        low_accuracy_pct: float = BANK_REPORT_LOW_ACCURACY_PCT,
        high_accuracy_pct: float = BANK_REPORT_HIGH_ACCURACY_PCT,
    ) -> None:
        self._query_repo = query_repo
        self._min_sample = min_sample
        self._low_accuracy_pct = low_accuracy_pct
        self._high_accuracy_pct = high_accuracy_pct

    def execute(self) -> BankReport:
        # 1º comando da sessão: snapshot único e somente leitura (ADR-0016).
        self._query_repo.begin_read_only_snapshot()
        active_questions = self._query_repo.list_active_questions_metadata()
        exhausted_by_domain = self._query_repo.count_students_exhausted_by_domain()
        repeated_stats = self._query_repo.get_finished_full_mock_repeated_stats()
        first_attempt_groups = self._query_repo.count_first_attempts_by_answer()
        reports_by_question = self._query_repo.count_reports_by_question_and_category()

        active_count_by_domain: dict[DomainId, int] = {dom: 0 for dom in DOMAIN_IDS}
        for q in active_questions:
            if q.domain not in active_count_by_domain:
                raise InconsistentDataError(f"questão {q.id} com domínio desconhecido")
            active_count_by_domain[q.domain] += 1

        by_domain = tuple(
            DomainBankReportItem(
                domain=dom,
                name_pt=DOMAINS_BY_ID[dom].name_pt,
                active_questions=active_count_by_domain[dom],
                students_exhausted=exhausted_by_domain.get(dom, 0)
                if active_count_by_domain[dom] > 0
                else 0,
            )
            for dom in DOMAIN_IDS
        )

        # Os acertos e a amostra vêm agregados do SQL (GROUP BY); aqui só se somam os grupos.
        groups_by_q: dict[str, list[FirstAttemptGroup]] = {}
        for group in first_attempt_groups:
            groups_by_q.setdefault(group.question_id, []).append(group)

        scored_items: list[tuple[Fraction | None, QuestionBankReportItem]] = []
        for q in active_questions:
            sample_size = 0
            correct_count = 0
            distribution = {k: 0 for k in q.option_keys}
            for group in groups_by_q.get(q.id, []):
                sample_size += group.count
                if group.correct:
                    correct_count += group.count
                for key in group.selected:
                    distribution[key] = distribution.get(key, 0) + group.count

            # Arredonda só para exibir; classificação e ordenação usam as contagens exatas.
            ratio = Fraction(correct_count, sample_size) if sample_size > 0 else None
            accuracy_pct = round(float(ratio) * 100.0, 2) if ratio is not None else None
            flags = classify_question_usage_flags(
                sample_size=sample_size,
                correct_count=correct_count,
                option_distribution=distribution,
                correct_keys=q.correct_keys,
                min_sample=self._min_sample,
                low_accuracy_pct=self._low_accuracy_pct,
                high_accuracy_pct=self._high_accuracy_pct,
            )
            scored_items.append(
                (
                    ratio,
                    QuestionBankReportItem(
                        question_id=q.id,
                        domain=q.domain,
                        topic=q.topic,
                        sample_size=sample_size,
                        first_attempt_accuracy_pct=accuracy_pct,
                        option_distribution=distribution,
                        correct_keys=q.correct_keys,
                        flags=flags,
                        reports_by_category=dict(reports_by_question.get(q.id, {})),
                    ),
                )
            )

        # D-60 (opção C): ordenado pelo acerto exato na 1ª tentativa (menor primeiro; sem amostra
        # no fim); empate pelo id da questão.
        scored_items.sort(
            key=lambda pair: (pair[0] is None, pair[0] or Fraction(0), pair[1].question_id)
        )
        question_items = [item for _, item in scored_items]

        avg_rep = (
            round(repeated_stats.avg_repeated_scored_count, 2)
            if repeated_stats.avg_repeated_scored_count is not None
            else None
        )
        return BankReport(
            total_active_questions=len(active_questions),
            finished_full_mocks_count=repeated_stats.finished_full_mocks_count,
            avg_repeated_scored_in_full_mocks=avg_rep,
            by_domain=by_domain,
            by_question=tuple(question_items),
        )


def bank_report_to_dict(report: BankReport) -> dict[str, Any]:
    """Serializa o relatório em dicionário puro (sem nomes de alunos, RNF-30)."""
    return {
        "total_active_questions": report.total_active_questions,
        "finished_full_mocks_count": report.finished_full_mocks_count,
        "avg_repeated_scored_in_full_mocks": report.avg_repeated_scored_in_full_mocks,
        "by_domain": [
            {
                "domain": item.domain,
                "name_pt": item.name_pt,
                "active_questions": item.active_questions,
                "students_exhausted": item.students_exhausted,
            }
            for item in report.by_domain
        ],
        "by_question": [
            {
                "question_id": item.question_id,
                "domain": item.domain,
                "topic": item.topic,
                "sample_size": item.sample_size,
                "first_attempt_accuracy_pct": item.first_attempt_accuracy_pct,
                "option_distribution": dict(item.option_distribution),
                "correct_keys": list(item.correct_keys),
                "flags": list(item.flags),
                "reports_by_category": dict(item.reports_by_category),
            }
            for item in report.by_question
        ],
    }


def format_bank_report_text(report: BankReport) -> str:
    """Formata o relatório do banco para saída legível no terminal."""
    avg_rep_str = (
        f"{report.avg_repeated_scored_in_full_mocks:.2f}"
        if report.avg_repeated_scored_in_full_mocks is not None
        else "n/a (sem simulados completos finalizados)"
    )
    lines = [
        "=== Relatório do Banco de Questões (RF-33 / RF-34) ===",
        f"Questões ativas: {report.total_active_questions}",
        f"Simulados completos finalizados: {report.finished_full_mocks_count}",
        f"Média de questões repetidas (pontuadas) nos completos: {avg_rep_str}",
        "",
        "--- Sinais de banco gasto por domínio (RF-33) ---",
    ]
    for dom in report.by_domain:
        lines.append(
            f"- {dom.domain} ({dom.name_pt}): "
            f"{dom.active_questions} ativas | "
            f"{dom.students_exhausted} aluno(s) responderam todas as ativas"
        )

    lines.extend(
        [
            "",
            "--- Uso por questão ativa — 1ª tentativa por aluno (RF-34, D-60) ---",
        ]
    )
    if not report.by_question:
        lines.append("(nenhuma questão ativa cadastrada)")
    else:
        for q in report.by_question:
            acc = (
                f"{q.first_attempt_accuracy_pct:.2f}%"
                if q.first_attempt_accuracy_pct is not None
                else "n/a"
            )
            dist = ", ".join(f"{k}:{v}" for k, v in sorted(q.option_distribution.items()))
            flags_str = f" | flags: {', '.join(q.flags)}" if q.flags else ""
            lines.append(
                f"- {q.question_id} [{q.domain}/{q.topic}] "
                f"acerto_1a={acc} | amostra={q.sample_size} | "
                f"gabarito={','.join(q.correct_keys)} | dist=({dist}){flags_str}"
            )

    lines.extend(
        [
            "",
            "--- Reportes de questões por categoria (RF-35) ---",
        ]
    )
    reported = [q for q in report.by_question if q.reports_by_category]
    if not reported:
        lines.append("(nenhum reporte registrado para questões ativas)")
    else:
        for q in sorted(reported, key=lambda item: item.question_id):
            cats = ", ".join(f"{cat}:{cnt}" for cat, cnt in sorted(q.reports_by_category.items()))
            lines.append(f"- {q.question_id} [{q.domain}/{q.topic}]: {cats}")
    return "\n".join(lines)
