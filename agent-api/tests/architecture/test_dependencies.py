"""Fitness functions de arquitetura Clean/Hexagonal da `agent-api` (D-24, D-38, RNF-22, #29).

Garante que:
- `app/domain/`: apenas biblioteca padrão e `app.domain` (sem `redis`, `fastapi`, `pydantic`).
- `app/application/`: apenas biblioteca padrão, `app.domain` e `app.application`.
- `app/infrastructure/`: sem `app.api`.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"

_APPLICATION_LAYERS = ("app.domain", "app.application")
# Exceção arquitetural documentada (D-38, ADR-0006, #33): apenas o módulo do grafo
# em `app/application/tutor_graph.py` pode importar `langgraph` e `langchain_core`.
_GRAPH_ALLOWED_EXTERNAL = frozenset({"langgraph", "langchain_core"})
_FORBIDDEN_INFRA_IMPORTS = frozenset({"app.api"})


def _package_of(path: Path, root: Path = APP_DIR.parent) -> list[str]:
    parts = list(path.relative_to(root).with_suffix("").parts)
    return parts[:-1]


def _imports_in_source(source: str, package: list[str]) -> set[str]:
    tree = ast.parse(source)
    found: set[str] = set()

    def add(name: str) -> None:
        found.add(name)
        found.add(name.split(".")[0])

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                add(node.module)
                for alias in node.names:
                    add(f"{node.module}.{alias.name}")
            elif node.level > 0:
                base = package[: len(package) - (node.level - 1)]
                prefix = [*base, node.module] if node.module else base
                if node.module:
                    add(".".join(prefix))
                for alias in node.names:
                    add(".".join([*prefix, alias.name]))
    return found


def find_domain_violations(source: str, package: list[str]) -> set[str]:
    return {
        imp
        for imp in _imports_in_source(source, package)
        if imp.split(".")[0] not in sys.stdlib_module_names
        and not (imp in ("app", "app.domain") or imp.startswith("app.domain."))
    }


def find_application_violations(
    source: str,
    package: list[str],
    *,
    allow_graph_libs: bool = False,
) -> set[str]:
    allowed_external = _GRAPH_ALLOWED_EXTERNAL if allow_graph_libs else frozenset()
    return {
        imp
        for imp in _imports_in_source(source, package)
        if imp.split(".")[0] not in sys.stdlib_module_names
        and imp.split(".")[0] not in allowed_external
        and imp != "app"
        and not any(imp == a or imp.startswith(f"{a}.") for a in _APPLICATION_LAYERS)
    }


def find_infrastructure_violations(source: str, package: list[str]) -> set[str]:
    return {
        imp
        for imp in _imports_in_source(source, package)
        if any(imp == f or imp.startswith(f"{f}.") for f in _FORBIDDEN_INFRA_IMPORTS)
    }


def test_camadas_agent_api_respeitam_clean_hexagonal() -> None:
    for path in (APP_DIR / "domain").rglob("*.py"):
        assert not find_domain_violations(path.read_text(encoding="utf-8"), _package_of(path)), path
    for path in (APP_DIR / "application").rglob("*.py"):
        assert not find_application_violations(
            path.read_text(encoding="utf-8"),
            _package_of(path),
            allow_graph_libs=(path.name == "tutor_graph.py"),
        ), path
    for path in (APP_DIR / "infrastructure").rglob("*.py"):
        assert not find_infrastructure_violations(
            path.read_text(encoding="utf-8"), _package_of(path)
        ), path


def test_autotestes_violacoes_de_camada_falham() -> None:
    assert "redis" in find_domain_violations("import redis\n", ["app", "domain"])
    assert "mem0" in find_domain_violations("import mem0\n", ["app", "domain"])
    assert "langfuse" in find_domain_violations("import langfuse\n", ["app", "domain"])
    assert "mcp" in find_domain_violations("import mcp\n", ["app", "domain"])
    assert "langchain_mcp_adapters" in find_domain_violations(
        "import langchain_mcp_adapters\n", ["app", "domain"]
    )
    assert "fastapi" in find_domain_violations("import fastapi\n", ["app", "domain"])
    assert "redis" in find_application_violations("import redis\n", ["app", "application"])
    assert "mem0" in find_application_violations(
        "from mem0 import Memory\n", ["app", "application"]
    )
    assert "langfuse" in find_application_violations(
        "from langfuse import Langfuse\n", ["app", "application"]
    )
    assert "mcp" in find_application_violations("import mcp\n", ["app", "application"])
    assert "langchain_mcp_adapters" in find_application_violations(
        "from langchain_mcp_adapters.client import MultiServerMCPClient\n",
        ["app", "application"],
    )
    assert any(
        v.startswith("app.infrastructure")
        for v in find_application_violations(
            "from app.infrastructure.redis_short_memory import RedisShortMemory\n",
            ["app", "application"],
        )
    )
    assert "app.api" in find_infrastructure_violations(
        "import app.api\n", ["app", "infrastructure"]
    )


@pytest.mark.parametrize(
    "source",
    [
        "from .. import infrastructure\n",
        "from ..infrastructure import clock\n",
        "from app import infrastructure\n",
        "from .. import config\n",
        "from app.config import Settings\n",
        "import pydantic\n",
        "from pydantic_settings import BaseSettings\n",
        "from app import api\n",
    ],
)
def test_autoteste_application_depende_so_de_domain(source: str) -> None:
    assert find_application_violations(source, ["app", "application"])


@pytest.mark.parametrize(
    "source",
    [
        "from collections.abc import Sequence\n",
        "from app.domain.memory import ChatMessage\n",
        "from .. import domain\n",
        "from ..domain import memory\n",
        "from . import ports\n",
    ],
)
def test_autoteste_application_aceita_stdlib_e_domain(source: str) -> None:
    assert not find_application_violations(source, ["app", "application"])
