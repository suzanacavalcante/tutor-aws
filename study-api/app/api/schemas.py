"""Schemas Pydantic públicos e de entrada da study-api (RF-13, RNF-01, issue #14).

Regra de ouro (INV-10, INV-69):
- `QuestionPublic`, `ReviewQueueOut`, `MockExamPublic`, `ActiveMockExamOut` e `ProgressOut`
  NUNCA declaram `correct_keys`, `explanation`, `why_wrong` nem o marcador de questão não
  pontuada (`scored` / `unscored_question_ids`).
- Os campos proibidos saem somente após a resposta em `AnswerResult` e após a submissão em
  `MockExamResult`, onde cada questão traz `scored: bool` revelando as 15 não pontuadas.
"""

import re
from datetime import date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.domain.entities import (
    MAX_USER_NAME_LENGTH,
    MockExamFinishMode,
    MockExamKind,
    MockExamStatus,
    QuestionDifficulty,
    ReportCategory,
    UserLevel,
    has_control_characters,
)
from app.domain.exam_spec import TOTAL_QUESTIONS, UNSCORED_QUESTIONS, DomainId, TopicId
from app.domain.rules import REPEATED_SCORED_THRESHOLD, REPEATED_WARNING_MESSAGE

ESTIMATE_WARNING_TEXT = (
    "Nota estimada (escala 100-1000, cálculo linear sobre as 50 questões pontuadas). "
    "Não é nota oficial da AWS nem previsão de aprovação."
)
#: Aviso do simulado de domínio: não há nota estimada nem "aprovado" (D-51, D-56).
DOMAIN_ESTIMATE_WARNING_TEXT = (
    "Percentual de acerto do simulado de domínio; não é nota estimada nem previsão de aprovação."
)
#: Rótulo e limiar de questões repetidas (RF-32, INV-73, D-59): fonte única no domínio.
REPEATED_WARNING_TEXT = REPEATED_WARNING_MESSAGE
REPEATED_WARNING_THRESHOLD = REPEATED_SCORED_THRESHOLD

#: Chave de alternativa: uma letra maiúscula (o banco usa A-D ou A-E). O teto de chaves
#: selecionadas é o alfabeto; `grade` ainda recusa chave fora das opções da questão.
OPTION_KEY_PATTERN = re.compile(r"[A-Z]")
MAX_SELECTED_KEYS = 26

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


def _validate_user_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("O nome do aluno não pode ser vazio ou conter apenas espaços.")
    if len(cleaned) > MAX_USER_NAME_LENGTH:
        raise ValueError(f"O nome do aluno deve ter no máximo {MAX_USER_NAME_LENGTH} caracteres.")
    if has_control_characters(cleaned):
        raise ValueError("O nome do aluno não pode conter caracteres de controle.")
    return cleaned


def _validate_option_keys(value: list[str], *, allow_empty: bool) -> list[str]:
    if not value and not allow_empty:
        raise ValueError("Selecione ao menos uma alternativa.")
    cleaned = [item.strip() for item in value]
    if any(not OPTION_KEY_PATTERN.fullmatch(item) for item in cleaned):
        raise ValueError("Cada alternativa deve ser uma única letra maiúscula (A-Z).")
    if len(set(cleaned)) != len(cleaned):
        raise ValueError("A mesma alternativa não pode ser selecionada mais de uma vez.")
    return cleaned


def estimate_warning_for(kind: MockExamKind) -> str:
    """Aviso obrigatório do resultado conforme o tipo de simulado (FN-08, INV-32, D-51)."""
    return ESTIMATE_WARNING_TEXT if kind == "full" else DOMAIN_ESTIMATE_WARNING_TEXT


def _check_repeated_contract(kind: MockExamKind, count: int | None, warning: str | None) -> None:
    """RF-32, INV-73, D-59: contagem só no completo e rótulo se e só se atingir o limiar."""
    if kind == "domain":
        if count is not None or warning is not None:
            raise ValueError("Simulado de domínio não tem contagem nem rótulo de repetidas.")
        return
    if count is None:
        raise ValueError("Simulado completo exige `repeated_scored_count` (RF-32).")
    expected = REPEATED_WARNING_TEXT if count >= REPEATED_WARNING_THRESHOLD else None
    if warning != expected:
        raise ValueError(
            "`repeated_warning` deve ser o rótulo de repetidas somente a partir de "
            f"{REPEATED_WARNING_THRESHOLD} questões repetidas (D-59)."
        )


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


