"""Logs estruturados em JSON com correlation id (PS-10, issue #12).

Usa apenas a biblioteca padrão. Logs nunca devem carregar campos proibidos
antes da resposta (FN-01), segredos (RNF-03) nem stack traces expostos ao cliente (RNF-04).
"""

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

correlation_id_ctx: ContextVar[str | None] = ContextVar("correlation_id", default=None)

_STANDARD_RECORD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


class CorrelationIdFilter(logging.Filter):
    """Anexa o `correlation_id` atual ao `LogRecord` no momento da emissão."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = correlation_id_ctx.get()
        return True


class JsonLogFormatter(logging.Formatter):
    """Formata registros de log como uma linha JSON com `correlation_id`."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", correlation_id_ctx.get()),
        }
        for key, value in record.__dict__.items():
            if (
                key not in _STANDARD_RECORD_ATTRS
                and key != "correlation_id"
                and not key.startswith("_")
            ):
                payload[key] = value
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configura o logger da aplicação (`study_api`) para saída JSON estruturada."""
    logger = logging.getLogger("study_api")
    logger.setLevel(level)
    logger.propagate = False

    if not any(isinstance(h.formatter, JsonLogFormatter) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.setLevel(level)
        handler.addFilter(CorrelationIdFilter())
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
    else:
        for handler in logger.handlers:
            handler.setLevel(level)
