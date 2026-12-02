"""Erros de domínio da study-api (sem dependência de HTTP, ADR-0008)."""


class DomainError(Exception):
    """Base para erros de regra de negócio do contexto Estudo."""


class ValidationError(DomainError):
    """Dados fora das invariantes do domínio (mapeado para 422 na camada api)."""


class NotFoundError(DomainError):
    """Recurso inexistente ou pertencente a outro aluno (mapeado para 404 na camada api)."""


class ConflictError(DomainError):
    """Conflito de estado (ex.: questão não servida, simulado finalizado; mapeado para 409)."""


class TransientConflictError(ConflictError):
    """Falha transitória de concorrência no banco (deadlock, serialização): vale refazer."""