class UserUpdate(BaseModel):
    """Entrada de `PATCH /users/{id}`: nome, nível e data da prova alteráveis (D-47)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    level: UserLevel | None = None
    exam_date: date | None = None

    # Omitir o campo mantém o valor; `null` explícito só vale para `exam_date` (remove a data).
    # O padrão `None` não passa por validador, então isto só pega o `null` enviado.
    @field_validator("name", "level", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: object, info: ValidationInfo) -> object:
        if value is None:
            raise ValueError(f"O campo `{info.field_name}` não aceita null; omita-o para manter.")
        return value

    @field_validator("name")
    @classmethod
    def check_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_user_name(value)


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

    # StrictInt: `true`, `1.5` e `"3"` não são coagidos para inteiro (viram 422).
    n: StrictInt = Field(default=1, ge=1, le=20)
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
    selected: list[str] = Field(min_length=1, max_length=MAX_SELECTED_KEYS)

    @field_validator("selected")
    @classmethod
    def check_selected_keys(cls, value: list[str]) -> list[str]:
        return _validate_option_keys(value, allow_empty=False)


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

    # Questão omitida ou com lista vazia fica em branco e conta como errada (D-03, RF-10).
    # Como objeto JSON, `answers` não repete `question_id`; o teto é o tamanho do completo.
    answers: dict[str, list[str]] = Field(default_factory=dict, max_length=TOTAL_QUESTIONS)
    finish_mode: Literal["manual", "automatic"] = "manual"

    @field_validator("answers")
    @classmethod
    def check_answers(cls, value: dict[str, list[str]]) -> dict[str, list[str]]:
        cleaned: dict[str, list[str]] = {}
        for question_id, selected in value.items():
            key = question_id.strip()
            if not key:
                raise ValueError("O `question_id` das respostas não pode ser vazio.")
            if key in cleaned:
                raise ValueError("O mesmo `question_id` aparece mais de uma vez nas respostas.")
            cleaned[key] = _validate_option_keys(selected, allow_empty=True)
        return cleaned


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
    estimate_warning: str
    repeated_scored_count: int | None = Field(default=None, ge=0)
    repeated_warning: str | None = None
    by_domain: list[DomainResultOut]
    questions: list[MockExamQuestionFeedback]

    @model_validator(mode="before")
    @classmethod
    def default_estimate_warning(cls, data: object) -> object:
        # Sem aviso informado, usa o do tipo; informado, o validador abaixo exige o texto exato.
        if isinstance(data, dict) and data.get("estimate_warning") is None:
            kind = data.get("kind", "full")
            if kind in ("full", "domain"):
                return {**data, "estimate_warning": estimate_warning_for(kind)}
        return data

    @model_validator(mode="after")
    def check_kind_rules(self) -> "MockExamResult":
        if self.estimate_warning != estimate_warning_for(self.kind):
            raise ValueError("O aviso de estimativa deve ser o texto do tipo de simulado (INV-32).")
        unscored = sum(1 for q in self.questions if not q.scored)
        if self.kind == "domain":
            if self.estimated_scaled_score is not None or self.passed is not None:
                raise ValueError("Simulado de domínio não possui nota estimada nem 'aprovado'.")
            if unscored:
                raise ValueError("Simulado de domínio não tem questões não pontuadas (INV-69).")
        else:
            if self.estimated_scaled_score is None:
                raise ValueError("Simulado completo finalizado exige `estimated_scaled_score`.")
            if self.passed is None:
                raise ValueError("Simulado completo finalizado exige `passed`.")
            if unscored != UNSCORED_QUESTIONS:
                raise ValueError(
                    f"Simulado completo revela exatamente {UNSCORED_QUESTIONS} não pontuadas "
                    "(INV-69)."
                )
        _check_repeated_contract(self.kind, self.repeated_scored_count, self.repeated_warning)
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

    @model_validator(mode="after")
    def check_kind_rules(self) -> "MockExamHistoryItem":
        if self.kind == "domain":
            if self.estimated_scaled_score is not None or self.passed is not None:
                raise ValueError("Simulado de domínio não possui nota estimada nem 'aprovado'.")
            if self.estimate_warning not in (None, DOMAIN_ESTIMATE_WARNING_TEXT):
                raise ValueError("Simulado de domínio não usa o aviso de nota estimada (D-56).")
        elif (
            self.estimated_scaled_score is not None
            and self.estimate_warning != ESTIMATE_WARNING_TEXT
        ):
            raise ValueError("Nota estimada no histórico exige o aviso de estimativa (FN-08).")
        _check_repeated_contract(self.kind, self.repeated_scored_count, self.repeated_warning)
        return self


class StudyPlanItemOut(BaseModel):
    """Um tópico do cronograma (RF-37). Estado e motivo são rótulos fechados; sem gabarito."""

    topic: TopicId
    domain: DomainId
    name_pt: str
    status: Literal["a_estudar", "revisar", "visto"]
    reason: Literal["novo", "pouca_pratica", "acuracia_baixa", "revisao_vencida", "dominado"]
    answered: int = Field(ge=0)
    accuracy_pct: float = Field(ge=0.0, le=100.0)


class StudyPlanPeriodOut(BaseModel):
    kind: Literal["dia", "semana"]
    index: int = Field(ge=1)
    items: list[StudyPlanItemOut]


class StudyPlanSummaryOut(BaseModel):
    total: int = Field(ge=0)
    seen: int = Field(ge=0)
    to_review: int = Field(ge=0)
    to_study: int = Field(ge=0)
    unscheduled: int = Field(ge=0)


class StudyPlanOut(BaseModel):
    """Cronograma de estudo calculado pelo progresso (RF-37, ADR-0018), sem LLM."""

    mode: Literal["sem_data", "prova_passada", "diario", "semanal"]
    days_to_exam: int | None = None
    horizon_weeks: int | None = None
    summary: StudyPlanSummaryOut
    periods: list[StudyPlanPeriodOut]
    unscheduled: list[StudyPlanItemOut]
    covered: list[StudyPlanItemOut]
    notice: str | None = None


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
    study_plan: StudyPlanOut


class QuestionReportIn(BaseModel):
    """Entrada de `POST /users/{id}/question-reports` (RF-35, D-61, AM-36: sem texto livre)."""

    model_config = ConfigDict(extra="forbid")

    question_id: str = Field(min_length=1, max_length=64)
    category: ReportCategory

    @field_validator("question_id")
    @classmethod
    def _clean_question_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or has_control_characters(cleaned):
            raise ValueError("Identificador de questão inválido.")
        return cleaned


class QuestionReportOut(BaseModel):
    """Saída de `POST /users/{id}/question-reports`: somente confirmação, sem gabarito (INV-75)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    question_id: str
    category: ReportCategory
    reported_at: datetime
    message: str
