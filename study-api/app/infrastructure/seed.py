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
from app.domain.errors import ValidationError
from app.domain.exam_spec import DOMAIN_IDS, DOMAINS_BY_ID, TOPICS_BY_ID, DomainId, TopicId
from app.domain.rules import full_mock_exam_targets
from app.infrastructure.repositories import SQLAlchemyQuestionRepository

DEFAULT_SEED_PATH = Path(__file__).resolve().parents[2] / "seed" / "questions.json"

_VALID_DIFFICULTIES: frozenset[str] = frozenset({"easy", "medium", "hard"})
_REQUIRED_STR_FIELDS: tuple[str, ...] = (
    "domain",
    "topic",
    "difficulty",
    "text",
    "explanation",
    "source_ref",
)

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


def _parse_and_validate_question(item: dict[str, Any]) -> Question:
    raw_id = item.get("id")
    if not isinstance(raw_id, str) or not raw_id.strip():
        raise ValidationError("questão <sem-id>: id obrigatório")
    qid = raw_id.strip()

    for field in _REQUIRED_STR_FIELDS:
        val = item.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValidationError(f"questão {qid}: {field} obrigatório")

    domain = item["domain"]
    if domain not in DOMAINS_BY_ID:
        raise ValidationError(f"questão {qid}: domain inválido ({domain!r})")

    topic = item["topic"]
    if topic not in TOPICS_BY_ID or TOPICS_BY_ID[topic].domain_id != domain:
        raise ValidationError(f"questão {qid}: topic inválido ({topic!r})")

    difficulty = item["difficulty"]
    if difficulty not in _VALID_DIFFICULTIES:
        raise ValidationError(f"questão {qid}: difficulty inválido ({difficulty!r})")

    raw_options = item.get("options")
    if not isinstance(raw_options, dict) or not raw_options:
        raise ValidationError(f"questão {qid}: options obrigatório")
    options = {str(k): str(v) for k, v in raw_options.items()}

    raw_correct = item.get("correct_keys")
    if not isinstance(raw_correct, list) or not raw_correct:
        raise ValidationError(f"questão {qid}: correct_keys obrigatório")
    correct_keys = tuple(str(k) for k in raw_correct)
    if not set(correct_keys).issubset(options.keys()):
        raise ValidationError(f"questão {qid}: correct_keys fora de options")

    multi_select = item.get("multi_select")
    if not isinstance(multi_select, bool) or multi_select != (len(correct_keys) > 1):
        raise ValidationError(f"questão {qid}: multi_select incoerente com correct_keys")

    raw_why_wrong = item.get("why_wrong")
    if not isinstance(raw_why_wrong, dict):
        raise ValidationError(f"questão {qid}: why_wrong obrigatório")
    why_wrong = {str(k): str(v) for k, v in raw_why_wrong.items()}
    expected_wrong = set(options.keys()) - set(correct_keys)
    if set(why_wrong.keys()) != expected_wrong:
        raise ValidationError(f"questão {qid}: why_wrong incoerente com options/correct_keys")

    return Question(
        id=qid,
        domain=cast(DomainId, domain),
        topic=cast(TopicId, topic),
        difficulty=cast(QuestionDifficulty, difficulty),
        text=str(item["text"]),
        options=options,
        correct_keys=correct_keys,
        multi_select=multi_select,
        explanation=str(item["explanation"]),
        why_wrong=why_wrong,
        services=tuple(str(s) for s in item.get("services", [])),
        source_ref=str(item["source_ref"]),
        is_active=bool(item.get("is_active", True)),
    )


def load_seed(
    session_factory: sessionmaker[Session],
    seed_path: Path = DEFAULT_SEED_PATH,
) -> SeedReport:
    """Carrega `seed/questions.json` com validação, upsert idempotente e cobertura."""
    raw = json.loads(seed_path.read_text(encoding="utf-8"))
    bank_version = str(raw["bank_version"])
    raw_questions: list[dict[str, Any]] = list(raw["questions"])

    skipped_drafts: list[str] = []
    parsed_questions: list[Question] = []
    seen_ids: set[str] = set()

    for item in raw_questions:
        if item.get("draft") is True:
            qid = str(item.get("id", "<sem-id>"))
            skipped_drafts.append(qid)
            logger.error(
                "seed skipped draft question",
                extra={"question_id": qid, "bank_version": bank_version},
            )
            continue
        question = _parse_and_validate_question(item)
        if question.id in seen_ids:
            raise ValidationError(f"questão {question.id}: id duplicado no seed")
        seen_ids.add(question.id)
        parsed_questions.append(question)

    with session_factory() as session:
        repo = SQLAlchemyQuestionRepository(session)
        for question in parsed_questions:
            existing = repo.get_by_id(question.id)
            if existing is not None and (
                set(existing.correct_keys) != set(question.correct_keys)
                or existing.multi_select != question.multi_select
            ):
                logger.error(
                    "seed refused correct_keys change",
                    extra={"question_id": question.id, "bank_version": bank_version},
                )
                raise ValidationError(
                    f"questão {question.id}: alteração de correct_keys recusada "
                    "(D-37: inative e crie novo id)"
                )
            repo.upsert(question)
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
        loaded=len(parsed_questions),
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
