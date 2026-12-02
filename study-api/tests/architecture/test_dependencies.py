"""Fitness functions de arquitetura Clean/Hexagonal e pureza do domínio (issue #24).

Cobre ADR-0008, D-23, D-24, RF-13, RNF-15, RNF-22, INV-41, INV-42 e INV-43:
- Regras 1 a 3 de dependência entre camadas (análise de imports via `ast`).
- Pureza de `app/domain/rules.py` (sem I/O, sem relógio global, sem `random` global).
- Declaração obrigatória de `response_model` em todo endpoint.
- Autotestes provando que introduzir uma violação em cada regra faz o teste falhar.
"""

import ast
import sys
from pathlib import Path
from typing import Any, get_args, get_origin

import pytest
from fastapi import FastAPI
from fastapi.datastructures import DefaultPlaceholder
from fastapi.routing import APIRoute
from pydantic import BaseModel

from app.main import create_app

APP_DIR = Path(__file__).resolve().parents[2] / "app"

_FORBIDDEN_APPLICATION_IMPORTS: frozenset[str] = frozenset(
    {
        "fastapi",
        "sqlalchemy",
        "app.infrastructure",
        "app.api",
    }
)

_FORBIDDEN_RULES_IO_MODULES: frozenset[str] = frozenset(
    {
        "io",
        "os",
        "sys",
        "pathlib",
        "socket",
        "http",
        "urllib",
        "subprocess",
        "logging",
        "sqlite3",
        "json",
        "time",
        "shutil",
        "tempfile",
    }
)

_FORBIDDEN_RULES_BUILTINS: frozenset[str] = frozenset({"open", "print", "input"})

_FORBIDDEN_GLOBAL_CLOCK_CALLS: frozenset[tuple[str, str]] = frozenset(
    {
        ("datetime", "now"),
        ("datetime", "utcnow"),
        ("datetime", "today"),
        ("date", "today"),
    }
)

_FORBIDDEN_GLOBAL_RANDOM_FUNCS: frozenset[str] = frozenset(
    {
        "random",
        "randint",
        "randrange",
        "choice",
        "choices",
        "shuffle",
        "sample",
        "seed",
        "uniform",
    }
)


def _package_of(path: Path, root: Path = APP_DIR.parent) -> list[str]:
    """Pacote do arquivo: app/domain/x.py e app/domain/__init__.py -> ["app", "domain"]."""
    parts = list(path.relative_to(root).with_suffix("").parts)
    return parts[:-1]


def _imports_in_source(source: str, package: list[str]) -> set[str]:
    """Módulos importados, com imports relativos resolvidos a partir do pacote do arquivo."""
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
                continue
            base = package[: len(package) - (node.level - 1)]
            if node.module:
                add(".".join([*base, node.module]))
            else:
                for alias in node.names:
                    add(".".join([*base, alias.name]))
    return found


def _imports_in_file(path: Path) -> set[str]:
    return _imports_in_source(path.read_text(encoding="utf-8"), _package_of(path))


def _permitido_no_domain(imp: str) -> bool:
    if imp.split(".")[0] in sys.stdlib_module_names:
        return True
    return imp in ("app", "app.domain") or imp.startswith("app.domain.")


def find_domain_violations(source: str, package: list[str]) -> set[str]:
    """Regra 1 (INV-41, D-23): `domain` só importa biblioteca padrão e `app.domain`."""
    imports = _imports_in_source(source, package)
    return {imp for imp in imports if not _permitido_no_domain(imp)}


def find_application_violations(source: str, package: list[str]) -> set[str]:
    """Regra 2: `application` não importa `fastapi`, `sqlalchemy`, `infrastructure` nem `api`."""
    imports = _imports_in_source(source, package)
    return {
        imp
        for imp in imports
        if any(imp == p or imp.startswith(f"{p}.") for p in _FORBIDDEN_APPLICATION_IMPORTS)
    }


