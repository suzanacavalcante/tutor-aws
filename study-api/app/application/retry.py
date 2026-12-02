"""Repetição curta de operações que falham por conflito transitório do banco (deadlock)."""

import time
from collections.abc import Callable

from app.domain.errors import (
    TOO_MANY_CONCURRENT_REQUESTS_MESSAGE,
    ConflictError,
    TransientConflictError,
)

# Rede de proteção: a ordem determinística de gravação já evita deadlock entre requisições do
# mesmo aluno, mas se ele ocorrer a operação inteira (uma transação nova) é refeita.
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 0.05


def run_with_retry[T](operation: Callable[[], T]) -> T:
    """Executa `operation` até `MAX_ATTEMPTS` vezes; esgotado, vira o 409 padronizado."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return operation()
        except TransientConflictError:
            if attempt == MAX_ATTEMPTS:
                raise ConflictError(TOO_MANY_CONCURRENT_REQUESTS_MESSAGE) from None
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    raise AssertionError("inalcançável")  # pragma: no cover
