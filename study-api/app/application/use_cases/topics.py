"""Caso de uso de consulta ao catálogo de domínios e tópicos (RF-02, D-12)."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from app.application.ports import UnitOfWork
from app.domain.exam_spec import (
    DOMAINS,
    EXAM_CODE,
    EXAM_NAME,
    DomainId,
    TopicId,
    topics_of,
)


@dataclass(frozen=True)
class TopicCatalogItem:
    id: TopicId
    domain_id: DomainId
    task_statement: str
    name_pt: str
    name_en: str
    question_count: int


@dataclass(frozen=True)
class DomainCatalogItem:
    id: DomainId
    name_pt: str
    name_en: str
    weight: int
    question_count: int
    topics: tuple[TopicCatalogItem, ...]


@dataclass(frozen=True)
class TopicsCatalog:
    exam_code: str
    exam_name: str
    domains: tuple[DomainCatalogItem, ...]


class ListTopicsUseCase:
    """Devolve domínios e tópicos da lista fechada do `exam_spec` com contagem ativa (D-12)."""

    def __init__(self, uow_factory: Callable[[], UnitOfWork]) -> None:
        self._uow_factory = uow_factory

    def execute(self) -> TopicsCatalog:
        with self._uow_factory() as uow:
            active_questions = uow.questions.list_active()

        domain_counts: Counter[DomainId] = Counter(q.domain for q in active_questions)
        topic_counts: Counter[TopicId] = Counter(q.topic for q in active_questions)

        domain_items: list[DomainCatalogItem] = []
        for dom in DOMAINS:
            topic_items = tuple(
                TopicCatalogItem(
                    id=t.id,
                    domain_id=t.domain_id,
                    task_statement=t.task_statement,
                    name_pt=t.name_pt,
                    name_en=t.name_en,
                    question_count=topic_counts.get(t.id, 0),
                )
                for t in topics_of(dom.id)
            )
            domain_items.append(
                DomainCatalogItem(
                    id=dom.id,
                    name_pt=dom.name_pt,
                    name_en=dom.name_en,
                    weight=dom.weight,
                    question_count=domain_counts.get(dom.id, 0),
                    topics=topic_items,
                )
            )

        return TopicsCatalog(
            exam_code=EXAM_CODE,
            exam_name=EXAM_NAME,
            domains=tuple(domain_items),
        )
