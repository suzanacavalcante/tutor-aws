"""Adaptador de relógio do sistema em UTC (ADR-0008, RNF-15)."""

from datetime import UTC, datetime


class SystemClock:
    """Implementação padrão da porta `Clock` usando o relógio do servidor em UTC."""

    def now(self) -> datetime:
        return datetime.now(tz=UTC)
