"""Modelos e regras puras da memória curta, guardas A1 e rascunho de simulado (ADR-0003/13/14).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from math import ceil
from typing import Literal

ChatRole = Literal["human", "ai"]
MockExamKind = Literal["full", "domain"]
ThreadOwnershipStatus = Literal["ok", "bound", "mismatch", "unowned", "unavailable"]

#: Aviso ao aluno quando o Redis está fora e a prática de questões/simulados é bloqueada (DS-03).
REDIS_UNAVAILABLE_PRACTICE_NOTICE = (
    "O histórico recente e o registro de respostas estão temporariamente indisponíveis. "
    "Você pode continuar tirando dúvidas e consultando seu progresso normalmente."
)
REDIS_UNAVAILABLE_MOCK_NOTICE = (
    "Não foi possível recuperar o rascunho do simulado no momento; o envio do simulado "
    "está temporariamente indisponível."
)

#: ADR-0014 (D-48): completo = prazo + 15 min; domínio = 7 dias.
FULL_DRAFT_GRACE_SECONDS = 900
#: Maior TTL que um rascunho completo alcança: 90 min de prova mais a folga.
MAX_FULL_DRAFT_TTL_SECONDS = 90 * 60 + FULL_DRAFT_GRACE_SECONDS
DEFAULT_DOMAIN_DRAFT_TTL_SECONDS = 604_800
#: P-04 / RNF-04: teto da mensagem do aluno.
DEFAULT_MAX_MESSAGE_CHARS = 2_000
#: Premissa da #29: a resposta do Tutor (enunciado, alternativas, explicação) não é entrada do
#: usuário e passa de 2000 com frequência; cortá-la quebraria o contexto do turno seguinte.
DEFAULT_MAX_AI_MESSAGE_CHARS = 4_000


@dataclass(frozen=True)
class ChatMessage:
    """Mensagem serializável da memória curta (somente papel humano/IA e texto limitado)."""

    role: ChatRole
    content: str
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.role not in ("human", "ai"):
            raise ValueError(f"Papel de mensagem inválido: {self.role!r}. Use 'human' ou 'ai'.")


@dataclass(frozen=True)
class ConversationState:
    """Estado operacional da conversa usado pela guarda A1 (ADR-0013, D-27)."""

    #: Só a questão avulsa: é a única que `submit_answer` pode responder.
    pending_question_id: str | None = None
    active_mock_exam_id: str | None = None
    pending_multi_select: bool | None = None
    #: Questão do simulado mostrada ao aluno; separada da avulsa para uma não receber a da outra.
    mock_question_id: str | None = None
    #: O aluno acabou de ser avisado das questões em branco (D-03); vale só no turno seguinte.
    mock_submit_confirmation_pending: bool = False


@dataclass(frozen=True)
class MockQuestion:
    """Visão pública de uma questão do simulado, guardada para o código reapresentá-la."""

    question_id: str
    text: str
    options: tuple[tuple[str, str], ...] = ()
    multi_select: bool = False


@dataclass(frozen=True)
class MockExamDraft:
    """Rascunho de respostas parciais do simulado no Redis (ADR-0014, D-48, INV-59).

    A chave de armazenamento inclui `(user_id, mock_exam_id)` para que a mesma `question_id`
    em um simulado completo e em um de domínio abertos simultaneamente guarde respostas isoladas.
    """

    user_id: str
    mock_exam_id: str
    kind: MockExamKind
    answers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    deadline_at: datetime | None = None
    questions: tuple[MockQuestion, ...] = ()

    def __post_init__(self) -> None:
        if self.deadline_at is not None and self.deadline_at.utcoffset() is None:
            raise ValueError("deadline_at do rascunho deve ter fuso horário (RNF-15).")
        if self.kind == "full" and self.deadline_at is None:
            raise ValueError("deadline_at é obrigatório no simulado completo (ADR-0014).")
        if not self.user_id.strip():
            raise ValueError("user_id do rascunho é obrigatório.")
        if not self.mock_exam_id.strip():
            raise ValueError("mock_exam_id do rascunho é obrigatório.")
        if self.kind not in ("full", "domain"):
            raise ValueError(f"Tipo de simulado inválido no rascunho: {self.kind!r}.")

    def with_answer(self, question_id: str, selected: Sequence[str]) -> MockExamDraft:
        """Retorna novo rascunho imutável com a resposta atualizada para `question_id`."""
        updated = dict(self.answers)
        updated[question_id] = tuple(selected)
        return replace(self, answers=updated)


@dataclass(frozen=True)
class MemoryLoadResult:
    """Resultado explícito de leitura da memória curta (fail-closed DS-03, nunca exceção solta)."""

    available: bool
    messages: tuple[ChatMessage, ...] = ()
    state: ConversationState = field(default_factory=ConversationState)
    notice: str | None = None


def sanitize_message_content(
    content: str,
    *,
    max_chars: int = DEFAULT_MAX_MESSAGE_CHARS,
) -> str | None:
    """Limpa espaços e limita tamanho para evitar crescimento ilimitado; retorna None se vazia."""
    cleaned = content.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_chars:
        return cleaned[:max_chars]
    return cleaned


def trim_messages(
    messages: Sequence[ChatMessage],
    *,
    window: int,
    max_chars: int = DEFAULT_MAX_MESSAGE_CHARS,
    max_ai_chars: int = DEFAULT_MAX_AI_MESSAGE_CHARS,
) -> tuple[ChatMessage, ...]:
    """Filtra mensagens vazias, trunca conteúdo técnico excessivo e mantém as últimas `window`."""
    if window < 1:
        raise ValueError("Janela da memória curta deve ser >= 1.")
    cleaned: list[ChatMessage] = []
    for msg in messages:
        limit = max_ai_chars if msg.role == "ai" else max_chars
        text = sanitize_message_content(msg.content, max_chars=limit)
        if text is None:
            continue
        cleaned.append(ChatMessage(role=msg.role, content=text, created_at=msg.created_at))
    return tuple(cleaned[-window:])


def calculate_draft_ttl_seconds(
    kind: MockExamKind,
    *,
    now: datetime,
    deadline_at: datetime | None = None,
    domain_ttl_seconds: int = DEFAULT_DOMAIN_DRAFT_TTL_SECONDS,
) -> int:
    """TTL do rascunho (ADR-0014, D-48); `<= 0` indica completo já fora do prazo com folga."""
    if kind == "domain":
        return domain_ttl_seconds
    if kind == "full" and deadline_at is not None:
        expires_at = deadline_at + timedelta(seconds=FULL_DRAFT_GRACE_SECONDS)
        return ceil((expires_at - now).total_seconds())
    raise ValueError(f"Simulado sem TTL calculável: kind={kind!r}.")


def state_ttl_seconds(
    state: ConversationState, *, short_ttl_seconds: int, domain_ttl_seconds: int
) -> int:
    """Com simulado ativo, o estado não pode expirar antes do rascunho (senão a A1 o esconde)."""
    if not state.active_mock_exam_id:
        return short_ttl_seconds
    return max(short_ttl_seconds, domain_ttl_seconds, MAX_FULL_DRAFT_TTL_SECONDS)


def allowed_tools_for_state(
    *,
    has_user_id: bool,
    redis_available: bool,
    state: ConversationState,
) -> tuple[str, ...]:
    """Calcula a lista de tools permitidas pela guarda A1 + ADR-0017 + política DS-03.

    - Sem `user_id`: apenas `create_user` e `list_topics` (D-01, ADR-0013).
    - Com `user_id` e Redis disponível:
      - leitura/perfil sempre expostos: `update_user`, `get_user_profile`, `list_topics`,
        `get_review_queue`, `get_progress`, `start_mock_exam`, `report_question` (ADR-0017).
      - `next_questions` disponível com Redis ativo.
      - `submit_answer` somente se `state.pending_question_id` existir (A1).
      - `submit_mock_exam` somente se `state.active_mock_exam_id` existir (A1).
    - Com `user_id` e Redis FORA (`redis_available=False`, DS-03 / D-27 / D-48):
      - `next_questions`, `submit_answer` e `submit_mock_exam` SAEM da lista (fail-closed);
      - conversa, leitura e perfil continuam normalmente.
    """
    if not has_user_id:
        return ("create_user", "list_topics")

    tools: list[str] = [
        "update_user",
        "get_user_profile",
        "list_topics",
        "get_review_queue",
        "get_progress",
        "start_mock_exam",
        "report_question",
    ]
    if not redis_available:
        return tuple(tools)

    tools.append("next_questions")
    if state.pending_question_id:
        tools.append("submit_answer")
    if state.active_mock_exam_id:
        tools.append("submit_mock_exam")
    return tuple(tools)
