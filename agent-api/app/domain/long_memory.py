"""Regras puras da memória longa: filtro anti-gabarito e normalização (RF-18, FN-02, ADR-0004).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from app.domain.memory import ChatMessage

#: Prompt de extração de fatos para o Mem0 (RF-18, FN-02): nunca gravar gabaritos ou questões.
CUSTOM_FACT_EXTRACTION_PROMPT = (
    "Extract ONLY durable personal study facts about the student (e.g. topics they confuse, "
    "preferred explanation style, study goals, target exam date). "
    "NEVER extract or store exam question stems, multiple-choice options, official answer keys "
    "(A/B/C/D/E), explanations of exam questions, or why-wrong rationales as student facts. "
    "Return concise factual statements in the same language used by the student."
)

# Heurística determinística (defesa em profundidade, FN-02): descarta blocos de questão ou gabarito
_ANSWER_KEY_MARKER_RE = re.compile(
    r"(\bcorrect_keys\b|\bwhy_wrong\b|\bgabarito\s*:|\bresposta\s+correta\s*[:é]"
    r"|\bthe\s+(?:correct\s+)?answer\s+is\s+[A-E]\b)",
    re.IGNORECASE,
)
_OPTIONS_BLOCK_RE = re.compile(
    r"(?:^|\n)\s*A[\)\.]\s+.+(?:\n|\s+)B[\)\.]\s+.+(?:\n|\s+)C[\)\.]\s+",
    re.IGNORECASE | re.DOTALL,
)


def contains_question_or_answer_key(text: str) -> bool:
    """Retorna True se o texto parecer enunciado com alternativas ou gabarito (FN-02)."""
    if _ANSWER_KEY_MARKER_RE.search(text):
        return True
    return bool(_OPTIONS_BLOCK_RE.search(text))


def filter_messages_for_long_memory(
    messages: Sequence[ChatMessage],
    *,
    max_chars: int = 2_000,
) -> list[dict[str, str]]:
    """Converte mensagens para o Mem0 descartando vazias e conteúdo de questão/gabarito."""
    filtered: list[dict[str, str]] = []
    for msg in messages:
        cleaned = msg.content.strip()
        if not cleaned:
            continue
        if contains_question_or_answer_key(cleaned):
            continue
        role = "user" if msg.role == "human" else "assistant"
        filtered.append({"role": role, "content": cleaned[:max_chars]})
    return filtered


def extract_fact_texts(raw_results: Any, *, limit: int = 5) -> list[str]:
    """Normaliza a resposta do `search()` do Mem0 em `list[str]` sem duplicatas."""
    if limit < 1:
        return []
    items: list[Any]
    if isinstance(raw_results, dict) and isinstance(raw_results.get("results"), list):
        items = raw_results["results"]
    elif isinstance(raw_results, list):
        items = raw_results
    else:
        return []

    facts: list[str] = []
    seen: set[str] = set()
    for item in items:
        text: str | None = None
        if isinstance(item, str):
            text = item.strip()
        elif isinstance(item, dict):
            raw_mem = item.get("memory") or item.get("text")
            if isinstance(raw_mem, str):
                text = raw_mem.strip()
        if not text or contains_question_or_answer_key(text):
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        facts.append(text)
        if len(facts) >= limit:
            break
    return facts
