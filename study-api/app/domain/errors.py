"""Erros de domínio da study-api (sem dependência de HTTP, ADR-0008)."""

from typing import Literal


class DomainError(Exception):
    """Base para erros de regra de negócio do contexto Estudo."""


class ValidationError(DomainError):
    """Dados fora das invariantes do domínio (mapeado para 422 na camada api)."""


class NotFoundError(DomainError):
    """Recurso inexistente ou pertencente a outro aluno (mapeado para 404 na camada api)."""


class InconsistentDataError(DomainError):
    """Dado persistido fora do formato esperado (ex.: questão corrompida); sem dados sensíveis."""


class ConflictError(DomainError):
    """Conflito de estado (ex.: questão não servida, simulado finalizado; mapeado para 409)."""


FULL_MOCK_EXAM_IN_PROGRESS_MESSAGE = (
    "Já existe um simulado completo em andamento para este aluno (INV-54)."
)
MOCK_EXAM_ALREADY_CLOSED_MESSAGE = "Este simulado já foi finalizado ou abandonado (INV-27)."
TOO_MANY_CONCURRENT_REQUESTS_MESSAGE = (
    "Muitas requisições simultâneas para este aluno; tente novamente."
)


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
