"""Schemas Pydantic públicos e de entrada da study-api (RF-13, RNF-01, issue #14).

Regra de ouro (INV-10, INV-69):
- `QuestionPublic`, `ReviewQueueOut`, `MockExamPublic`, `ActiveMockExamOut` e `ProgressOut`
  NUNCA declaram `correct_keys`, `explanation`, `why_wrong` nem o marcador de questão não
  pontuada (`scored` / `unscored_question_ids`).
- Os campos proibidos saem somente após a resposta em `AnswerResult` e após a submissão em
  `MockExamResult`, onde cada questão traz `scored: bool` revelando as 15 não pontuadas.
"""

from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.domain.entities import (
    MAX_USER_NAME_LENGTH,
    MockExamFinishMode,
    MockExamKind,
    MockExamStatus,
    QuestionDifficulty,
    UserLevel,
)
from app.domain.exam_spec import DomainId, TopicId

SAO_PAULO_TZ = ZoneInfo("America/Sao_Paulo")

ESTIMATE_WARNING_TEXT = (
    "Nota estimada (escala 100-1000, cálculo linear sobre as 50 questões pontuadas). "
    "Não é nota oficial da AWS nem previsão de aprovação."
)
REPEATED_WARNING_TEXT = "estimativa menos confiável: questões repetidas"

FORBIDDEN_PUBLIC_FIELDS: frozenset[str] = frozenset(
    {
        "correct_keys",
        "explanation",
        "why_wrong",
    }
)
FORBIDDEN_UNSCORED_FIELDS: frozenset[str] = frozenset(
    {
        "scored",
        "unscored",
        "unscored_question_ids",
        "is_scored",
    }
)

DomainBand = Literal["forte", "atencao", "fraco"]
ReadinessLevel = Literal["inicial", "em_progresso", "quase_pronto"]
MockExamRefusedReason = Literal["bank_too_small", "domain_short"]


def today_sao_paulo() -> date:
    """Data atual no fuso America/Sao_Paulo (D-02, D-47, INV-03)."""
    return datetime.now(tz=SAO_PAULO_TZ).date()


def _validate_user_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("O nome do aluno não pode ser vazio ou conter apenas espaços.")
    if len(cleaned) > MAX_USER_NAME_LENGTH:
        raise ValueError(f"O nome do aluno deve ter no máximo {MAX_USER_NAME_LENGTH} caracteres.")
    return cleaned


def _validate_exam_date(value: date | None, info: ValidationInfo) -> date | None:
    if value is None:
        return None
    ctx = info.context or {}
    reference_today: date = ctx.get("today", today_sao_paulo())
    if value < reference_today:
        raise ValueError("A data da prova deve ser hoje ou uma data futura (America/Sao_Paulo).")
    return value


# --- Saúde e erros padronizados (RNF-19, RF-13, RF-31) --------------------------------


class HealthResponse(BaseModel):
    """Resposta do endpoint `GET /health` (RNF-19)."""

    status: Literal["ok", "error"]
    database: Literal["ok", "error"]


class ErrorResponse(BaseModel):
    """Mensagem de erro padronizada para 404, 409 e 422, sem detalhes internos (RF-13)."""

    detail: str


class DomainShortage(BaseModel):
    """Quantidade de questões ativas em falta num domínio para o simulado completo (RF-31)."""

    domain: DomainId
    missing: int = Field(ge=1)


class MockExamRefusedError(BaseModel):
    """Corpo do 409 quando o banco não basta para o simulado completo (RF-31, INV-71)."""

    detail: str
    reason: MockExamRefusedReason
    shortages: list[DomainShortage] = Field(default_factory=list)


# --- Usuários (RF-01, D-02, PD-21, D-47, INV-01, INV-02, INV-03) ----------------------


class UserCreate(BaseModel):
    """Entrada de `POST /users`."""

    model_config = ConfigDict(extra="forbid")

    name: str
    level: UserLevel
    exam_date: date | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str) -> str:
        return _validate_user_name(value)

    @field_validator("exam_date")
    @classmethod
    def check_exam_date(cls, value: date | None, info: ValidationInfo) -> date | None:
        return _validate_exam_date(value, info)


