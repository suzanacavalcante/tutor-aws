"""Testes de contrato e anti-vazamento dos schemas Pydantic (issue #14).

Cobre as invariantes INV-01, INV-02, INV-10, INV-32, INV-51, INV-55, INV-69 e RF-31.
"""

from datetime import UTC, date, datetime
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.api.schemas import (
    DOMAIN_ESTIMATE_WARNING_TEXT,
    ESTIMATE_WARNING_TEXT,
    FORBIDDEN_PUBLIC_FIELDS,
    FORBIDDEN_UNSCORED_FIELDS,
    REPEATED_WARNING_TEXT,
    REPEATED_WARNING_THRESHOLD,
    ActiveMockExamOut,
    AnswerRequest,
    AnswerResult,
    DomainResultOut,
    DomainShortage,
    MockExamCreate,
    MockExamHistoryItem,
    MockExamPublic,
    MockExamQuestionFeedback,
    MockExamRefusedError,
    MockExamResult,
    MockExamSubmit,
    NextQuestionsRequest,
    ProgressOut,
    QuestionPublic,
    ReviewQueueItem,
    ReviewQueueOut,
    ReviewQueuePreviewItem,
    StudyPlanOut,
    StudyPlanSummaryOut,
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


def _collect_dump_keys(value: Any) -> set[str]:
    """Coleta as chaves de um dump real (pega `@computed_field` e `serialization_alias`)."""
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, sub in value.items():
            keys.add(key)
            keys.update(_collect_dump_keys(sub))
    elif isinstance(value, list):
        for sub in value:
            keys.update(_collect_dump_keys(sub))
    return keys


def _public_keys(model_cls: type[BaseModel], instance: BaseModel | None = None) -> set[str]:
    """Chaves expostas: JSON Schema de validação e de serialização e, se houver, dump real."""
    keys = _collect_schema_keys(model_cls.model_json_schema(mode="validation"))
    keys |= _collect_schema_keys(model_cls.model_json_schema(mode="serialization"))
    if instance is not None:
        keys |= _collect_dump_keys(instance.model_dump(mode="json", by_alias=True))
    return keys


_NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


def _question_public() -> QuestionPublic:
    return QuestionPublic(
        id="q1",
        domain="cloud_concepts",
        topic="cloud_benefits",
        difficulty="easy",
        text="Question?",
        options={"A": "One", "B": "Two"},
        multi_select=False,
    )


def _domain_result() -> DomainResultOut:
    return DomainResultOut(
        domain="cloud_concepts",
        name_pt="Conceitos de Nuvem",
        correct=10,
        total=12,
        accuracy_pct=83.3,
        band="atencao",
        low_sample_warning=False,
    )


def _public_samples() -> dict[type[BaseModel], BaseModel]:
    question = _question_public()
    review_item = ReviewQueueItem(question=question, box=1, due_at=_NOW)
    active = ActiveMockExamOut(id="m1", kind="full", started_at=_NOW, deadline_at=_NOW)
    history = MockExamHistoryItem(
        id="m0",
        kind="full",
        finished_at=_NOW,
        score_pct=80.0,
        estimated_scaled_score=820,
        estimate_warning=ESTIMATE_WARNING_TEXT,
        passed=True,
        repeated_scored_count=REPEATED_WARNING_THRESHOLD,
        repeated_warning=REPEATED_WARNING_TEXT,
        by_domain=[_domain_result()],
    )
    preview = ReviewQueuePreviewItem(
        question_id="q1", domain="cloud_concepts", topic="cloud_benefits", due_at=_NOW
    )
    return {
        QuestionPublic: question,
        ReviewQueueItem: review_item,
        ReviewQueueOut: ReviewQueueOut(total_due=1, items=[review_item]),
        MockExamPublic: MockExamPublic(
            id="m1",
            user_id="u1",
            kind="full",
            status="in_progress",
            started_at=_NOW,
            deadline_at=_NOW,
            questions=[question],
        ),
        ActiveMockExamOut: active,
        ProgressOut: ProgressOut(
            user_id="u1",
            total_answered=1,
            readiness="inicial",
            by_domain=[],
            by_topic=[],
            weak_points=[],
            due_reviews_count=1,
            due_reviews_preview=[preview],
            active_mock_exam=active,
            mock_history=[history],
            server_time=_NOW,
            study_plan=StudyPlanOut(
                mode="sem_data",
                summary=StudyPlanSummaryOut(
                    total=19, seen=0, to_review=0, to_study=19, unscheduled=0
                ),
                periods=[],
                unscheduled=[],
                covered=[],
            ),
        ),
        ReviewQueuePreviewItem: preview,
    }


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


def test_inv_02_nome_com_caractere_de_controle_e_recusado() -> None:
    for bad_name in ("a\u0000b", "a\nb", "a\tb", "a\x7fb"):
        with pytest.raises(ValidationError):
            UserCreate(name=bad_name, level="iniciante")
        with pytest.raises(ValidationError):
            UserUpdate(name=bad_name)


def test_inv_03_schema_nao_valida_data_da_prova_a_regra_fica_no_caso_de_uso() -> None:
    # Fonte única da regra "não pode ser passada": caso de uso com Clock injetado (RNF-15).
    assert UserCreate(name="Ana", level="iniciante", exam_date=date(2000, 1, 1)).exam_date
    assert UserUpdate(exam_date=date(2000, 1, 1)).exam_date == date(2000, 1, 1)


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
    keys = _public_keys(model_cls, _public_samples()[model_cls])
    assert keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS), keys & FORBIDDEN_PUBLIC_FIELDS
    assert keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS), keys & FORBIDDEN_UNSCORED_FIELDS


