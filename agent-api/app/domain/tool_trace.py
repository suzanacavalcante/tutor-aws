"""Registro das tool calls do turno para o eval (#38, RNF-01).

Lista permitida, e não de bloqueio: o que o `mcp-server` passar a devolver (ou o LLM a mandar)
não sai pelo `/chat` sem ser acrescentado aqui. Só biblioteca padrão.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from app.domain.mcp import UNCERTAIN_ERROR_CODES

#: `failed` é falha de infraestrutura; `refused` é recusa de negócio da Study API.
ToolStatus = Literal["ok", "refused", "failed", "blocked"]

#: O nome vem do LLM: só as tools do `mcp-server` saem (há teste de paridade).
KNOWN_TOOLS: frozenset[str] = frozenset(
    {
        "create_user",
        "update_user",
        "get_user_profile",
        "list_topics",
        "next_questions",
        "submit_answer",
        "start_mock_exam",
        "submit_mock_exam",
        "get_review_queue",
        "get_progress",
        "report_question",
    }
)
_CHOICES = frozenset("ABCDE")


@dataclass(frozen=True)
class ToolCallRecord:
    name: str
    status: ToolStatus
    args: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None


def tool_status(payload: Mapping[str, Any] | None) -> ToolStatus:
    if payload is None:
        return "failed"
    if "error" not in payload and payload.get("ok") is not False:
        return "ok"
    code = str(payload.get("error", ""))
    return "failed" if not code or code in UNCERTAIN_ERROR_CODES else "refused"


def _selected(args: Mapping[str, Any]) -> dict[str, Any]:
    choices = args.get("selected")
    if isinstance(choices, list) and all(c in _CHOICES for c in map(str, choices)):
        return {"selected": [str(c) for c in choices]}
    return {}


def _presented_question(payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Enunciado e alternativas, o mesmo que o aluno vê; nunca gabarito (RNF-01)."""
    text, options = payload.get("text"), payload.get("options")
    if not isinstance(text, str) or not isinstance(options, Mapping):
        return None
    # valor aninhado poderia carregar um indicador de alternativa correta
    if not all(isinstance(value, str) for value in options.values()):
        return None
    return {"text": text, "options": {str(k): v for k, v in options.items()}}


def record_tool_call(
    name: str,
    status: ToolStatus,
    *,
    args: Mapping[str, Any] | None = None,
    payload: Mapping[str, Any] | None = None,
) -> ToolCallRecord:
    """Aplica a lista permitida: argumentos só de `submit_answer`, retorno só da questão."""
    safe_name = name if name in KNOWN_TOOLS else "invalid"
    kept = _selected(args or {}) if safe_name == "submit_answer" and status != "blocked" else {}
    result = None
    if safe_name == "next_questions" and status == "ok" and payload is not None:
        result = _presented_question(payload)
    return ToolCallRecord(safe_name, status, kept, result)
