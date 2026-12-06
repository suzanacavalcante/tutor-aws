"""Fitness functions de arquitetura Clean/Hexagonal do `mcp-server` (D-24, D-38, RNF-22, #28).

Verifica por `ast` as regras de dependência entre camadas da D-38 (regra 4 do estilo arquitetural):
- `app/domain/`: apenas biblioteca padrão e `app.domain` (proibidos `mcp`, `httpx`, `starlette`,
  `pydantic`, `anyio`, `app.application`, `app.infrastructure`, `app.mcp`).
- `app/application/`: proibidos `httpx`, `mcp`, `starlette`, `app.infrastructure` e `app.mcp`.
- `app/infrastructure/`: proibidos `mcp`, `starlette` e `app.mcp`.
- `app/mcp/`: proibidos `httpx` e `app.infrastructure` (fala só com `application` e `domain`).

Inclui autotestes provando que introduzir um import proibido em cada camada falha o teste.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2] / "app"

_FORBIDDEN_APPLICATION_IMPORTS: frozenset[str] = frozenset(
    {"httpx", "mcp", "starlette", "app.infrastructure", "app.mcp"}
)
_FORBIDDEN_INFRASTRUCTURE_IMPORTS: frozenset[str] = frozenset({"mcp", "starlette", "app.mcp"})
_FORBIDDEN_MCP_IMPORTS: frozenset[str] = frozenset({"httpx", "app.infrastructure"})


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
            if node.level == 0:
                if node.module:
                    add(node.module)
                    for alias in node.names:
                        add(f"{node.module}.{alias.name}")
                continue
            base = package[: len(package) - (node.level - 1)]
            if node.module:
                add(".".join([*base, node.module]))
            else:
                for alias in node.names:
                    add(".".join([*base, alias.name]))
    return found


def _matches_forbidden(imports: set[str], forbidden: frozenset[str]) -> set[str]:
    return {imp for imp in imports if any(imp == f or imp.startswith(f"{f}.") for f in forbidden)}


def find_domain_violations(source: str, package: list[str]) -> set[str]:
    """`domain` só importa biblioteca padrão e `app.domain` (D-38: sem `mcp` nem `httpx`)."""
    imports = _imports_in_source(source, package)
    violations: set[str] = set()
    for imp in imports:
        if imp.split(".")[0] in sys.stdlib_module_names:
            continue
        if imp in ("app", "app.domain") or imp.startswith("app.domain."):
            continue
        violations.add(imp)
    return violations


def find_application_violations(source: str, package: list[str]) -> set[str]:
    """`application` não importa `httpx`, `mcp`, `starlette`, `infrastructure` nem `mcp`."""
    return _matches_forbidden(_imports_in_source(source, package), _FORBIDDEN_APPLICATION_IMPORTS)


def find_infrastructure_violations(source: str, package: list[str]) -> set[str]:
    """`infrastructure` não importa `mcp`, `starlette` nem `app.mcp`."""
    return _matches_forbidden(
        _imports_in_source(source, package), _FORBIDDEN_INFRASTRUCTURE_IMPORTS
    )


def find_mcp_layer_violations(source: str, package: list[str]) -> set[str]:
    """`mcp` (adaptador FastMCP) não importa `httpx` nem `app.infrastructure`."""
    return _matches_forbidden(_imports_in_source(source, package), _FORBIDDEN_MCP_IMPORTS)


def test_camada_domain_sem_dependencias_externas_d38() -> None:
    files = list((APP_DIR / "domain").rglob("*.py"))
    assert files
    for path in files:
        violations = find_domain_violations(path.read_text(encoding="utf-8"), _package_of(path))
        assert not violations, f"Violação em {path.relative_to(APP_DIR.parent)}: {violations}"


def test_camada_application_isolada_de_httpx_e_mcp_d38() -> None:
    files = list((APP_DIR / "application").rglob("*.py"))
    assert files
    for path in files:
        violations = find_application_violations(
            path.read_text(encoding="utf-8"), _package_of(path)
        )
        assert not violations, f"Violação em {path.relative_to(APP_DIR.parent)}: {violations}"


def test_camada_infrastructure_nao_importa_mcp_d38() -> None:
    files = list((APP_DIR / "infrastructure").rglob("*.py"))
    assert files
    for path in files:
        violations = find_infrastructure_violations(
            path.read_text(encoding="utf-8"), _package_of(path)
        )
        assert not violations, f"Violação em {path.relative_to(APP_DIR.parent)}: {violations}"


def test_camada_mcp_nao_importa_httpx_nem_infrastructure_d38() -> None:
    files = list((APP_DIR / "mcp").rglob("*.py"))
    assert files
    for path in files:
        violations = find_mcp_layer_violations(path.read_text(encoding="utf-8"), _package_of(path))
        assert not violations, f"Violação em {path.relative_to(APP_DIR.parent)}: {violations}"


def test_autotestes_introduzir_import_proibido_faz_regra_falhar() -> None:
    """Prova negativa (issue #28, D-24): qualquer import proibido em cada camada é capturado."""
    assert "httpx" in find_domain_violations("import httpx\n", ["app", "domain"])
    assert "mcp" in find_domain_violations(
        "from mcp.server.fastmcp import FastMCP\n", ["app", "domain"]
    )
    assert any(
        v.startswith("app.infrastructure")
        for v in find_application_violations(
            "from app.infrastructure.study_api_client import HttpxStudyApiClient\n",
            ["app", "application"],
        )
    )
    assert "httpx" in find_application_violations("import httpx\n", ["app", "application"])
    assert "mcp" in find_infrastructure_violations("import mcp\n", ["app", "infrastructure"])
    assert "httpx" in find_mcp_layer_violations("import httpx\n", ["app", "mcp"])
    assert any(
        v.startswith("app.infrastructure")
        for v in find_mcp_layer_violations(
            "from app.infrastructure import study_api_client\n", ["app", "mcp"]
        )
    )
