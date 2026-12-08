"""Isola a suíte do `~/.mem0` do usuário e impede telemetria ao importar `mem0` nos testes."""

from __future__ import annotations

import os
import tempfile

import pytest

os.environ["MEM0_TELEMETRY"] = "False"
os.environ.setdefault("MEM0_DIR", tempfile.mkdtemp(prefix="mem0-tests-"))


@pytest.fixture(autouse=True)
def _sem_langfuse_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    """Chaves reais no ambiente de quem roda a suíte não podem ligar o Langfuse (#31)."""
    for name in list(os.environ):
        if name.startswith("LANGFUSE_") or name in ("APP_ENV", "LLM_MODEL"):
            monkeypatch.delenv(name)
