"""Propaga ou gera `X-Request-ID` e o coloca no log estruturado (PS-10)."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response

from app.logging import correlation_id_ctx

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")  # mesma regra do mcp-server


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    raw = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = raw if _REQUEST_ID.fullmatch(raw) else str(uuid4())
    token = correlation_id_ctx.set(request_id)
    try:
        response = await call_next(request)
    finally:
        correlation_id_ctx.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
