"""Regras puras de navegação e apresentação do simulado no chat (D-03, ADR-0014, #33).

O código, e não o LLM, decide qual questão está na tela: uma letra só é gravada na questão que
o aluno acabou de ver. As frases aceitas são premissa não aprovada (LLD da agent-api, 7.4).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from app.domain.memory import MockExamDraft, MockQuestion
from app.domain.text import normalize_message

NavigationKind = Literal["previous", "next", "goto", "resume"]

_PREVIOUS_RE = re.compile(r"(?:voltar|anterior|(?:voltar (?:para |pra )?a )?(?:questao )?anterior)")
_NEXT_RE = re.compile(r"(?:proxima|pular)(?: (?:a )?questao)?")
_GOTO_RE = re.compile(r"(?:(?:voltar|ir)(?: para| pra)?(?: a)? )?questao (\d{1,2})")
_RESUME_RE = re.compile(r"(?:voltar (?:ao|para o|pro) |continuar (?:o )?)simulado")


@dataclass(frozen=True)
class Navigation:
    kind: NavigationKind
    number: int | None = None


def parse_navigation(message: str) -> Navigation | None:
    """Reconhece só mensagens que são, inteiras, um comando de navegação."""
    text = normalize_message(message)
    if _RESUME_RE.fullmatch(text):
        return Navigation("resume")
    if _PREVIOUS_RE.fullmatch(text):
        return Navigation("previous")
    if _NEXT_RE.fullmatch(text):
        return Navigation("next")
    match = _GOTO_RE.fullmatch(text)
    return Navigation("goto", int(match.group(1))) if match else None


def mock_exam_status(
    progress: Mapping[str, Any], mock_exam_id: str, *, kind: str | None = None
) -> Literal["in_progress", "finished", "closed", "unknown"]:
    """Situação do simulado segundo o `get_progress`; `unknown` não autoriza nenhuma ação.

    O progresso mostra um só simulado ativo e prioriza o completo (no máximo um por aluno): por
    isso outro id ativo só prova o encerramento quando se sabe que o procurado é o completo.
    """
    if "active_mock_exam" not in progress:
        return "unknown"
    active = progress["active_mock_exam"]
    if isinstance(active, Mapping) and active.get("id") == mock_exam_id:
        return "in_progress"
    history = progress.get("mock_history") or ()
    if any(isinstance(item, Mapping) and item.get("id") == mock_exam_id for item in history):
        return "finished"
    return "closed" if active is None or kind == "full" else "unknown"


def find_question(draft: MockExamDraft, question_id: str | None) -> MockQuestion | None:
    return next((q for q in draft.questions if q.question_id == question_id), None)


def blank_count(draft: MockExamDraft) -> int:
    return sum(1 for q in draft.questions if not draft.answers.get(q.question_id))


def next_unanswered(draft: MockExamDraft, after: str | None) -> str | None:
    """Primeira questão em branco depois de `after`, dando a volta; `None` se não houver."""
    ids = [q.question_id for q in draft.questions]
    start = ids.index(after) + 1 if after in ids else 0
    for question_id in ids[start:] + ids[:start]:
        if not draft.answers.get(question_id):
            return question_id
    return None


def navigate(draft: MockExamDraft, current: str | None, command: Navigation) -> str | None:
    """Devolve a questão de destino; `None` quando o destino não existe."""
    ids = [q.question_id for q in draft.questions]
    if not ids:
        return None
    if command.kind == "goto":
        number = command.number or 0
        return ids[number - 1] if 1 <= number <= len(ids) else None
    if command.kind == "resume":
        return current or next_unanswered(draft, None) or ids[0]
    if current not in ids:
        return ids[-1] if command.kind == "previous" else next_unanswered(draft, None)
    step = -1 if command.kind == "previous" else 1
    position = ids.index(current) + step
    return ids[position] if 0 <= position < len(ids) else None


def render_question(draft: MockExamDraft, question_id: str) -> str | None:
    """Enunciado e alternativas exatamente como vieram da tool (RF-16)."""
    question = find_question(draft, question_id)
    if question is None:
        return None
    number = draft.questions.index(question) + 1
    lines = [f"Questão {number} de {len(draft.questions)} do simulado:", question.text]
    lines += [f"{key}) {text}" for key, text in question.options]
    if question.multi_select:
        lines.append("(Escolha mais de uma alternativa, por exemplo: A e C.)")
    selected = draft.answers.get(question_id)
    if selected:
        lines.append(f"Sua resposta atual: {', '.join(selected)}.")
    return "\n".join(lines)
