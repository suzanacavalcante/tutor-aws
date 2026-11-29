"""Carregador idempotente do banco de questões (issue #18; INV-09, INV-64, INV-72, INV-74).

Lê somente `seed/questions.json` (ou o caminho informado nos testes).
Questões marcadas com `"draft": true` NUNCA são carregadas: são ignoradas com log de erro
contendo o `id` (INV-74, ADR-0015).
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import Question, QuestionDifficulty
from app.domain.exam_spec import DOMAIN_IDS, DomainId, TopicId
from app.domain.rules import full_mock_exam_targets
from app.infrastructure.repositories import SQLAlchemyQuestionRepository

DEFAULT_SEED_PATH = Path(__file__).resolve().parents[2] / "seed" / "questions.json"

logger = logging.getLogger("study_api.seed")


@dataclass(frozen=True)
class SeedReport:
    """Resumo do carregamento do seed e cobertura ativa por domínio (RF-31, INV-72)."""

    bank_version: str
    loaded: int
    skipped_drafts: tuple[str, ...]
    active_by_domain: dict[DomainId, int]
    below_batch1_min: dict[DomainId, int]
    below_target_130: dict[DomainId, int]


def _parse_question(item: dict[str, Any]) -> Question:
    return Question(
        id=str(item["id"]),
        domain=cast(DomainId, item["domain"]),
        topic=cast(TopicId, item["topic"]),
        difficulty=cast(QuestionDifficulty, item["difficulty"]),
        text=str(item["text"]),
        options=dict(item["options"]),
        correct_keys=tuple(item["correct_keys"]),
        multi_select=bool(item["multi_select"]),
        explanation=str(item["explanation"]),
        why_wrong=dict(item["why_wrong"]),
        services=tuple(item.get("services", [])),
        source_ref=str(item["source_ref"]),
        is_active=bool(item.get("is_active", True)),
    )


def load_seed(
    session_factory: sessionmaker[Session],
    seed_path: Path = DEFAULT_SEED_PATH,
) -> SeedReport:
    """Carrega `seed/questions.json` com upsert idempotente por `id` e registra cobertura."""
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    bank_version = str(raw["bank_version"])
    raw_questions: list[dict[str, Any]] = list(raw["questions"])

    skipped_drafts: list[str] = []
    loaded = 0

    with session_factory() as session:
        repo = SQLAlchemyQuestionRepository(session)
        for item in raw_questions:
            if item.get("draft") is True:
                qid = str(item.get("id", "<sem-id>"))
                skipped_drafts.append(qid)
                logger.error(
                    "seed skipped draft question",
                    extra={"question_id": qid, "bank_version": bank_version},
                )
                continue
            repo.upsert(_parse_question(item))
            loaded += 1
        session.commit()

        active_questions = repo.list_active()

    active_by_domain: dict[DomainId, int] = {dom: 0 for dom in DOMAIN_IDS}
    for q in active_questions:
        active_by_domain[q.domain] = active_by_domain.get(q.domain, 0) + 1

    _, _, batch1_min = full_mock_exam_targets()
    target_130 = {dom: count * 2 for dom, count in batch1_min.items()}

    below_batch1 = {
        dom: batch1_min[dom] - active_by_domain[dom]
        for dom in DOMAIN_IDS
        if active_by_domain[dom] < batch1_min[dom]
    }
    below_target = {
        dom: target_130[dom] - active_by_domain[dom]
        for dom in DOMAIN_IDS
        if active_by_domain[dom] < target_130[dom]
    }

    report = SeedReport(
        bank_version=bank_version,
        loaded=loaded,
        skipped_drafts=tuple(skipped_drafts),
        active_by_domain=active_by_domain,
        below_batch1_min=below_batch1,
        below_target_130=below_target,
    )

    log_fn = logger.warning if below_batch1 else logger.info
    log_fn(
        "seed loaded",
        extra={
            "bank_version": report.bank_version,
            "loaded": report.loaded,
            "skipped_drafts_count": len(report.skipped_drafts),
            "active_by_domain": dict(report.active_by_domain),
            "below_batch1_min": dict(report.below_batch1_min),
            "below_target_130": dict(report.below_target_130),
        },
    )
    return report
