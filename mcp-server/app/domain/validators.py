"""Validação local de argumentos das 11 tools MCP (RF-14, D-02, D-12, D-47, D-51, issue #27).

Módulo puro de `domain/`: usa somente a biblioteca padrão.
Valida presença, tipos e faixas dos argumentos antes de acionar a Study API;
a sobrescrita de `user_id` autenticado pertence à guarda da `agent-api` (D-27).
"""

from __future__ import annotations

import unicodedata
from datetime import date
from typing import Any

VALID_LEVELS: frozenset[str] = frozenset({"iniciante", "intermediario"})

VALID_DOMAINS: frozenset[str] = frozenset(
    {
        "cloud_concepts",
        "security_compliance",
        "cloud_technology_services",
        "billing_pricing_support",
    }
)

TOPIC_TO_DOMAIN: dict[str, str] = {
    # Domínio 1: cloud_concepts
    "cloud_benefits": "cloud_concepts",
    "cloud_design_principles": "cloud_concepts",
    "cloud_migration": "cloud_concepts",
    "cloud_economics": "cloud_concepts",
    # Domínio 2: security_compliance
    "shared_responsibility": "security_compliance",
    "security_governance_compliance": "security_compliance",
    "access_management": "security_compliance",
    "security_components": "security_compliance",
    # Domínio 3: cloud_technology_services
    "deploy_operate_methods": "cloud_technology_services",
    "global_infrastructure": "cloud_technology_services",
    "compute_services": "cloud_technology_services",
    "database_services": "cloud_technology_services",
    "network_services": "cloud_technology_services",
    "storage_services": "cloud_technology_services",
    "ai_ml_analytics_services": "cloud_technology_services",
    "other_services": "cloud_technology_services",
    # Domínio 4: billing_pricing_support
    "pricing_models": "billing_pricing_support",
    "billing_budget_cost_tools": "billing_pricing_support",
    "technical_resources_support": "billing_pricing_support",
}

VALID_TOPICS: frozenset[str] = frozenset(TOPIC_TO_DOMAIN)
VALID_MOCK_KINDS: frozenset[str] = frozenset({"full", "domain"})
VALID_FINISH_MODES: frozenset[str] = frozenset({"manual", "automatic"})

NEXT_QUESTIONS_MIN_N = 1
NEXT_QUESTIONS_MAX_N = 10
MAX_ID_LENGTH = 128
MAX_NAME_LENGTH = 50


def _has_control_chars(value: str) -> bool:
    return any(unicodedata.category(ch) == "Cc" for ch in value)


def validate_identifier(value: Any, field_name: str) -> str | None:
    """Valida identificador (`user_id`, `question_id`, `mock_exam_id`)."""
    if not isinstance(value, str):
        return f"Campo `{field_name}` deve ser uma string não vazia."
    cleaned = value.strip()
    if not cleaned or len(cleaned) > MAX_ID_LENGTH:
        return f"Campo `{field_name}` deve ter entre 1 e {MAX_ID_LENGTH} caracteres."
    if cleaned in (".", "..") or "/" in cleaned or "\\" in cleaned:
        return f"Campo `{field_name}` contém formato inválido."
    if _has_control_chars(cleaned):
        return f"Campo `{field_name}` não pode conter caracteres de controle."
    return None


def validate_name(value: Any) -> str | None:
    """Valida nome do aluno (1 a 50 caracteres sem caracteres de controle, INV-02)."""
    if not isinstance(value, str):
        return "Campo `name` deve ser uma string."
    if _has_control_chars(value):
        return "Campo `name` não pode conter caracteres de controle."
    cleaned = value.strip()
    if not cleaned or len(cleaned) > MAX_NAME_LENGTH:
        return f"Campo `name` deve ter entre 1 e {MAX_NAME_LENGTH} caracteres."
    return None


def validate_level(value: Any) -> str | None:
    """Valida nível do aluno (`iniciante` ou `intermediario`, INV-01)."""
    if not isinstance(value, str) or value not in VALID_LEVELS:
        return "Campo `level` deve ser 'iniciante' ou 'intermediario'."
    return None


def validate_exam_date(value: Any) -> str | None:
    """Valida formato ISO `YYYY-MM-DD` da data da prova (opcional)."""
    if value is None:
        return None
    if not isinstance(value, str):
        return "Campo `exam_date` deve estar no formato YYYY-MM-DD."
    try:
        date.fromisoformat(value.strip())
    except ValueError:
        return "Campo `exam_date` deve ser uma data válida no formato YYYY-MM-DD."
    return None


def validate_create_user_args(name: Any, level: Any, exam_date: Any) -> str | None:
    return validate_name(name) or validate_level(level) or validate_exam_date(exam_date)


