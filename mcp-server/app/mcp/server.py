"""Servidor FastMCP do Tutor AWS com as 10 tools oficiais e `/health` (RF-14, issue #27).

Regras estruturais:
- Exatamente 10 tools (sem `get_mock_exam_result` — PD-23 — e sem `report_question` — D-61/F2-04).
- A saída de cada tool é exatamente o `dict` (ou `list[dict]` em `next_questions`) devolvido pelo
  client/gateway, sem reescrever nem omitir campos (incluindo 409 `RF-31` e repetidas `RF-32`).
- Chamadas síncronas ao `StudyApiGateway` rodam em thread de trabalho (`anyio.to_thread.run_sync`)
  para nunca bloquear o event loop do FastMCP.
- Validação local de argumentos devolve `make_error_dict("validation_error", ..., status=422)` sem
  acionar a Study API e sem levantar exceção não tratada ao LLM.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Annotated, Any

import anyio
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.application.use_cases import StudyApiGateway
from app.config import Settings
from app.domain.anti_leak import strip_forbidden_fields
from app.domain.errors import make_error_dict
from app.domain.validators import (
    validate_create_user_args,
    validate_identifier,
    validate_next_questions_args,
    validate_report_question_args,
    validate_start_mock_exam_args,
    validate_submit_answer_args,
    validate_submit_mock_exam_args,
    validate_update_user_args,
)
from app.mcp.descriptions import (
    CREATE_USER_DESCRIPTION,
    GET_PROGRESS_DESCRIPTION,
    GET_REVIEW_QUEUE_DESCRIPTION,
    GET_USER_PROFILE_DESCRIPTION,
    LIST_TOPICS_DESCRIPTION,
    NEXT_QUESTIONS_DESCRIPTION,
    REPORT_QUESTION_DESCRIPTION,
    START_MOCK_EXAM_DESCRIPTION,
    SUBMIT_ANSWER_DESCRIPTION,
    SUBMIT_MOCK_EXAM_DESCRIPTION,
    UPDATE_USER_DESCRIPTION,
)

MCP_INSTRUCTIONS = (
    "Servidor MCP do Tutor AWS (CLF-C02). Use SEMPRE as tools para aplicar questões, corrigir "
    "respostas, gerenciar simulados e consultar progresso. NUNCA invente questões, alternativas, "
    "gabaritos ou notas. A nota do simulado completo é sempre uma estimativa linear sobre as 50 "
    "questões pontuadas."
)

#: Nomes canônicos das 11 tools expostas na Fase 2 (RF-14, D-47, PD-23, D-61, ADR-0017).
EXPECTED_TOOL_NAMES: tuple[str, ...] = (
    "create_user",
    "update_user",
    "get_user_profile",
    "list_topics",
    "next_questions",
    "submit_answer",
    "start_mock_exam",
    "submit_mock_exam",
    "get_review_queue",
    "get_progress",
    "report_question",
)


async def _run_sync(func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Executa chamada síncrona do gateway fora do event loop do FastMCP."""
    return await anyio.to_thread.run_sync(partial(func, *args, **kwargs))


def _validation_error(message: str) -> dict[str, Any]:
    return make_error_dict("validation_error", message, status=422)


