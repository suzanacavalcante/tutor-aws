"""Erros de domínio da study-api (sem dependência de HTTP, ADR-0008)."""

from typing import Literal


class DomainError(Exception):
    """Base para erros de regra de negócio do contexto Estudo."""


class ValidationError(DomainError):
    """Dados fora das invariantes do domínio (mapeado para 422 na camada api)."""


class NotFoundError(DomainError):
    """Recurso inexistente ou pertencente a outro aluno (mapeado para 404 na camada api)."""


class ConflictError(DomainError):
    """Conflito de estado (ex.: questão não servida, simulado finalizado; mapeado para 409)."""


class MockExamRefusedDomainError(ConflictError):
    """Recusa explicada do simulado completo por banco insuficiente (RF-31, INV-71)."""

    def __init__(
        self,
        detail: str,
        *,
        reason: Literal["bank_too_small", "domain_short"],
        shortages: tuple[tuple[str, int], ...] = (),
    ) -> None:
        super().__init__(detail)
        self.reason = reason
        self.shortages = shortages


class TransientConflictError(ConflictError):
    """Falha transitória de concorrência no banco (deadlock, serialização): vale refazer."""