class UserUpdate(BaseModel):
    """Entrada de `PATCH /users/{id}`: nome, nível e data da prova alteráveis (D-47)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    level: UserLevel | None = None
    exam_date: date | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_user_name(value)

    @field_validator("exam_date")
    @classmethod
    def check_exam_date(cls, value: date | None, info: ValidationInfo) -> date | None:
        return _validate_exam_date(value, info)


class UserOut(BaseModel):
    """Perfil do aluno devolvido em `POST /users`, `GET /users/{id}` e `PATCH /users/{id}`."""

    id: str
    name: str
    level: UserLevel
    exam_date: date | None = None


# --- Catálogo de domínios e tópicos (RF-02, D-12) -------------------------------------


class TopicOut(BaseModel):
    """Tópico do exame com contagem de questões ativas."""

    id: TopicId
    domain_id: DomainId
    task_statement: str
    name_pt: str
    name_en: str
    question_count: int = Field(default=0, ge=0)


class DomainTopicsOut(BaseModel):
    """Domínio do exame com peso, contagem e lista fechada de tópicos."""

    id: DomainId
    name_pt: str
    name_en: str
    weight: int = Field(gt=0, le=100)
    question_count: int = Field(default=0, ge=0)
    topics: list[TopicOut]


class TopicsOut(BaseModel):
    """Saída de `GET /topics`."""

    exam_code: str
    exam_name: str
    domains: list[DomainTopicsOut]


# --- Questões públicas e respostas (RF-04, RF-06, RF-07, RNF-01, INV-10, INV-11) ------


class NextQuestionsRequest(BaseModel):
    """Entrada de `POST /users/{id}/questions/next`."""

    model_config = ConfigDict(extra="forbid")

    n: int = Field(default=1, ge=1, le=20)
    domain: DomainId | None = None
    topic: TopicId | None = None


class QuestionPublic(BaseModel):
    """Visão pública da questão: NUNCA contém `correct_keys`, `explanation` nem `why_wrong`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    domain: DomainId
    topic: TopicId
    difficulty: QuestionDifficulty
    text: str
    options: dict[str, str]
    multi_select: bool
    services: list[str] = Field(default_factory=list)


