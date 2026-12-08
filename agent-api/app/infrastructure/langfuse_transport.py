"""Saneamento do que o SDK do Langfuse envia pela rede (AM-16, RNF-03).

O `mask` do SDK 2.60.10 só alcança `input` e `output`; `metadata`, `statusMessage` (texto de
exceções) e `tags` sairiam como estão. O transporte HTTP é o único ponto por onde tudo passa.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.domain.observability import sanitize_trace_value

_INGESTION_PATH = "/api/public/ingestion"
_MAX_DIAGNOSTIC_CHARS = 500
_TRUNCATED_FIELDS = ("metadata", "statusMessage")


def mask_payload(*, data: Any) -> Any:
    """`mask` do cliente Langfuse (assinatura imposta pelo SDK)."""
    return sanitize_trace_value(data)


def _sanitize_body(body: dict[str, Any]) -> dict[str, Any]:
    clean = {}
    for key, value in body.items():
        limit = _MAX_DIAGNOSTIC_CHARS if key in _TRUNCATED_FIELDS else None
        # um campo por vez: a regra de chave sensível vale dentro dos valores, não no envelope
        clean[key] = sanitize_trace_value(value, max_chars=limit)
    return clean


class RedactingTransport(httpx.BaseTransport):
    """Reescreve o corpo da ingestão; se não conseguir, a exceção descarta o lote."""

    def __init__(self, inner: httpx.BaseTransport | None = None) -> None:
        self._inner = inner or httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(_INGESTION_PATH):
            payload = json.loads(request.read())
            for item in payload["batch"]:
                item["body"] = _sanitize_body(item["body"])
            headers = request.headers.copy()
            del headers["content-length"]
            request = httpx.Request(
                request.method,
                request.url,
                headers=headers,
                content=json.dumps(payload).encode(),
                extensions=request.extensions,
            )
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()
