"""Router HTTP do catálogo de domínios e tópicos (`GET /topics`, RF-02, D-12, issue #19)."""

from collections.abc import Callable

from fastapi import APIRouter, Depends

from app.api.dependencies import get_uow_factory
from app.api.schemas import DomainTopicsOut, TopicOut, TopicsOut
from app.application.ports import UnitOfWork
from app.application.use_cases.topics import ListTopicsUseCase

router = APIRouter(tags=["topics"])


@router.get("/topics", response_model=TopicsOut)
def list_topics(
    uow_factory: Callable[[], UnitOfWork] = Depends(get_uow_factory),  # noqa: B008
) -> TopicsOut:
    """Lista os domínios e os 19 tópicos fechados do `exam_spec` com contagem ativa."""
    catalog = ListTopicsUseCase(uow_factory).execute()
    return TopicsOut(
        exam_code=catalog.exam_code,
        exam_name=catalog.exam_name,
        domains=[
            DomainTopicsOut(
                id=dom.id,
                name_pt=dom.name_pt,
                name_en=dom.name_en,
                weight=dom.weight,
                question_count=dom.question_count,
                topics=[
                    TopicOut(
                        id=top.id,
                        domain_id=top.domain_id,
                        task_statement=top.task_statement,
                        name_pt=top.name_pt,
                        name_en=top.name_en,
                        question_count=top.question_count,
                    )
                    for top in dom.topics
                ],
            )
            for dom in catalog.domains
        ],
    )