def create_mcp_server(
    gateway: StudyApiGateway,
    *,
    settings: Settings | None = None,
) -> FastMCP:
    """Cria e configura o `FastMCP` com transporte `streamable-http`, `/health` e 10 tools."""
    cfg = settings or Settings()
    mcp = FastMCP(
        name="tutor-aws-mcp",
        instructions=MCP_INSTRUCTIONS,
        host=cfg.host,
        port=cfg.port,
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
    )

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_request: Request) -> JSONResponse:
        upstream = await _run_sync(gateway.health)
        if isinstance(upstream, dict) and upstream.get("status") == "ok":
            return JSONResponse({"status": "ok", "service": "mcp-server", "study_api": "ok"})
        return JSONResponse(
            {"status": "degraded", "service": "mcp-server", "study_api": "unavailable"},
            status_code=503,
        )

    @mcp.tool(name="create_user", description=CREATE_USER_DESCRIPTION)
    async def create_user(
        name: Annotated[str, Field(description="Nome do aluno (1 a 50 caracteres).")],
        level: Annotated[
            str,
            Field(description="Nível atual do aluno: 'iniciante' ou 'intermediario'."),
        ],
        exam_date: Annotated[
            str | None,
            Field(description="Data opcional da prova no formato ISO YYYY-MM-DD."),
        ] = None,
    ) -> dict[str, Any]:
        err = validate_create_user_args(name, level, exam_date)
        if err:
            return _validation_error(err)
        return await _run_sync(
            gateway.create_user,
            name=name,
            level=level,
            exam_date=exam_date,
        )

    @mcp.tool(name="update_user", description=UPDATE_USER_DESCRIPTION)
    async def update_user(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        name: Annotated[
            str | None,
            Field(description="Novo nome do aluno (1 a 50 caracteres), se alterado."),
        ] = None,
        level: Annotated[
            str | None,
            Field(description="Novo nível ('iniciante' ou 'intermediario'), se alterado."),
        ] = None,
        exam_date: Annotated[
            str | None,
            Field(description="Nova data da prova (YYYY-MM-DD), se alterada."),
        ] = None,
        clear_exam_date: Annotated[
            bool,
            Field(description="Defina True para remover a data da prova cadastrada."),
        ] = False,
    ) -> dict[str, Any]:
        err = validate_update_user_args(user_id, name, level, exam_date, clear_exam_date)
        if err:
            return _validation_error(err)
        return await _run_sync(
            gateway.update_user,
            user_id,
            name=name,
            level=level,
            exam_date=exam_date,
            clear_exam_date=clear_exam_date,
        )

    @mcp.tool(name="get_user_profile", description=GET_USER_PROFILE_DESCRIPTION)
    async def get_user_profile(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
    ) -> dict[str, Any]:
        err = validate_identifier(user_id, "user_id")
        if err:
            return _validation_error(err)
        return await _run_sync(gateway.get_user, user_id)

    @mcp.tool(name="list_topics", description=LIST_TOPICS_DESCRIPTION)
    async def list_topics() -> dict[str, Any]:
        return strip_forbidden_fields(await _run_sync(gateway.list_topics))

    @mcp.tool(name="next_questions", description=NEXT_QUESTIONS_DESCRIPTION)
    async def next_questions(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        n: Annotated[
            int,
            Field(description="Quantidade de questões desejadas (inteiro entre 1 e 10)."),
        ] = 1,
        domain: Annotated[
            str | None,
            Field(
                description=(
                    "Filtro opcional de domínio CLF-C02: 'cloud_concepts', "
                    "'security_compliance', 'cloud_technology_services' ou "
                    "'billing_pricing_support'."
                )
            ),
        ] = None,
        topic: Annotated[
            str | None,
            Field(description="Filtro opcional de tópico da lista fechada do exam_spec (D-12)."),
        ] = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        err = validate_next_questions_args(user_id, n, domain, topic)
        if err:
            return _validation_error(err)
        result = await _run_sync(
            gateway.next_questions,
            user_id,
            n=n,
            domain=domain,
            topic=topic,
        )
        return strip_forbidden_fields(result)

    @mcp.tool(name="submit_answer", description=SUBMIT_ANSWER_DESCRIPTION)
    async def submit_answer(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        question_id: Annotated[str, Field(description="Identificador da questão respondida.")],
        selected: Annotated[
            list[str],
            Field(description="Lista não vazia de letras selecionadas pelo aluno (ex.: ['A'])."),
        ],
    ) -> dict[str, Any]:
        err = validate_submit_answer_args(user_id, question_id, selected)
        if err:
            return _validation_error(err)
        return await _run_sync(
            gateway.submit_answer,
            user_id,
            question_id=question_id,
            selected=selected,
        )

    @mcp.tool(name="start_mock_exam", description=START_MOCK_EXAM_DESCRIPTION)
    async def start_mock_exam(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        kind: Annotated[
            str,
            Field(description="Tipo do simulado: 'full' (completo) ou 'domain' (por domínio)."),
        ] = "full",
        domain: Annotated[
            str | None,
            Field(
                description=(
                    "Domínio obrigatório quando kind='domain' ('cloud_concepts', "
                    "'security_compliance', 'cloud_technology_services' ou "
                    "'billing_pricing_support'); omitir quando kind='full'."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        err = validate_start_mock_exam_args(user_id, kind, domain)
        if err:
            return _validation_error(err)
        result = await _run_sync(
            gateway.start_mock_exam,
            user_id,
            kind=kind,
            domain=domain,
        )
        return strip_forbidden_fields(result)

    @mcp.tool(name="submit_mock_exam", description=SUBMIT_MOCK_EXAM_DESCRIPTION)
    async def submit_mock_exam(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        mock_exam_id: Annotated[str, Field(description="Identificador do simulado em andamento.")],
        answers: Annotated[
            dict[str, list[str]],
            Field(description="Mapa {question_id: ['A', ...]} com as respostas do aluno."),
        ],
        finish_mode: Annotated[
            str,
            Field(description="Modo de finalização: 'manual' ou 'automatic'."),
        ] = "manual",
    ) -> dict[str, Any]:
        err = validate_submit_mock_exam_args(user_id, mock_exam_id, answers, finish_mode)
        if err:
            return _validation_error(err)
        return await _run_sync(
            gateway.submit_mock_exam,
            user_id,
            mock_exam_id,
            answers=answers,
            finish_mode=finish_mode,
        )

    @mcp.tool(name="get_review_queue", description=GET_REVIEW_QUEUE_DESCRIPTION)
    async def get_review_queue(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
    ) -> dict[str, Any]:
        err = validate_identifier(user_id, "user_id")
        if err:
            return _validation_error(err)
        return strip_forbidden_fields(await _run_sync(gateway.get_review_queue, user_id))

    @mcp.tool(name="get_progress", description=GET_PROGRESS_DESCRIPTION)
    async def get_progress(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
    ) -> dict[str, Any]:
        err = validate_identifier(user_id, "user_id")
        if err:
            return _validation_error(err)
        return strip_forbidden_fields(await _run_sync(gateway.get_progress, user_id))

    @mcp.tool(name="report_question", description=REPORT_QUESTION_DESCRIPTION)
    async def report_question(
        user_id: Annotated[str, Field(description="Identificador obrigatório do aluno.")],
        question_id: Annotated[str, Field(description="Identificador da questão reportada.")],
        category: Annotated[
            str,
            Field(
                description=(
                    "Categoria fechada do reporte: 'wrong_key', 'ambiguous', "
                    "'outdated_source' ou 'other'."
                )
            ),
        ],
    ) -> dict[str, Any]:
        err = validate_report_question_args(user_id, question_id, category)
        if err:
            return _validation_error(err)
        result = await _run_sync(
            gateway.report_question,
            user_id,
            question_id=question_id,
            category=category,
        )
        return strip_forbidden_fields(result)

    return mcp
