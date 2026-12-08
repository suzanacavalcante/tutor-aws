"""Fitness functions de arquitetura Clean/Hexagonal da `agent-api` (D-24, D-38, RNF-22, #29).

Garante que:
- `app/domain/`: apenas biblioteca padrão e `app.domain` (sem `redis`, `fastapi`, `pydantic`).
- `app/application/`: sem `redis`, `fastapi`, `app.infrastructure` nem `app.api`.
- `app/infrastructure/`: sem `app.api`.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "app"

_FORBIDDEN_APP_IMPORTS = frozenset(
    {"redis", "mem0", "langfuse", "fastapi", "app.infrastructure", "app.api"}
)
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
                if node.module:
                    add(".".join([*base, node.module]))
    return found


def find_domain_violations(source: str, package: list[str]) -> set[str]:
    return {
        imp
        for imp in _imports_in_source(source, package)
        if imp.split(".")[0] not in sys.stdlib_module_names
        and not (imp in ("app", "app.domain") or imp.startswith("app.domain."))
    }


def find_application_violations(source: str, package: list[str]) -> set[str]:
    return {
        imp
        for imp in _imports_in_source(source, package)
        if any(imp == f or imp.startswith(f"{f}.") for f in _FORBIDDEN_APP_IMPORTS)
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
            path.read_text(encoding="utf-8"), _package_of(path)
        ), path
    for path in (APP_DIR / "infrastructure").rglob("*.py"):
        assert not find_infrastructure_violations(
            path.read_text(encoding="utf-8"), _package_of(path)
        ), path


def test_autotestes_violacoes_de_camada_falham() -> None:
    assert "redis" in find_domain_violations("import redis\n", ["app", "domain"])
    assert "mem0" in find_domain_violations("import mem0\n", ["app", "domain"])
    assert "langfuse" in find_domain_violations("import langfuse\n", ["app", "domain"])
    assert "redis" in find_application_violations("import redis\n", ["app", "application"])
    assert "mem0" in find_application_violations(
        "from mem0 import Memory\n", ["app", "application"]
    )
    assert "langfuse" in find_application_violations(
        "from langfuse import Langfuse\n", ["app", "application"]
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
