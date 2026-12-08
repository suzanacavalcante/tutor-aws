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
from app.domain.mock_flow import blank_count
from app.domain.observability import GuardReason, S2Reason
from app.domain.text import normalize_message, strip_accents

#: Tools que não recebem `user_id` do sistema.
_TOOLS_WITHOUT_USER_ID = frozenset({"create_user", "list_topics"})

_VALID_LETTERS = frozenset({"A", "B", "C", "D", "E"})

# Parser conservador (A2, ADR-0013): a mensagem INTEIRA precisa ser a resposta. Negação, dúvida,
# "ou" ou texto em volta não casam e o Tutor pede confirmação. As formas aceitas são premissa não
# aprovada (LLD da agent-api, 7.4).
_NOUN = r"(?:letras?|alternativas?|opc(?:ao|oes))"
_LETTER = r"\(?[a-e]\)?"
_PREFIX = (
    r"(?:(?:a )?(?:minha )?resposta(?: (?:e|eh))?(?: ?:)?|(?:eu )?(?:escolho|marco)|"
    r"vou (?:de|com)|fico com|e|eh|sao)"
)
_CHOICES = rf"{_LETTER}(?:(?: ?[,;+] ?(?:e )?| e | and )(?:(?:a )?{_NOUN} )?{_LETTER})*"
_ANSWER_RE = re.compile(
    rf"(?:{_PREFIX} )?(?:(?:(?:a|as) )?{_NOUN} |(?:a|as) )?(?P<choices>{_CHOICES})"
    r"(?: mesmo)?(?:,? por favor)?"
)

_CHOICE_SPLIT_RE = re.compile(r" ?[,;+] ?(?:e )?| e | and ")

# D-03: entregar o simulado só a pedido explícito do aluno, também com a mensagem inteira.
_SUBMIT_VERB = (
    r"(?:entregar|entregue|entrega|enviar|envie|envia|finalizar|finalize|finaliza|"
    r"encerrar|encerre|encerra|terminar|termine|termina)"
)
_SUBMIT_RE = re.compile(
    rf"(?:(?:ok|sim|pode|quero|vamos|agora|entao),? )*{_SUBMIT_VERB}(?: e {_SUBMIT_VERB})?"
    r"(?:(?: o| meu| este| esse)* simulado)?(?: agora| assim| mesmo assim)?(?:,? por favor)?"
)
# O envio não tem volta: depois do aviso de brancos, só um "sim" confirma.
_CONFIRM_RE = re.compile(r"sim")

# Heurística S2 (modo log_only, ADR-0013): afirmação de gabarito antes da correção.
# `a`/`e` minúsculos ficam fora das letras para não confundir com artigo e conjunção.
_S2_LETTER = r"\(?(?-i:[A-Eb-d])\)?(?![\w])"
_S2_TARGET = rf"(?:a )?(?:{_NOUN} )?{_S2_LETTER}"
_S2_LEAK_RE = re.compile(
    r"(?:"
    rf"\b(?:resposta|{_NOUN})(?: (?:correta|certa))?(?: (?:e|eh|seria)\b ?:?| ?:) ?{_S2_TARGET}"
    rf"|\b(?:correta|certa|gabarito)(?: (?:e|eh|seria)\b ?:?| ?:) ?{_S2_TARGET}"
    rf"|\b{_NOUN} {_S2_LETTER} (?:esta|e|eh|seria) (?:a )?(?:correta|certa)\b"
    rf"|(?:^|[.!:] )(?:e|eh) a {_NOUN} {_S2_LETTER}"
    r"|\bcorrect_?keys\b"
    r")",
    re.IGNORECASE,
)


def parse_explicit_choices(message: str) -> tuple[str, ...] | None:
    """Extrai alternativas (`A`–`E`) só quando a mensagem do aluno é, inteira, uma resposta."""
    match = _ANSWER_RE.fullmatch(normalize_message(message))
    if match is None or _is_ambiguous_e(message):
        return None
    pieces = _CHOICE_SPLIT_RE.split(match.group("choices"))
    return tuple(sorted({piece.split()[-1].strip("()").upper() for piece in pieces}))


def _is_ambiguous_e(message: str) -> bool:
    """Distingue o verbo "é" da letra E, o que só é possível antes de tirar os acentos."""
    text = " ".join(unicodedata.normalize("NFC", message).lower().split()).rstrip(" .!")
    # "é" sozinho, "a e" pela metade e "e a B" ("e a letra B...") pedem confirmação
    return text in {"é", "a e", "a é"} or re.match(r"e (?!e |and )", text) is not None


