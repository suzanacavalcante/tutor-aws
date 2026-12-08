"""Isola a suíte do `~/.mem0` do usuário e impede telemetria ao importar `mem0` nos testes."""

from __future__ import annotations

import os
import tempfile

os.environ["MEM0_TELEMETRY"] = "False"
os.environ.setdefault("MEM0_DIR", tempfile.mkdtemp(prefix="mem0-tests-"))