class AnswerRequest(BaseModel):
    """Entrada de `POST /users/{id}/answers`."""

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1)
    selected: list[str] = Field(min_length=1)

    @field_validator("selected")
    @classmethod
    def check_selected_keys(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if any(not item for item in cleaned):
            raise ValueError("As chaves selecionadas não podem ser vazias.")
        return cleaned


class AnswerResult(BaseModel):
    """Saída de `POST /users/{id}/answers`: campos proibidos liberados somente após responder."""

    correct: bool
    correct_keys: list[str]
    explanation: str
    why_wrong: dict[str, str]
    source_ref: str


# --- Fila de revisão (RF-08, INV-10) --------------------------------------------------


class ReviewQueueItem(BaseModel):
    """Item vencido da fila de revisão (sem campos proibidos)."""

    model_config = ConfigDict(extra="forbid")

    question: QuestionPublic
    box: int = Field(ge=1, le=5)
    due_at: datetime


class ReviewQueueOut(BaseModel):
    """Saída de `GET /users/{id}/review-queue`."""

    model_config = ConfigDict(extra="forbid")

    total_due: int = Field(ge=0)
    items: list[ReviewQueueItem]


# --- Simulado (RF-09, RF-10, RF-32, RN-10, D-09, D-13, D-51, INV-32, INV-55, INV-69) --


class MockExamCreate(BaseModel):
    """Entrada de `POST /users/{id}/mock-exams` (D-51)."""

    model_config = ConfigDict(extra="forbid")

    kind: MockExamKind = "full"
    domain: DomainId | None = None

    @model_validator(mode="after")
    def check_kind_and_domain(self) -> "MockExamCreate":
        if self.kind == "full" and self.domain is not None:
            raise ValueError("Simulado completo não aceita filtro de domínio.")
        if self.kind == "domain" and self.domain is None:
            raise ValueError("Simulado de domínio exige o campo `domain`.")
        return self


class MockExamPublic(BaseModel):
    """Saída de `POST /users/{id}/mock-exams`: sem campos proibidos nem marcador não pontuada."""

    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    kind: MockExamKind
    domain: DomainId | None = None
    status: MockExamStatus
    started_at: datetime
    deadline_at: datetime | None = None
    questions: list[QuestionPublic]


class MockExamSubmit(BaseModel):
    """Entrada de `POST /users/{user_id}/mock-exams/{id}/submit`."""

    model_config = ConfigDict(extra="forbid")

    answers: dict[str, list[str]] = Field(default_factory=dict)
    finish_mode: Literal["manual", "automatic"] = "manual"


class DomainResultOut(BaseModel):
    """Resultado por domínio: percentual e faixa, NUNCA nota de 100 a 1000 (D-09, INV-55)."""

    model_config = ConfigDict(extra="forbid")

    domain: DomainId
    name_pt: str
    correct: int = Field(ge=0)
    total: int = Field(ge=0)
    accuracy_pct: float = Field(ge=0.0, le=100.0)
    band: DomainBand
    low_sample_warning: bool


class MockExamQuestionFeedback(BaseModel):
    """Feedback por questão após a submissão: inclui `scored` revelando as 15 não pontuadas."""

    question_id: str
    domain: DomainId
    topic: TopicId
    selected: list[str]
    correct: bool
    scored: bool
    correct_keys: list[str]
    explanation: str
    why_wrong: dict[str, str]
    source_ref: str


class MockExamResult(BaseModel):
    """Saída de `submit` e `GET /users/{user_id}/mock-exams/{id}` (INV-32, INV-55, INV-69)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    user_id: str
    kind: MockExamKind
    domain: DomainId | None = None
    status: MockExamStatus
    finish_mode: MockExamFinishMode
    started_at: datetime
    finished_at: datetime
    score_pct: float = Field(ge=0.0, le=100.0)
    estimated_scaled_score: int | None = Field(default=None, ge=100, le=1000)
    passed: bool | None = None
    estimate_warning: str = Field(default=ESTIMATE_WARNING_TEXT, min_length=1)
    repeated_scored_count: int | None = Field(default=None, ge=0)
    repeated_warning: str | None = None
    by_domain: list[DomainResultOut]
    questions: list[MockExamQuestionFeedback]

    @model_validator(mode="after")
    def check_kind_rules(self) -> "MockExamResult":
        if not self.estimate_warning.strip():
            raise ValueError("O aviso de estimativa é obrigatório (INV-32).")
        if self.kind == "domain":
            if self.estimated_scaled_score is not None or self.passed is not None:
                raise ValueError("Simulado de domínio não possui nota estimada nem 'aprovado'.")
        elif self.estimated_scaled_score is None:
            raise ValueError("Simulado completo finalizado exige `estimated_scaled_score`.")
        return self


# --- Progresso (RF-11, RF-12, RF-28, RF-30, D-19, D-49, D-52, INV-60, INV-62) ---------


class DomainProgressOut(BaseModel):
    """Progresso agregado por domínio (somente questões pontuadas, D-52 item 2)."""

    domain: DomainId
    name_pt: str
    answered: int = Field(ge=0)
    correct: int = Field(ge=0)
    accuracy_pct: float = Field(ge=0.0, le=100.0)


class TopicProgressOut(BaseModel):
    """Progresso agregado por tópico (inclui não pontuadas) e tempo médio (RF-28)."""

    topic: TopicId
    domain: DomainId
    name_pt: str
    answered: int = Field(ge=0)
    correct: int = Field(ge=0)
    accuracy_pct: float = Field(ge=0.0, le=100.0)
    avg_response_time_seconds: float | None = Field(default=None, ge=0.0)


class WeakPointOut(BaseModel):
    """Ponto fraco (D-06, INV-52)."""

    kind: Literal["domain", "topic"]
    id: str
    name_pt: str
    answered: int = Field(ge=1)
    accuracy_pct: float = Field(ge=0.0, le=100.0)


class ReviewQueuePreviewItem(BaseModel):
    """Prévia da fila de revisão no progresso: até 5 itens, sem texto nem campos proibidos."""

    model_config = ConfigDict(extra="forbid")

    question_id: str
    domain: DomainId
    topic: TopicId
    due_at: datetime


class ActiveMockExamOut(BaseModel):
    """Resumo do simulado em andamento no progresso (sem marcador de não pontuada, INV-69)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: MockExamKind
    domain: DomainId | None = None
    started_at: datetime
    deadline_at: datetime | None = None


class MockExamHistoryItem(BaseModel):
    """Item do histórico de simulados finalizados (RF-30, INV-60)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: MockExamKind
    domain: DomainId | None = None
    finished_at: datetime
    score_pct: float = Field(ge=0.0, le=100.0)
    estimated_scaled_score: int | None = Field(default=None, ge=100, le=1000)
    estimate_warning: str | None = None
    passed: bool | None = None
    repeated_scored_count: int | None = Field(default=None, ge=0)
    repeated_warning: str | None = None
    by_domain: list[DomainResultOut]


class ProgressOut(BaseModel):
    """Saída de `GET /users/{id}/progress` (RF-11, RF-12, RF-30, D-19, D-49, D-52)."""

    model_config = ConfigDict(extra="forbid")

    user_id: str
    total_answered: int = Field(ge=0)
    overall_accuracy_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    mock_pass_rate_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    days_to_exam: int | None = None
    exam_date_passed: bool = False
    readiness: ReadinessLevel
    by_domain: list[DomainProgressOut]
    by_topic: list[TopicProgressOut]
    weak_points: list[WeakPointOut]
    weak_points_message: str | None = None
    due_reviews_count: int = Field(ge=0)
    due_reviews_preview: list[ReviewQueuePreviewItem] = Field(max_length=5)
    active_mock_exam: ActiveMockExamOut | None = None
    mock_history: list[MockExamHistoryItem] = Field(max_length=10)
    server_time: datetime