def test_inv_10_progress_e_preview_sem_campos_proibidos_nem_texto_de_questao() -> None:
    samples = _public_samples()
    progress_keys = _public_keys(ProgressOut, samples[ProgressOut])
    assert progress_keys.isdisjoint(FORBIDDEN_PUBLIC_FIELDS)
    assert progress_keys.isdisjoint(FORBIDDEN_UNSCORED_FIELDS)

    preview_keys = _public_keys(ReviewQueuePreviewItem, samples[ReviewQueuePreviewItem])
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
    assert AnswerRequest(question_id="q1", selected=[" B ", "E"]).selected == ["B", "E"]

    bad_selections: list[list[str]] = [
        [],
        ["A", "A"],
        ["a"],
        ["AB"],
        ["1"],
        [" "],
        [chr(ord("A") + i) for i in range(26)] + ["A"],
    ]
    for bad in bad_selections:
        with pytest.raises(ValidationError):
            AnswerRequest(question_id="q1", selected=bad)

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
    assert result.repeated_warning is None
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


# --- UserUpdate: null explícito (D-47) ------------------------------------------------


def test_user_update_rejeita_null_em_nome_e_nivel_e_aceita_null_na_data() -> None:
    for field in ("name", "level"):
        with pytest.raises(ValidationError):
            UserUpdate.model_validate({field: None})

    removed = UserUpdate.model_validate({"exam_date": None})
    assert removed.exam_date is None
    assert "exam_date" in removed.model_fields_set

    omitted = UserUpdate.model_validate({})
    assert omitted.name is None and omitted.level is None
    assert omitted.model_fields_set == set()


# --- MockExamSubmit (D-03, INV-28) ----------------------------------------------------


def test_mock_exam_submit_aceita_em_branco_e_valida_chaves() -> None:
    assert MockExamSubmit().answers == {}
    submit = MockExamSubmit(answers={"q1": [" A "], "q2": []})
    assert submit.answers == {"q1": ["A"], "q2": []}

    full = {f"q{i}": ["A"] for i in range(65)}
    assert len(MockExamSubmit(answers=full).answers) == 65

    bad_answers: list[dict[str, list[str]]] = [
        {**full, "q65": ["A"]},
        {"q1": ["A", "A"]},
        {"q1": ["a"]},
        {"  ": ["A"]},
        {"q1": ["A"], " q1 ": ["B"]},
    ]
    for bad in bad_answers:
        with pytest.raises(ValidationError):
            MockExamSubmit(answers=bad)


# --- RF-32, INV-73, D-59, INV-69, FN-08, D-51, D-56 (resultado e histórico) -----------


def _feedback(i: int, *, scored: bool) -> MockExamQuestionFeedback:
    return MockExamQuestionFeedback(
        question_id=f"q{i}",
        domain="cloud_concepts",
        topic="cloud_benefits",
        selected=["A"],
        correct=True,
        scored=scored,
        correct_keys=["A"],
        explanation="Explicação.",
        why_wrong={"B": "Errada"},
        source_ref="https://docs.aws.amazon.com/",
    )


def _full_questions(unscored: int = 15) -> list[MockExamQuestionFeedback]:
    return [_feedback(i, scored=i > unscored) for i in range(1, 66)]


