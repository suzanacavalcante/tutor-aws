"""Regras puras da memória longa: filtro anti-gabarito e normalização (RF-18, FN-02, ADR-0004).

Usa somente biblioteca padrão (D-23, D-38, ADR-0008).
"""

from __future__ import annotations

import re
import unicodedata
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

# Ids da `study-api` são UUID; o formato fechado impede o curinga `*` do Mem0 (INV-45)
_USER_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")

# Heurística determinística (defesa em profundidade, FN-02), aplicada ao texto normalizado.
# `a` e `e` também são palavras (pt/en): como letra de alternativa só valem no fim da frase.
_LETTER = r"\(?\[?(?:[bcd]\b|[ae](?=[ \t]*(?:$|[^\w\s]|(?:e|and|ou|or)[ \t]+[b-e]\b)))"
_OPTION_WORD = r"(?:letra|alternativa|opcao|option|letter)"
# "alternativa certa", "respostas corretas": plural e adjetivo entre o substantivo e a letra
_ANSWER_NOUN = (
    r"(?:gabaritos?|respostas?|answers?(?:\s+keys?)?"
    r"|alternativas?|opcao|opcoes|options?|letras?|letters?)"
)
_ADJECTIVES = r"(?:\s+(?:oficial|oficiais|corret[ao]s?|cert[ao]s?))*"
_VERB = r"(?:[:=\-–—]|\b(?:e|eh|sao|is|are|foi|foram|seria|seriam)\b)"
_ANSWER_KEY_RE = re.compile(
    r"\bcorrect_?keys?\b|\bwhy_?wrong\b"
    r"|\b(?:options|choices|alternativas)\s*:\s*[\[{]"
    r"|\b(?:resposta\s+(?:correta|certa)|correct\s+answer)\s*(?:[:=]|\b(?:e|eh|is)\b)"
    rf"|\b{_ANSWER_NOUN}{_ADJECTIVES}\s*{_VERB}?"
    rf"\s*(?:(?:a|as|the)\s+)?(?:{_OPTION_WORD}\s+)?{_LETTER}"
    # "a correta é a B": sem substantivo, o verbo é obrigatório
    rf"|\b(?:corretas?|certas?)\s*{_VERB}\s*(?:(?:a|as)\s+)?(?:{_OPTION_WORD}\s+)?{_LETTER}"
    # gabarito numerado: "1-B, 2-C"
    rf"|\bgabaritos?(?:\s+oficial)?\s*[:=\-–—]?\s*\d{{1,3}}\s*[\-–—.):=]\s*{_LETTER}",
    re.MULTILINE,
)
_OPTION_LINE_RE = re.compile(
    r"^[ \t]*(?:[-+•][ \t]*)?\(?([a-e])(?:\)|\.(?=\s)|[ \t]*:|[ \t]+[-–—](?=\s))", re.MULTILINE
)
_INLINE_OPTIONS_RE = re.compile(r"(?<!\w)\(?a\)[\s\S]{1,400}?(?<!\w)\(?b\)")
_MARKUP_RE = re.compile(r"[*`~\"'“”‘’]|__|^[ \t]*[>#]+", re.MULTILINE)


def is_valid_user_id(user_id: str) -> bool:
    return _USER_ID_RE.fullmatch(user_id) is not None


def _normalize(text: str) -> str:
    """NFKC, sem acentos, sem marcação markdown/aspas e em minúsculas."""
    decomposed = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", text))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return _MARKUP_RE.sub("", plain.lower())


def contains_question_or_answer_key(text: str) -> bool:
    """Retorna True se o texto parecer enunciado com alternativas ou gabarito (FN-02)."""
    normalized = _normalize(text)
    if _ANSWER_KEY_RE.search(normalized) or _INLINE_OPTIONS_RE.search(normalized):
        return True
    return len(set(_OPTION_LINE_RE.findall(normalized))) >= 2


def filter_messages_for_long_memory(
    messages: Sequence[ChatMessage],
    *,
    max_chars: int = 2_000,
) -> list[dict[str, str]]:
    """Só falas do aluno viram fato; as da IA carregam questões e gabaritos (FN-02)."""
    filtered: list[dict[str, str]] = []
    for msg in messages:
        # corta antes de filtrar: limita o custo das expressões regulares
        cleaned = msg.content.strip()[:max_chars]
        if msg.role != "human" or not cleaned or contains_question_or_answer_key(cleaned):
            continue
        filtered.append({"role": "user", "content": cleaned})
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
