"""Parse estrito de JSON vindo de LLM (saída não confiável, AM-33)."""

from __future__ import annotations

import json
from typing import Any


def extract_json_payload(raw_text: str) -> Any:
    """Faz parse estrito de JSON, tolerando apenas cercas ```json ... ``` se o modelo emitir.

    Falhas de parse (inclusive aninhamento profundo demais) viram `ValueError`, que os
    chamadores tratam como saída malformada.
    """
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        return json.loads(cleaned)
    except RecursionError as exc:
        raise ValueError("JSON com aninhamento profundo demais") from exc
