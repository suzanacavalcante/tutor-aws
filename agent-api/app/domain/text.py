"""Normalização de texto compartilhada pelos parsers do domínio (só biblioteca padrão)."""

from __future__ import annotations

import unicodedata


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_message(message: str) -> str:
    """Sem acentos, minúsculas, espaços simples e sem pontuação final (`?` é preservado)."""
    return " ".join(strip_accents(message).lower().split()).rstrip(" .!")