def find_api_violations(source: str, package: list[str], filename: str) -> set[str]:
    """Regra 3 (sentido api -> infra): `api` não importa `infrastructure` fora de `dependencies`."""
    if filename == "dependencies.py":
        return set()
    imports = _imports_in_source(source, package)
    return {
        imp
        for imp in imports
        if imp == "app.infrastructure" or imp.startswith("app.infrastructure.")
    }


def find_infrastructure_violations(source: str, package: list[str]) -> set[str]:
    """Regra 3 (sentido infra -> api): `infrastructure` não importa `app.api`."""
    imports = _imports_in_source(source, package)
    return {imp for imp in imports if imp == "app.api" or imp.startswith("app.api.")}


def find_rules_purity_violations(source: str) -> list[str]:
    """Pureza de `rules.py` (INV-42, RNF-15): sem I/O, sem relógio global, sem `random` global."""
    tree = ast.parse(source)
    violations: list[str] = []

    imports = _imports_in_source(source, ["app", "domain"])
    for mod in sorted(imports):
        if mod.split(".")[0] in _FORBIDDEN_RULES_IO_MODULES:
            violations.append(f"import de I/O proibido: {mod}")

    # `from random import shuffle` etc.
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "random":
            for alias in node.names:
                if alias.name in _FORBIDDEN_GLOBAL_RANDOM_FUNCS:
                    violations.append(f"import global de random proibido: random.{alias.name}")

        if not isinstance(node, ast.Call):
            continue

        func = node.func
        if isinstance(func, ast.Name):
            if func.id in _FORBIDDEN_RULES_BUILTINS:
                violations.append(f"chamada de I/O proibida: {func.id}()")
            elif func.id == "Random" and not node.args and not node.keywords:
                violations.append("Random() sem seed explícita")
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            pair = (func.value.id, func.attr)
            if pair in _FORBIDDEN_GLOBAL_CLOCK_CALLS:
                violations.append(f"chamada de relógio global proibida: {pair[0]}.{pair[1]}()")
            elif func.value.id == "random" and func.attr in _FORBIDDEN_GLOBAL_RANDOM_FUNCS:
                violations.append(f"chamada global de random proibida: random.{func.attr}()")
            elif func.value.id == "random" and func.attr == "Random":
                if not node.args and not node.keywords:
                    violations.append("random.Random() sem seed explícita")

    return violations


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


def _is_pydantic_response_model(model: Any) -> bool:
    if model is None or isinstance(model, DefaultPlaceholder):
        return False
    if isinstance(model, type) and issubclass(model, BaseModel):
        return True
    if get_origin(model) is list:
        args = get_args(model)
        return len(args) == 1 and isinstance(args[0], type) and issubclass(args[0], BaseModel)
    return False


def find_routes_without_response_model(app: FastAPI) -> list[str]:
    """INV-43 / RF-13: retorna caminhos de rotas da API sem `response_model` Pydantic."""
    api_routes = _collect_api_routes(list(app.routes))
    return [
        route.path for route in api_routes if not _is_pydantic_response_model(route.response_model)
    ]


# --- Fitness functions sobre o código real da study-api -------------------------------


def test_domain_so_importa_stdlib_e_o_proprio_domain() -> None:
    """Regra 1 (INV-41, D-23): `app/domain` usa só biblioteca padrão e `app.domain`."""
    for py_file in (APP_DIR / "domain").rglob("*.py"):
        violacoes = find_domain_violations(
            py_file.read_text(encoding="utf-8"), _package_of(py_file)
        )
        assert not violacoes, f"{py_file.name} importou módulos fora da permissão: {violacoes}"


def test_application_nao_importa_framework_nem_bordas() -> None:
    """Regra 2: `application` não importa `fastapi`, `sqlalchemy`, `infrastructure` nem `api`."""
    for py_file in (APP_DIR / "application").rglob("*.py"):
        violacoes = find_application_violations(
            py_file.read_text(encoding="utf-8"), _package_of(py_file)
        )
        assert not violacoes, f"{py_file.name} importou módulos proibidos: {violacoes}"


