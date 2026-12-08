"""Regras puras das guardas de ação (A1, A2, S2), parser conservador e envio de simulado.

Implementa ADR-0013, ADR-0014, ADR-0017 e RFC-0001 usando apenas biblioteca padrão (D-38).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.memory import (
    REDIS_UNAVAILABLE_MOCK_NOTICE,
    ConversationState,
    MockExamDraft,
    allowed_tools_for_state,
)
from app.domain.observability import GuardReason, S2Reason

#: Tools que não recebem `user_id` do sistema.
_TOOLS_WITHOUT_USER_ID = frozenset({"create_user", "list_topics"})

_VALID_LETTERS = frozenset({"A", "B", "C", "D", "E"})

# Formatos explícitos aceitos pelo parser conservador (A2, ADR-0013):
# 1) Mensagem composta só por letras/separadores: "A", "(B)", "C.", "A e C", "A, C"
_STANDALONE_CHOICES_RE = re.compile(
    r"^\s*\(?\s*([a-e])\s*\)?[\.\)!]?"
    r"(?:\s*(?:,|/|;|\+|\be\b|\band\b)\s*\(?\s*([a-e])\s*\)?[\.\)!]?)*\s*$",
    re.IGNORECASE,
)

# 2) Frase explícita de resposta: "letra B", "alternativa C", "minha resposta é letra B",
#    "escolho A e D", "vou de B", "marco A", "fico com C", "opção A", "é a B".
_EXPLICIT_PREFIX_RE = re.compile(
    r"(?:^|[\s,.;:!-])"
    r"(?:letra|alternativa|alternativas|opcao|opcoes|resposta|respostas|"
    r"escolho|marco|marcar|vou\s+de|fico\s+com|acho\s+que\s+e|e\s+a)"
    r"(?:\s+(?:e|sao|eh|:|=|-))*"
    r"(?:\s+(?:a|as|o|os)(?=\s+(?:letra|letras|alternativa|alternativas|opcao|opcoes)))?"
    r"(?:\s+(?:letra|letras|alternativa|alternativas|opcao|opcoes))?"
    r"\s*"
    r"(\(?[a-e]\)?(?:\s*(?:,|/|;|\+|\s+e\s+|\s+and\s+)\s*\(?[a-e]\)?)*)"
    r"(?=$|[\s,.;:!?)-])",
    re.IGNORECASE,
)

_CHOICE_SPLIT_RE = re.compile(r"(?:\s*[,/;+]\s*|\s+e\s+|\s+and\s+)", re.IGNORECASE)

# Perguntas ou pedidos de explicação não devem ser confundidos com resposta do aluno.
_QUESTION_INTENT_RE = re.compile(
    r"\?|\b(?:qual|quais|por\s*que|porque|diferenca|explica|explicar|dica|ajuda|duvida)\b",
    re.IGNORECASE,
)

# Heurística S2 (modo log_only, ADR-0013): afirmação de gabarito antes da correção.
_S2_LEAK_RE = re.compile(
    r"(?:"
    r"\b(?:a\s+)?(?:resposta|alternativa|opcao|letra)\s+(?:correta|certa)\s+(?:e|eh|seria)\s+"
    r"(?:a\s+)?(?:letra\s+|alternativa\s+|opcao\s+)?\(?[a-e]\)?\b"
    r"|\b(?:o\s+)?gabarito\s*(?:e|eh|:)\s*(?:a\s+)?(?:letra\s+)?\(?[a-e]\)?\b"
    r"|\bcorrect_?keys\b"
    r")",
    re.IGNORECASE,
)


def _normalize_ascii_lower(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return without_accents.lower()


def _extract_letters_from_group(group_text: str) -> list[str]:
    """Separa alternativas por conectores (`e`, `,`, `/`, `;`, `+`) sem confundir `e` com `E`."""
    letters: list[str] = []
    for raw_part in _CHOICE_SPLIT_RE.split(group_text.strip()):
        cleaned = raw_part.strip("() .!").upper()
        if cleaned in _VALID_LETTERS and cleaned not in letters:
            letters.append(cleaned)
    return letters


def parse_explicit_choices(message: str) -> tuple[str, ...] | None:
    """Extrai alternativas explícitas (`A`–`E`) da última mensagem do aluno (parser conservador).

    Retorna `None` em caso de ambiguidade, texto livre sem letra explícita ou pergunta.
    """
    if not message or not message.strip():
        return None

    normalized = _normalize_ascii_lower(message).strip()

    if _STANDALONE_CHOICES_RE.match(normalized):
        letters = sorted(set(_extract_letters_from_group(normalized)))
        return tuple(letters) if letters else None

    if _QUESTION_INTENT_RE.search(normalized):
        return None

    found: list[str] = []
    for match in _EXPLICIT_PREFIX_RE.finditer(normalized):
        for letter in _extract_letters_from_group(match.group(1)):
            if letter not in found:
                found.append(letter)

    if not found:
        return None
    return tuple(sorted(found))


def detect_s2_answer_leak(
    reply_text: str,
    *,
    has_pending_question: bool,
) -> S2Reason | None:
    """Detector S2 em modo de registro (`log_only`, ADR-0013). Nunca bloqueia a resposta."""
    if not has_pending_question or not reply_text:
        return None
    normalized = _normalize_ascii_lower(reply_text)
    if _S2_LEAK_RE.search(normalized):
        return S2Reason.ANSWER_KEY_ASSERTED
    return None


@dataclass(frozen=True)
class GuardDecision:
    """Resultado determinístico da avaliação do nó de guarda sobre uma chamada de tool."""

    allowed: bool
    tool_name: str
    sanitized_args: dict[str, Any]
    block_reason: GuardReason | None = None
    block_message: str | None = None
    question_id: str | None = None
    emit_guard_event: bool = False


def _normalize_selected(raw: Any) -> tuple[str, ...] | None:
    if isinstance(raw, str):
        items = [raw]
    elif isinstance(raw, Sequence) and not isinstance(raw, (bytes, bytearray)):
        items = list(raw)
    else:
        return None
    letters: list[str] = []
    for item in items:
        if not isinstance(item, str):
            return None
        cleaned = item.strip().upper()
        if cleaned not in _VALID_LETTERS:
            return None
        if cleaned not in letters:
            letters.append(cleaned)
    return tuple(sorted(letters)) if letters else None


def evaluate_tool_call(
    *,
    tool_name: str,
    raw_args: Mapping[str, Any],
    session_user_id: str | None,
    state: ConversationState,
    redis_available: bool,
    last_user_message: str,
    submitted_question_ids: frozenset[str] = frozenset(),
    mock_draft: MockExamDraft | None = None,
    mock_draft_available: bool = True,
) -> GuardDecision:
    """Avalia e higieniza uma chamada de tool no único ponto de guarda (ADR-0013, ADR-0014)."""
    args = dict(raw_args)

    # 1) Guarda A1 (exposição por estado + fail-closed DS-03)
    allowed_names = allowed_tools_for_state(
        has_user_id=bool(session_user_id),
        redis_available=redis_available,
        state=state,
    )
    if tool_name not in allowed_names:
        reason = (
            GuardReason.QUESTION_NOT_PENDING
            if tool_name == "submit_answer"
            else GuardReason.USER_NOT_FROM_SESSION
            if not session_user_id and tool_name != "create_user"
            else None
        )
        return GuardDecision(
            allowed=False,
            tool_name=tool_name,
            sanitized_args={},
            block_reason=reason,
            block_message=(
                f"A ferramenta '{tool_name}' não está disponível no estado atual da conversa."
            ),
            question_id=state.pending_question_id,
            emit_guard_event=(tool_name == "submit_answer" and reason is not None),
        )

    # 2) Sobrescrita do user_id em um único ponto (RNF-05, AM-06)
    if tool_name not in _TOOLS_WITHOUT_USER_ID:
        if not session_user_id:
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_reason=GuardReason.USER_NOT_FROM_SESSION,
                block_message="Não há aluno autenticado na sessão para executar esta ação.",
                emit_guard_event=(tool_name == "submit_answer"),
            )
        args["user_id"] = session_user_id

    # 3) Uma questão pendente por vez no chat (ADR-0013)
    if tool_name == "next_questions":
        args["n"] = 1
        return GuardDecision(allowed=True, tool_name=tool_name, sanitized_args=args)

    # 4) Guarda A2 para submit_answer (4 testes, ADR-0013)
    if tool_name == "submit_answer":
        pending_qid = state.pending_question_id
        requested_qid = args.get("question_id")
        if not pending_qid or (
            isinstance(requested_qid, str)
            and requested_qid.strip()
            and requested_qid.strip() != pending_qid
        ):
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_reason=GuardReason.QUESTION_NOT_PENDING,
                block_message=(
                    "A chamada de submit_answer foi bloqueada porque a questão informada "
                    "não corresponde à questão pendente atual."
                ),
                question_id=pending_qid,
                emit_guard_event=True,
            )

        if pending_qid in submitted_question_ids:
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_reason=GuardReason.REPEATED_CALL,
                block_message=(
                    "A resposta para esta questão já foi registrada neste turno; "
                    "não repita a chamada."
                ),
                question_id=pending_qid,
                emit_guard_event=True,
            )

        explicit_choices = parse_explicit_choices(last_user_message)
        selected = _normalize_selected(args.get("selected"))
        if (
            explicit_choices is None
            or selected is None
            or not set(selected).issubset(set(explicit_choices))
        ):
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_reason=GuardReason.CHOICE_NOT_IN_LAST_MESSAGE,
                block_message=(
                    "A chamada de submit_answer foi bloqueada porque a alternativa não aparece "
                    "de forma explícita na última mensagem do aluno. Peça confirmação clara "
                    "(ex.: 'letra B' ou 'alternativa A e C')."
                ),
                question_id=pending_qid,
                emit_guard_event=True,
            )

        args["question_id"] = pending_qid
        args["selected"] = list(selected)
        return GuardDecision(
            allowed=True,
            tool_name=tool_name,
            sanitized_args=args,
            question_id=pending_qid,
        )

    # 5) submit_mock_exam: código monta o envio a partir do rascunho no Redis (ADR-0013/14)
    if tool_name == "submit_mock_exam":
        active_id = state.active_mock_exam_id
        if not active_id:
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_message="Não há simulado em andamento para enviar.",
            )
        if not mock_draft_available or mock_draft is None:
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_message=REDIS_UNAVAILABLE_MOCK_NOTICE,
            )
        if mock_draft.mock_exam_id != active_id or mock_draft.user_id != session_user_id:
            return GuardDecision(
                allowed=False,
                tool_name=tool_name,
                sanitized_args={},
                block_message=REDIS_UNAVAILABLE_MOCK_NOTICE,
            )

        # Ignora completamente `answers` e `mock_exam_id` emitidos pelo LLM.
        assembled_answers = [
            {"question_id": qid, "selected": list(choices)}
            for qid, choices in mock_draft.answers.items()
        ]
        sanitized = {
            "user_id": session_user_id,
            "mock_exam_id": active_id,
            "answers": assembled_answers,
            "finish_mode": "manual",
        }
        return GuardDecision(allowed=True, tool_name=tool_name, sanitized_args=sanitized)

    return GuardDecision(allowed=True, tool_name=tool_name, sanitized_args=args)