def _result(**overrides: Any) -> MockExamResult:
    data: dict[str, Any] = {
        "id": "m1",
        "user_id": "u1",
        "kind": "full",
        "status": "finished",
        "finish_mode": "manual",
        "started_at": _NOW,
        "finished_at": _NOW,
        "score_pct": 80.0,
        "estimated_scaled_score": 820,
        "passed": True,
        "repeated_scored_count": 0,
        "by_domain": [_domain_result()],
        "questions": _full_questions(),
    }
    data.update(overrides)
    return MockExamResult.model_validate(data)


def _domain_result_overrides() -> dict[str, Any]:
    return {
        "kind": "domain",
        "domain": "cloud_concepts",
        "estimated_scaled_score": None,
        "passed": None,
        "repeated_scored_count": None,
        "questions": [_feedback(i, scored=True) for i in range(1, 11)],
    }


def test_rf_32_rotulo_de_repetidas_se_e_somente_se_atinge_o_limiar() -> None:
    below = REPEATED_WARNING_THRESHOLD - 1
    assert _result(repeated_scored_count=below).repeated_warning is None
    at = _result(
        repeated_scored_count=REPEATED_WARNING_THRESHOLD, repeated_warning=REPEATED_WARNING_TEXT
    )
    assert at.repeated_warning == REPEATED_WARNING_TEXT

    invalid: list[dict[str, Any]] = [
        {"repeated_scored_count": None},
        {"repeated_scored_count": below, "repeated_warning": REPEATED_WARNING_TEXT},
        {"repeated_scored_count": REPEATED_WARNING_THRESHOLD},
        {"repeated_scored_count": 12, "repeated_warning": "outro texto"},
        {**_domain_result_overrides(), "repeated_scored_count": 0},
        {**_domain_result_overrides(), "repeated_warning": REPEATED_WARNING_TEXT},
    ]
    for overrides in invalid:
        with pytest.raises(ValidationError):
            _result(**overrides)


def test_inv_69_completo_exige_15_nao_pontuadas_e_passed_dominio_nenhuma() -> None:
    for overrides in (
        {"questions": _full_questions(unscored=14)},
        {"questions": _full_questions(unscored=16)},
        {"passed": None},
        {**_domain_result_overrides(), "questions": [_feedback(1, scored=False)]},
    ):
        with pytest.raises(ValidationError):
            _result(**overrides)


def test_d_51_aviso_de_estimativa_conforme_o_tipo_de_simulado() -> None:
    domain = _result(**_domain_result_overrides())
    assert domain.estimate_warning == DOMAIN_ESTIMATE_WARNING_TEXT
    assert "nota estimada" not in domain.estimate_warning.lower().split(";")[0]
    assert _result().estimate_warning == ESTIMATE_WARNING_TEXT

    with pytest.raises(ValidationError):
        _result(**_domain_result_overrides(), estimate_warning=ESTIMATE_WARNING_TEXT)
    with pytest.raises(ValidationError):
        _result(estimate_warning=DOMAIN_ESTIMATE_WARNING_TEXT)


def test_inv_60_historico_completo_com_nota_exige_aviso_e_contagem() -> None:
    base: dict[str, Any] = {
        "id": "m0",
        "kind": "full",
        "finished_at": _NOW,
        "score_pct": 80.0,
        "estimated_scaled_score": 820,
        "estimate_warning": ESTIMATE_WARNING_TEXT,
        "passed": True,
        "repeated_scored_count": 0,
        "by_domain": [_domain_result()],
    }
    assert MockExamHistoryItem.model_validate(base).estimate_warning == ESTIMATE_WARNING_TEXT
    domain_item = {
        **base,
        "kind": "domain",
        "domain": "cloud_concepts",
        "estimated_scaled_score": None,
        "estimate_warning": None,
        "passed": None,
        "repeated_scored_count": None,
    }
    assert MockExamHistoryItem.model_validate(domain_item).kind == "domain"

    for overrides in (
        {"estimate_warning": None},
        {"estimate_warning": DOMAIN_ESTIMATE_WARNING_TEXT},
        {"repeated_scored_count": None},
        {"repeated_scored_count": 10},
    ):
        with pytest.raises(ValidationError):
            MockExamHistoryItem.model_validate({**base, **overrides})
    for overrides in (
        {"estimate_warning": ESTIMATE_WARNING_TEXT},
        {"repeated_scored_count": 0},
        {"estimated_scaled_score": 820},
    ):
        with pytest.raises(ValidationError):
            MockExamHistoryItem.model_validate({**domain_item, **overrides})