def test_api_nao_importa_infrastructure_fora_de_dependencies() -> None:
    """Regra 3 (api -> infra): apenas `api/dependencies.py` pode importar `infrastructure`."""
    for py_file in (APP_DIR / "api").rglob("*.py"):
        violacoes = find_api_violations(
            py_file.read_text(encoding="utf-8"), _package_of(py_file), py_file.name
        )
        assert not violacoes, f"{py_file.name} importou infrastructure diretamente: {violacoes}"


def test_infrastructure_nao_importa_api() -> None:
    """Regra 3 (infra -> api): `infrastructure` nunca importa `api`."""
    for py_file in (APP_DIR / "infrastructure").rglob("*.py"):
        violacoes = find_infrastructure_violations(
            py_file.read_text(encoding="utf-8"), _package_of(py_file)
        )
        assert not violacoes, f"{py_file.name} importou api diretamente: {violacoes}"


def test_rules_py_puro_sem_io_relogio_ou_random_global() -> None:
    """INV-42 / RNF-15: `app/domain/rules.py` é puro (`now` e `seed` injetados)."""
    rules_path = APP_DIR / "domain" / "rules.py"
    violacoes = find_rules_purity_violations(rules_path.read_text(encoding="utf-8"))
    assert not violacoes, f"Violações de pureza em rules.py: {violacoes}"


def test_todo_endpoint_declara_response_model() -> None:
    """INV-43 / RF-13: todo endpoint da `study-api` declara `response_model` explícito."""
    app = create_app()
    assert _collect_api_routes(list(app.routes))
    missing = find_routes_without_response_model(app)
    assert not missing, f"Rotas sem response_model: {missing}"


# --- Autotestes: provam que cada fitness function falha diante de violação real -------


@pytest.mark.parametrize(
    "bad_source",
    [
        "import fastapi\n",
        "from sqlalchemy import select\n",
        "import pydantic\n",
        "from app.application.ports import Clock\n",
        "from ..api import schemas\n",
    ],
)
def test_autoteste_regra_1_detecta_import_proibido_no_domain(bad_source: str) -> None:
    assert find_domain_violations(bad_source, ["app", "domain"])


@pytest.mark.parametrize(
    "bad_source",
    [
        "from fastapi import HTTPException\n",
        "import sqlalchemy\n",
        "from app.infrastructure.db import init_db\n",
        "from ..api.schemas import UserOut\n",
    ],
)
def test_autoteste_regra_2_detecta_import_proibido_na_application(bad_source: str) -> None:
    assert find_application_violations(bad_source, ["app", "application"])


def test_autoteste_regra_3_detecta_acoplamento_api_e_infrastructure() -> None:
    assert find_api_violations(
        "from app.infrastructure.db import init_db\n", ["app", "api", "routers"], "users.py"
    )
    assert not find_api_violations(
        "from app.infrastructure.db import init_db\n", ["app", "api"], "dependencies.py"
    )
    assert find_infrastructure_violations(
        "from app.api.schemas import UserOut\n", ["app", "infrastructure"]
    )
    assert find_infrastructure_violations("from ..api import schemas\n", ["app", "infrastructure"])


@pytest.mark.parametrize(
    "impure_source",
    [
        "from datetime import datetime\nx = datetime.now()\n",
        "from datetime import date\nx = date.today()\n",
        "import random\nrandom.shuffle([1, 2])\n",
        "from random import Random\nrng = Random()\n",
        "from random import choice\nchoice([1, 2])\n",
        "import os\n",
        "open('x.txt')\n",
    ],
)
def test_autoteste_pureza_rules_detecta_io_e_estado_global(impure_source: str) -> None:
    assert find_rules_purity_violations(impure_source)


def test_autoteste_response_model_detecta_rota_sem_contrato() -> None:
    bad_app = FastAPI()

    @bad_app.get("/sem-anotacao")
    def _sem_anotacao():  # type: ignore[no-untyped-def]
        return {"ok": "nao"}

    @bad_app.get("/dict-cru")
    def _dict_cru() -> dict[str, str]:
        return {"ok": "nao"}

    assert find_routes_without_response_model(bad_app) == ["/sem-anotacao", "/dict-cru"]
