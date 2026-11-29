"""Testes iniciais da regra de dependência Clean/Hexagonal (ADR-0008, D-23, INV-41, RF-13).

A suíte completa de fitness functions (incluindo varredura anti-vazamento de schemas)
será ampliada na F1-14 (#24).
"""

import ast
import sys
from pathlib import Path

from fastapi.routing import APIRoute

from app.main import create_app

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def _package_of(path: Path) -> list[str]:
    """Pacote do arquivo: app/domain/x.py e app/domain/__init__.py -> ["app", "domain"]."""
    parts = list(path.relative_to(APP_DIR.parent).with_suffix("").parts)
    return parts[:-1]


def _imports_in_file(path: Path) -> set[str]:
    """Módulos importados, com imports relativos resolvidos a partir do pacote do arquivo."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = _package_of(path)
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
                continue
            base = package[: len(package) - (node.level - 1)]
            if node.module:
                add(".".join([*base, node.module]))
            else:
                # `from .. import api` importa o submódulo `api` do pacote base.
                for alias in node.names:
                    add(".".join([*base, alias.name]))
    return found


def _permitido_no_domain(imp: str) -> bool:
    if imp.split(".")[0] in sys.stdlib_module_names:
        return True
    # "app" sozinho aparece como raiz de "app.domain.*"; o nome completo é checado à parte.
    return imp in ("app", "app.domain") or imp.startswith("app.domain.")


def test_domain_so_importa_stdlib_e_o_proprio_domain() -> None:
    """Regra 1 como lista de permissão: biblioteca padrão e `app.domain`."""
    for py_file in (APP_DIR / "domain").rglob("*.py"):
        imports = _imports_in_file(py_file)
        violacoes = {imp for imp in imports if not _permitido_no_domain(imp)}
        assert not violacoes, f"{py_file.name} importou módulos fora da permissão: {violacoes}"


def test_application_nao_importa_framework_nem_bordas() -> None:
    proibidos = {
        "fastapi",
        "sqlalchemy",
        "app.infrastructure",
        "app.api",
    }
    for py_file in (APP_DIR / "application").rglob("*.py"):
        imports = _imports_in_file(py_file)
        violacoes = {
            imp for imp in imports if any(imp == p or imp.startswith(f"{p}.") for p in proibidos)
        }
        assert not violacoes, f"{py_file.name} importou módulos proibidos: {violacoes}"


def test_api_nao_importa_infrastructure_fora_de_dependencies() -> None:
    for py_file in (APP_DIR / "api").rglob("*.py"):
        if py_file.name == "dependencies.py":
            continue
        imports = _imports_in_file(py_file)
        violacoes = {
            imp
            for imp in imports
            if imp == "app.infrastructure" or imp.startswith("app.infrastructure.")
        }
        assert not violacoes, f"{py_file.name} importou infrastructure diretamente: {violacoes}"


def test_infrastructure_nao_importa_api() -> None:
    for py_file in (APP_DIR / "infrastructure").rglob("*.py"):
        imports = _imports_in_file(py_file)
        violacoes = {imp for imp in imports if imp == "app.api" or imp.startswith("app.api.")}
        assert not violacoes, f"{py_file.name} importou api diretamente: {violacoes}"


def _collect_api_routes(routes: list[object]) -> list[APIRoute]:
    collected: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            collected.append(route)
        elif hasattr(route, "routes"):
            collected.extend(_collect_api_routes(list(route.routes)))
        elif hasattr(route, "original_router") and hasattr(route.original_router, "routes"):
            collected.extend(_collect_api_routes(list(route.original_router.routes)))
    return collected


def test_todo_endpoint_declara_response_model() -> None:
    app = create_app()
    api_routes = _collect_api_routes(list(app.routes))
    assert api_routes
    for route in api_routes:
        assert route.response_model is not None, f"Rota {route.path} sem response_model"
