"""Modelos e regras puras da memória curta, guardas A1 e rascunho de simulado (ADR-0003/13/14).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

ChatRole = Literal["human", "ai"]
MockExamKind = Literal["full", "domain"]
ThreadOwnershipStatus = Literal["ok", "bound", "mismatch", "unavailable"]

#: Aviso ao aluno quando o Redis está fora e a prática de questões/simulados é bloqueada (DS-03).
REDIS_UNAVAILABLE_PRACTICE_NOTICE = (
    "O histórico recente e o registro de respostas estão temporariamente indisponíveis. "
    "Você pode continuar tirando dúvidas e consultando seu progresso normalmente."
)
REDIS_UNAVAILABLE_MOCK_NOTICE = (
    "Não foi possível recuperar o rascunho do simulado no momento; o envio do simulado "
    "está temporariamente indisponível."
)

#: Padrões do ADR-0014 (D-48): completo = prazo (90 min) + 15 min; domínio = 7 dias.
DEFAULT_FULL_DRAFT_TTL_SECONDS = 6_300
DEFAULT_DOMAIN_DRAFT_TTL_SECONDS = 604_800
DEFAULT_MAX_MESSAGE_CHARS = 4_000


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

    pending_question_id: str | None = None
    active_mock_exam_id: str | None = None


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

    def __post_init__(self) -> None:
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
        return MockExamDraft(
            user_id=self.user_id,
            mock_exam_id=self.mock_exam_id,
            kind=self.kind,
            answers=updated,
            deadline_at=self.deadline_at,
        )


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
) -> tuple[ChatMessage, ...]:
    """Filtra mensagens vazias, trunca conteúdo técnico excessivo e mantém as últimas `window`."""
    if window < 1:
        raise ValueError("Janela da memória curta deve ser >= 1.")
    cleaned: list[ChatMessage] = []
    for msg in messages:
        text = sanitize_message_content(msg.content, max_chars=max_chars)
        if text is None:
            continue
        cleaned.append(ChatMessage(role=msg.role, content=text, created_at=msg.created_at))
    return tuple(cleaned[-window:])


def calculate_draft_ttl_seconds(
    kind: MockExamKind,
    *,
    full_ttl_seconds: int = DEFAULT_FULL_DRAFT_TTL_SECONDS,
    domain_ttl_seconds: int = DEFAULT_DOMAIN_DRAFT_TTL_SECONDS,
) -> int:
    """Retorna o TTL próprio do rascunho conforme o tipo de simulado (ADR-0014, D-48)."""
    if kind == "full":
        return full_ttl_seconds
    if kind == "domain":
        return domain_ttl_seconds
    raise ValueError(f"Tipo de simulado inválido: {kind!r}.")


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