def is_submit_request(message: str) -> bool:
    return _SUBMIT_RE.fullmatch(normalize_message(message)) is not None


def is_confirmation(message: str) -> bool:
    return _CONFIRM_RE.fullmatch(normalize_message(message)) is not None


def detect_s2_answer_leak(
    reply_text: str,
    *,
    has_pending_question: bool,
) -> S2Reason | None:
    """Detector S2 em modo de registro (`log_only`, ADR-0013). Nunca bloqueia a resposta."""
    if not has_pending_question or not reply_text:
        return None
    plain = " ".join(strip_accents(reply_text).replace("*", "").split())
    if _S2_LEAK_RE.search(plain):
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
    #: Faltam N questões: o Tutor precisa perguntar antes de entregar (D-03).
    blank_questions: int | None = None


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


def _blocked(
    tool_name: str,
    message: str,
    *,
    reason: GuardReason | None = None,
    question_id: str | None = None,
    emit: bool = True,
    blank_questions: int | None = None,
) -> GuardDecision:
    return GuardDecision(
        allowed=False,
        tool_name=tool_name,
        sanitized_args={},
        block_reason=reason,
        block_message=message,
        question_id=question_id,
        emit_guard_event=emit and reason is not None,
        blank_questions=blank_questions,
    )


def matches_selection_kind(selected: Sequence[str], multi_select: bool | None) -> bool:
    """Na dúvida sobre a quantidade, não grava: pede confirmação."""
    if multi_select is None:
        return True
    return len(selected) > 1 if multi_select else len(selected) == 1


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
    served_in_turn: frozenset[str] = frozenset(),
    blank_warning_given: bool = False,
) -> GuardDecision:
    """Avalia e higieniza uma chamada de tool no único ponto de guarda (ADR-0013, ADR-0014)."""
    args = dict(raw_args)

    # Antes da A1: depois do sucesso a pendência some e o motivo real se perderia.
    requested = args.get("question_id")
    if tool_name == "submit_answer" and isinstance(requested, str):
        if requested.strip() in submitted_question_ids:
            return _blocked(
                tool_name,
                "A resposta para esta questão já foi registrada neste turno; não repita a chamada.",
                reason=GuardReason.REPEATED_CALL,
                question_id=requested.strip(),
            )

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

        # A letra da mensagem não pode responder uma questão que o aluno ainda não viu.
        if pending_qid in served_in_turn:
            return _blocked(
                tool_name,
                "Esta questão acabou de ser apresentada; espere o aluno responder.",
                reason=GuardReason.QUESTION_NOT_PENDING,
                question_id=pending_qid,
            )

        explicit_choices = parse_explicit_choices(last_user_message)
        selected = _normalize_selected(args.get("selected"))
        if (
            explicit_choices is None
            or selected is None
            or set(selected) != set(explicit_choices)
            or not matches_selection_kind(selected, state.pending_multi_select)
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

        asked = is_submit_request(last_user_message) or (
            blank_warning_given and is_confirmation(last_user_message)
        )
        if not asked:
            return _blocked(
                tool_name,
                "O aluno não pediu para entregar o simulado. Só envie quando ele pedir "
                "(ex.: 'entregar o simulado').",
                emit=False,
            )
        blanks = blank_count(mock_draft)
        if not blank_warning_given and (blanks or not mock_draft.questions):
            return _blocked(
                tool_name,
                f"Faltam {blanks} questões sem resposta. Pergunte se quer entregar assim mesmo "
                '(responder "sim" para enviar ou "voltar" para revisar).'
                if mock_draft.questions
                else "Não sei quantas questões estão em branco. Peça confirmação da entrega.",
                emit=False,
                blank_questions=blanks,
            )

        # Ignora completamente `answers` e `mock_exam_id` emitidos pelo LLM.
        sanitized = {
            "user_id": session_user_id,
            "mock_exam_id": active_id,
            "answers": {qid: list(choices) for qid, choices in mock_draft.answers.items()},
            "finish_mode": "manual",
        }
        return GuardDecision(allowed=True, tool_name=tool_name, sanitized_args=sanitized)

    return GuardDecision(allowed=True, tool_name=tool_name, sanitized_args=args)
