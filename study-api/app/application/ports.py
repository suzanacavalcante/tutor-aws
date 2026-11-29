"""Portas (Protocols) da camada de aplicação (ADR-0008).

As portas de repositórios, UnitOfWork e Clock entram nas issues seguintes (#13+).
"""

from typing import Protocol


class DatabaseHealthChecker(Protocol):
    """Verifica se o banco de dados está acessível."""

    def is_healthy(self) -> bool:
        """Retorna True se o banco respondeu à checagem; False caso contrário."""
        ...
