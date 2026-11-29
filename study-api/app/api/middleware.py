"""Middleware HTTP de correlation id e log estruturado por requisição (PS-10)."""

import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.logging import correlation_id_ctx

REQUEST_ID_HEADER = "X-Request-ID"
_MAX_REQUEST_ID_LEN = 128

logger = logging.getLogger("study_api.http")


def _extract_correlation_id(request: Request) -> str:
    raw = request.headers.get(REQUEST_ID_HEADER, "").strip()
    if raw and len(raw) <= _MAX_REQUEST_ID_LEN and "\n" not in raw and "\r" not in raw:
        return raw
    return str(uuid4())


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Propaga ou gera `X-Request-ID`, registra no contexto de log e loga a requisição."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        correlation_id = _extract_correlation_id(request)
        token = correlation_id_ctx.set(correlation_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers[REQUEST_ID_HEADER] = correlation_id
            logger.info(
                "request completed",
                extra={
                    "correlation_id": correlation_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        except Exception:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error(
                "request failed",
                extra={
                    "correlation_id": correlation_id,
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": duration_ms,
                },
            )
            raise
        finally:
            correlation_id_ctx.reset(token)
