"""Agent API do Tutor AWS (BC-02 Conversa — Clean/Hexagonal, ADR-0008)."""

# Aqui, e não num entrypoint (que ainda não existe, #34): qualquer import de `app` já bloqueia.
from app.infrastructure.dependency_guard import install as _block_vulnerable_apis

_block_vulnerable_apis()
