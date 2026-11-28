"""Entidades de domínio da study-api (BC-01 Estudo, issue #13).

Usa somente a biblioteca padrão (ADR-0008, D-23, INV-41).
Nomes e termos seguem `docs/dominio/glossario.md` e `docs/dominio/agregados-e-invariantes.md`.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from app.domain.errors import ValidationError
from app.domain.exam_spec import DURATION_MINUTES, DomainId, TopicId

UserLevel = Literal["iniciante", "intermediario"]
QuestionDifficulty = Literal["easy", "medium", "hard"]
MockExamKind = Literal["full", "domain"]
MockExamStatus = Literal["in_progress", "finished", "abandoned"]
MockExamFinishMode = Literal["manual", "automatic", "abandoned"]

VALID_USER_LEVELS: frozenset[str] = frozenset({"iniciante", "intermediario"})
VALID_DIFFICULTIES: frozenset[str] = frozenset({"easy", "medium", "hard"})
VALID_MOCK_EXAM_KINDS: frozenset[str] = frozenset({"full", "domain"})
VALID_MOCK_EXAM_STATUSES: frozenset[str] = frozenset({"in_progress", "finished", "abandoned"})
VALID_FINISH_MODES: frozenset[str] = frozenset({"manual", "automatic", "abandoned"})

MAX_USER_NAME_LENGTH = 50
MIN_LEITNER_BOX = 1
MAX_LEITNER_BOX = 5


@dataclass
class User:
    """AG-01 Aluno: nome (<=50 chars), nível e data da prova (opcional), todos alteráveis."""

    id: str
    name: str
    level: UserLevel
    exam_date: date | None = None

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name or len(self.name) > MAX_USER_NAME_LENGTH:
            raise ValidationError(
                f"Nome do aluno deve ter entre 1 e {MAX_USER_NAME_LENGTH} caracteres."
            )
        if self.level not in VALID_USER_LEVELS:
            raise ValidationError(f"Nível inválido: {self.level!r}.")


@dataclass
class Question:
    """AG-02 Questão: contém os campos proibidos (existem somente no contexto Estudo)."""

    id: str
    domain: DomainId
    topic: TopicId
    difficulty: QuestionDifficulty
    text: str
    options: dict[str, str]
    correct_keys: tuple[str, ...]
    multi_select: bool
    explanation: str
    why_wrong: dict[str, str]
    services: tuple[str, ...]
    source_ref: str
    is_active: bool = True

    def __post_init__(self) -> None:
        if self.difficulty not in VALID_DIFFICULTIES:
            raise ValidationError(f"Dificuldade inválida: {self.difficulty!r}.")
        if not self.correct_keys:
            raise ValidationError("Questão deve ter ao menos uma alternativa correta.")


@dataclass(frozen=True)
class Attempt:
    """AG-03 Tentativa: histórico imutável de resposta do aluno (INV-16).

    `scored` separa tentativas pontuadas das 15 não pontuadas do simulado completo (RN-10).
    `response_time_seconds` existe somente no estudo avulso (`answered_at - served_at`, INV-66).
    """

    id: str
    user_id: str
    question_id: str
    selected: tuple[str, ...]
    correct: bool
    answered_at: datetime
    mock_exam_id: str | None = None
    scored: bool = True
    response_time_seconds: float | None = None

    def __post_init__(self) -> None:
        if self.mock_exam_id is not None and self.response_time_seconds is not None:
            raise ValidationError("Tentativa de simulado não tem tempo por questão (INV-66).")
        if self.response_time_seconds is not None and self.response_time_seconds < 0:
            raise ValidationError("Tempo por questão não pode ser negativo.")


@dataclass
class ReviewState:
    """AG-04 Estado de revisão (Leitner): único por (aluno, questão) (INV-20, INV-22)."""

    user_id: str
    question_id: str
    box: int
    due_at: datetime

    def __post_init__(self) -> None:
        if not (MIN_LEITNER_BOX <= self.box <= MAX_LEITNER_BOX):
            raise ValidationError(
                f"Caixa de Leitner deve estar entre {MIN_LEITNER_BOX} e {MAX_LEITNER_BOX}."
            )


@dataclass(frozen=True)
class MockExamItem:
    """Item de simulado com posição fixa e marcador imutável `scored` (RN-10, INV-68)."""

    position: int
    question_id: str
    scored: bool = True

    def __post_init__(self) -> None:
        if self.position < 1:
            raise ValidationError("Posição do item do simulado deve ser >= 1.")


@dataclass
class MockExam:
    """AG-05 Simulado: completo (65 = 50 + 15, prazo 90 min) ou de domínio (sem prazo)."""

    id: str
    user_id: str
    kind: MockExamKind
    items: tuple[MockExamItem, ...]
    started_at: datetime
    domain: DomainId | None = None
    status: MockExamStatus = "in_progress"
    deadline_at: datetime | None = None
    finish_mode: MockExamFinishMode | None = None
    finished_at: datetime | None = None
    score_pct: float | None = None
    estimated_scaled_score: int | None = None
    repeated_scored_count: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in VALID_MOCK_EXAM_KINDS:
            raise ValidationError(f"Tipo de simulado inválido: {self.kind!r}.")
        if self.status not in VALID_MOCK_EXAM_STATUSES:
            raise ValidationError(f"Estado de simulado inválido: {self.status!r}.")
        if self.finish_mode is not None and self.finish_mode not in VALID_FINISH_MODES:
            raise ValidationError(f"Modo de término inválido: {self.finish_mode!r}.")

        if self.kind == "full":
            if self.domain is not None:
                raise ValidationError("Simulado completo não possui filtro de domínio.")
            expected_deadline = self.started_at + timedelta(minutes=DURATION_MINUTES)
            if self.deadline_at is None:
                self.deadline_at = expected_deadline
            elif self.deadline_at != expected_deadline:
                raise ValidationError(
                    "Prazo do simulado completo deve ser started_at + DURATION_MINUTES (INV-53)."
                )
        else:
            if self.domain is None:
                raise ValidationError("Simulado de domínio exige `domain`.")
            if self.deadline_at is not None:
                raise ValidationError("Simulado de domínio não possui prazo (INV-53).")
            if any(not item.scored for item in self.items):
                raise ValidationError(
                    "Simulado de domínio não tem questões não pontuadas (INV-67)."
                )

        question_ids = [item.question_id for item in self.items]
        if len(question_ids) != len(set(question_ids)):
            raise ValidationError("Questões de um simulado devem ser distintas (INV-26).")

    @property
    def question_ids(self) -> tuple[str, ...]:
        """Ids das questões na ordem de exibição (`position`)."""
        return tuple(item.question_id for item in sorted(self.items, key=lambda i: i.position))

    @property
    def scored_question_ids(self) -> tuple[str, ...]:
        """Ids das questões pontuadas."""
        return tuple(
            item.question_id for item in sorted(self.items, key=lambda i: i.position) if item.scored
        )

    @property
    def unscored_question_ids(self) -> tuple[str, ...]:
        """Ids das questões não pontuadas (somente no Estudo antes da submissão, INV-69)."""
        return tuple(
            item.question_id
            for item in sorted(self.items, key=lambda i: i.position)
            if not item.scored
        )

    @property
    def duration_seconds(self) -> float | None:
        """Duração total do simulado finalizado (`finished_at - started_at`, INV-66)."""
        if self.finished_at is None:
            return None
        return (self.finished_at - self.started_at).total_seconds()


@dataclass
class ServedQuestion:
    """Registro de questão servida no estudo avulso (D-26, INV-63, INV-66).

    Criado ou renovado por `next_questions`; fechado em `submit_answer`.
    Não possui expiração; fornece `served_at` para o tempo por questão.
    """

    user_id: str
    question_id: str
    served_at: datetime
    answered_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.answered_at is not None and self.answered_at < self.served_at:
            raise ValidationError("answered_at não pode ser anterior a served_at.")

    @property
    def is_open(self) -> bool:
        """Indica se a questão servida ainda aguarda resposta do aluno."""
        return self.answered_at is None

    @property
    def response_time_seconds(self) -> float | None:
        """Tempo levado pelo aluno no estudo avulso (`answered_at - served_at`, INV-66)."""
        if self.answered_at is None:
            return None
        return (self.answered_at - self.served_at).total_seconds()
