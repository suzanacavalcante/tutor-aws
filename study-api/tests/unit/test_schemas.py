"""Testes de contrato e anti-vazamento dos schemas Pydantic (issue #14).

Cobre as invariantes INV-01, INV-02, INV-10, INV-32, INV-51, INV-55, INV-69 e RF-31.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.api.schemas import (
    ESTIMATE_WARNING_TEXT,
    FORBIDDEN_PUBLIC_FIELDS,
    FORBIDDEN_UNSCORED_FIELDS,
    ActiveMockExamOut,
    AnswerRequest,
    AnswerResult,
    DomainResultOut,
    DomainShortage,
    MockExamCreate,
    MockExamPublic,
    MockExamQuestionFeedback,
    MockExamRefusedError,
    MockExamResult,
    NextQuestionsRequest,
    ProgressOut,
    QuestionPublic,
    ReviewQueueItem,
    ReviewQueueOut,
    ReviewQueuePreviewItem,
    UserCreate,
    UserUpdate,
)
from app.domain.exam_spec import DOMAIN_IDS, TOPIC_IDS


def _collect_schema_keys(schema: dict[str, Any]) -> set[str]:
    """Percorre recursivamente um JSON Schema Pydantic e coleta todos os nomes de propriedades."""
    keys: set[str] = set()
    props = schema.get("properties")
    if isinstance(props, dict):
        keys.update(props.keys())
        for value in props.values():
            if isinstance(value, dict):
                keys.update(_collect_schema_keys(value))
    defs = schema.get("$defs")
    if isinstance(defs, dict):
        for sub in defs.values():
            if isinstance(sub, dict):
                keys.update(_collect_schema_keys(sub))
    items = schema.get("items")
    if isinstance(items, dict):
        keys.update(_collect_schema_keys(items))
    return keys


# --- INV-01, INV-02, INV-03 (UserCreate e UserUpdate) ---------------------------------


def test_inv_01_nivel_do_aluno_aceita_so_iniciante_e_intermediario() -> None:
    assert UserCreate(name="Ana", level="iniciante").level == "iniciante"
    assert UserCreate(name="Ana", level="intermediario").level == "intermediario"
    assert UserUpdate(level="intermediario").level == "intermediario"

    with pytest.raises(ValidationError):
        UserCreate(name="Ana", level="avancado")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        UserUpdate(level="avancado")  # type: ignore[arg-type]


def test_inv_02_nome_ate_50_caracteres_com_trim_e_sem_so_espacos() -> None:
    assert UserCreate(name="  Suzana  ", level="iniciante").name == "Suzana"
    assert len(UserCreate(name="á" * 50, level="iniciante").name) == 50

    for bad_name in ("", "   ", "a" * 51, "á" * 51):
        with pytest.raises(ValidationError):
            UserCreate(name=bad_name, level="iniciante")
        with pytest.raises(ValidationError):
            UserUpdate(name=bad_name)


def test_inv_03_data_da_prova_hoje_ou_futura_em_cadastro_e_alteracao() -> None:
    today = date(2026, 11, 27)
    ctx = {"today": today}

    u_today = UserCreate.model_validate(
        {"name": "Ana", "level": "iniciante", "exam_date": today},
        context=ctx,
    )
    assert u_today.exam_date == today

    u_future = UserUpdate.model_validate({"exam_date": date(2026, 12, 20)}, context=ctx)
    assert u_future.exam_date == date(2026, 12, 20)

    with pytest.raises(ValidationError):
        UserCreate.model_validate(
            {"name": "Ana", "level": "iniciante", "exam_date": date(2026, 11, 26)},
            context=ctx,
        )
    with pytest.raises(ValidationError):
        UserUpdate.model_validate({"exam_date": date(2026, 11, 26)}, context=ctx)


# --- INV-51 e D-12 (domínios e tópicos vêm do exam_spec) ------------------------------


def test_inv_51_next_questions_e_mock_create_usam_exam_spec() -> None:
    for dom in DOMAIN_IDS:
        assert NextQuestionsRequest(n=1, domain=dom).domain == dom
        assert MockExamCreate(kind="domain", domain=dom).domain == dom
    for top in TOPIC_IDS:
        assert NextQuestionsRequest(n=1, topic=top).topic == top

    with pytest.raises(ValidationError):
        NextQuestionsRequest(n=1, domain="dominio_invalido")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        NextQuestionsRequest(n=1, topic="topico_invalido")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        NextQuestionsRequest(n=0)
    with pytest.raises(ValidationError):
        MockExamCreate(kind="full", domain="cloud_concepts")
    with pytest.raises(ValidationError):
        MockExamCreate(kind="domain", domain=None)


# --- INV-10 e INV-69 (anti-vazamento estrutural nos schemas públicos) -----------------


@pytest.mark.parametrize(
    "model_cls",
    [QuestionPublic, ReviewQueueItem, ReviewQueueOut, MockExamPublic, ActiveMockExamOut],
)
def test_inv_10_e_inv_69_schemas_publicos_nao_declaram_campos_proibidos(
    model_cls: type[BaseModel],
) -> None:
    keys = _collect_schema_keys(model_cls.model_json_schema())
    assert keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS), keys & FORBIDDEN_PUBLIC_FIELDS
    assert keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS), keys & FORBIDDEN_UNSCORED_FIELDS


def test_inv_10_progress_e_preview_sem_campos_proibidos_nem_texto_de_questao() -> None:
    progress_keys = _collect_schema_keys(ProgressOut.model_json_schema())
    assert progress_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
    assert progress_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)

    preview_keys = _collect_schema_keys(ReviewQueuePreviewItem.model_json_schema())
    assert "text" not in preview_keys
    assert "options" not in preview_keys


def test_inv_10_question_public_rejeita_campos_extras_proibidos() -> None:
    base = {
        "id": "q1",
        "domain": "cloud_concepts",
        "topic": "cloud_benefits",
        "difficulty": "easy",
        "text": "Question?",
        "options": {"A": "One", "B": "Two"},
        "multi_select": False,
    }
    assert QuestionPublic.model_validate(base).id == "q1"

    for field in ("correct_keys", "explanation", "why_wrong", "scored"):
        with pytest.raises(ValidationError):
            QuestionPublic.model_validate({**base, field: "vazou"})


def test_answer_request_e_answer_result_apos_resposta() -> None:
    req = AnswerRequest(question_id="q1", selected=["A"])
    assert req.selected == ["A"]

    res = AnswerResult(
        correct=True,
        correct_keys=["A"],
        explanation="Explicação.",
        why_wrong={"B": "Motivo B"},
        source_ref="https://docs.aws.amazon.com/ec2/",
    )
    assert res.correct_keys == ["A"]


# --- INV-32, INV-55, INV-69 (MockExamResult e DomainResultOut) ------------------------


def test_inv_55_domain_result_nao_tem_nota_escalada_por_dominio() -> None:
    keys = _collect_schema_keys(DomainResultOut.model_json_schema())
    assert "scaled_score" not in keys
    assert "estimated_scaled_score" not in keys
    assert "score_100_1000" not in keys

    with pytest.raises(ValidationError):
        DomainResultOut.model_validate(
            {
                "domain": "cloud_concepts",
                "name_pt": "Conceitos de Nuvem",
                "correct": 10,
                "total": 12,
                "accuracy_pct": 83.3,
                "band": "atencao",
                "low_sample_warning": False,
                "estimated_scaled_score": 850,
            }
        )


def test_inv_32_e_inv_69_mock_exam_result_revela_15_nao_pontuadas_e_exige_aviso() -> None:
    now = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)
    questions = [
        MockExamQuestionFeedback(
            question_id=f"q{i}",
            domain="cloud_concepts",
            topic="cloud_benefits",
            selected=["A"],
            correct=True,
            scored=(i <= 50),
            correct_keys=["A"],
            explanation="Explicação.",
            why_wrong={"B": "Errada"},
            source_ref="https://docs.aws.amazon.com/",
        )
        for i in range(1, 66)
    ]
    domain_res = DomainResultOut(
        domain="cloud_concepts",
        name_pt="Conceitos de Nuvem",
        correct=10,
        total=12,
        accuracy_pct=83.3,
        band="atencao",
        low_sample_warning=False,
    )

    result = MockExamResult(
        id="m1",
        user_id="u1",
        kind="full",
        status="finished",
        finish_mode="manual",
        started_at=now,
        finished_at=now,
        score_pct=80.0,
        estimated_scaled_score=820,
        passed=True,
        repeated_scored_count=0,
        by_domain=[domain_res],
        questions=questions,
    )
    assert result.estimate_warning == ESTIMATE_WARNING_TEXT
    assert sum(1 for q in result.questions if q.scored) == 50
    assert sum(1 for q in result.questions if not q.scored) == 15

    # INV-32: aviso vazio é rejeitado
    with pytest.raises(ValidationError):
        MockExamResult(
            id="m2",
            user_id="u1",
            kind="full",
            status="finished",
            finish_mode="manual",
            started_at=now,
            finished_at=now,
            score_pct=80.0,
            estimated_scaled_score=820,
            passed=True,
            estimate_warning="   ",
            by_domain=[domain_res],
            questions=questions,
        )

    # INV-55 / D-51: simulado de domínio não tem nota estimada nem aprovado
    with pytest.raises(ValidationError):
        MockExamResult(
            id="m3",
            user_id="u1",
            kind="domain",
            domain="cloud_concepts",
            status="finished",
            finish_mode="manual",
            started_at=now,
            finished_at=now,
            score_pct=80.0,
            estimated_scaled_score=820,
            by_domain=[domain_res],
            questions=questions[:10],
        )


# --- RF-31 (409 de simulado completo recusado) ----------------------------------------


def test_rf_31_schema_de_recusa_de_simulado_completo() -> None:
    err = MockExamRefusedError(
        detail="Faltam questões ativas no domínio de segurança.",
        reason="domain_short",
        shortages=[DomainShortage(domain="security_compliance", missing=3)],
    )
    assert err.reason == "domain_short"
    assert err.shortages[0].missing == 3

    # `questions_locked` foi removido pela decisão de 2026-11-25 (#80, INV-71)
    with pytest.raises(ValidationError):
        MockExamRefusedError(
            detail="Travado",
            reason="questions_locked",  # type: ignore[arg-type]
            shortages=[],
        )