def validate_update_user_args(
    user_id: Any,
    name: Any,
    level: Any,
    exam_date: Any,
    clear_exam_date: Any,
) -> str | None:
    err = validate_identifier(user_id, "user_id")
    if err:
        return err
    if not isinstance(clear_exam_date, bool):
        return "Campo `clear_exam_date` deve ser booleano."
    if clear_exam_date and exam_date is not None:
        return "Não envie `exam_date` junto com `clear_exam_date=True`."
    if name is not None:
        err = validate_name(name)
        if err:
            return err
    if level is not None:
        err = validate_level(level)
        if err:
            return err
    if exam_date is not None:
        err = validate_exam_date(exam_date)
        if err:
            return err
    return None


def validate_next_questions_args(
    user_id: Any,
    n: Any,
    domain: Any,
    topic: Any,
) -> str | None:
    err = validate_identifier(user_id, "user_id")
    if err:
        return err
    if isinstance(n, bool) or not isinstance(n, int):
        return "Campo `n` deve ser um número inteiro entre 1 e 10."
    if n < NEXT_QUESTIONS_MIN_N or n > NEXT_QUESTIONS_MAX_N:
        return f"Campo `n` deve estar entre {NEXT_QUESTIONS_MIN_N} e {NEXT_QUESTIONS_MAX_N}."
    if domain is not None and (not isinstance(domain, str) or domain not in VALID_DOMAINS):
        return f"Domínio inválido: {domain!r}. Valores aceitos: {sorted(VALID_DOMAINS)}."
    if topic is not None and (not isinstance(topic, str) or topic not in VALID_TOPICS):
        return f"Tópico inválido: {topic!r}. Valores aceitos: {sorted(VALID_TOPICS)}."
    if domain is not None and topic is not None and TOPIC_TO_DOMAIN[topic] != domain:
        return f"Tópico {topic!r} não pertence ao domínio {domain!r}."
    return None


def validate_submit_answer_args(user_id: Any, question_id: Any, selected: Any) -> str | None:
    err = validate_identifier(user_id, "user_id") or validate_identifier(question_id, "question_id")
    if err:
        return err
    if not isinstance(selected, list) or not selected:
        return "Campo `selected` deve ser uma lista não vazia de letras das alternativas."
    for item in selected:
        if not isinstance(item, str) or not item.strip():
            return "Cada item em `selected` deve ser uma string não vazia."
    return None


def validate_start_mock_exam_args(user_id: Any, kind: Any, domain: Any) -> str | None:
    err = validate_identifier(user_id, "user_id")
    if err:
        return err
    if not isinstance(kind, str) or kind not in VALID_MOCK_KINDS:
        return "Campo `kind` deve ser 'full' ou 'domain'."
    if kind == "domain":
        if not isinstance(domain, str) or domain not in VALID_DOMAINS:
            return (
                "Para simulado de domínio (`kind='domain'`), informe um `domain` válido: "
                f"{sorted(VALID_DOMAINS)}."
            )
    elif domain is not None:
        return "Para simulado completo (`kind='full'`), `domain` deve ser omitido (None)."
    return None


def validate_submit_mock_exam_args(
    user_id: Any,
    mock_exam_id: Any,
    answers: Any,
    finish_mode: Any,
) -> str | None:
    err = validate_identifier(user_id, "user_id") or validate_identifier(
        mock_exam_id, "mock_exam_id"
    )
    if err:
        return err
    if not isinstance(answers, dict):
        return "Campo `answers` deve ser um dicionário mapeando question_id para lista de letras."
    for qid, choices in answers.items():
        qid_err = validate_identifier(qid, "answers.question_id")
        if qid_err:
            return qid_err
        if not isinstance(choices, list):
            return f"As respostas da questão {qid!r} devem ser uma lista de strings."
        for choice in choices:
            if not isinstance(choice, str) or not choice.strip():
                return f"Cada alternativa selecionada na questão {qid!r} deve ser string não vazia."
    if not isinstance(finish_mode, str) or finish_mode not in VALID_FINISH_MODES:
        return "Campo `finish_mode` deve ser 'manual' ou 'automatic'."
    return None


VALID_REPORT_CATEGORIES: frozenset[str] = frozenset(
    {"wrong_key", "ambiguous", "outdated_source", "other"}
)


def validate_report_question_args(
    user_id: Any,
    question_id: Any,
    category: Any,
) -> str | None:
    err = validate_identifier(user_id, "user_id") or validate_identifier(question_id, "question_id")
    if err:
        return err
    if not isinstance(category, str) or category not in VALID_REPORT_CATEGORIES:
        return (
            "Campo `category` deve ser um de: 'wrong_key', 'ambiguous', "
            "'outdated_source' ou 'other'."
        )
    return None
