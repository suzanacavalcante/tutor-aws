"""Defesa em profundidade anti-vazamento no ACL (`mcp-server`, RNF-01, INV-10, INV-69, AM-12).

Módulo puro do `domain` (apenas biblioteca padrão): remove recursivamente campos de gabarito
e marcador de questão não pontuada das respostas das tools anteriores à correção, mesmo que
uma `study-api` defeituosa ou mockada os devolva por engano.
"""

from __future__ import annotations

from typing import Any

#: Campos proibidos antes da resposta do aluno (INV-10, INV-62, INV-69).
FORBIDDEN_PRE_ANSWER_FIELDS: frozenset[str] = frozenset(
    {"correct_keys", "explanation", "why_wrong", "scored"}
)


def strip_forbidden_fields(
    payload: Any,
    *,
    forbidden: frozenset[str] = FORBIDDEN_PRE_ANSWER_FIELDS,
) -> Any:
    """Remove recursivamente qualquer chave em `forbidden` de dicts e listas."""
    if isinstance(payload, dict):
        return {
            key: strip_forbidden_fields(value, forbidden=forbidden)
            for key, value in payload.items()
            if key not in forbidden
        }
    if isinstance(payload, list):
        return [strip_forbidden_fields(item, forbidden=forbidden) for item in payload]
    return payload
