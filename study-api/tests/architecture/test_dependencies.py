"""Fitness functions de arquitetura Clean/Hexagonal e pureza do domínio (issue #24).

Cobre ADR-0008, D-23, D-24, RF-13, RNF-15, RNF-22, INV-41, INV-42 e INV-43:
- Regras 1 a 3 de dependência entre camadas (análise de imports via `ast`).
- Pureza de `app/domain/rules.py` (sem I/O, sem relógio global, sem `random` global).
- Declaração obrigatória de `response_model` em todo endpoint.
- Autotestes provando que introduzir uma violação em cada regra faz o teste falhar.

Limitações conhecidas da análise estática com `ast` (registradas também no LLD):
- Imports dinâmicos (`importlib`, `__import__`) são proibidos em `rules.py` (regra de pureza),
  mas não são detectados nas regras 1 a 3, que só leem comandos `import` explícitos.
- Rota sem `response_model` explícito, mas com anotação de retorno Pydantic, é aceita: o FastAPI
  infere o `response_model` da anotação (comportamento correto, coberto por autoteste).
- `GET /mock-exams/{id}` em andamento e `/topics` não entram na varredura de JSON bruto de
  `test_anti_leak.py`; ficam cobertos só pelo contrato dos schemas.
- A pureza de `rules.py` é análise estática de nomes: proíbe `import *`, atribuir módulo importado
  a outro nome e `Random(None)`, mas não segue atribuições indiretas além de módulo (por exemplo,
  `f = obj.metodo` ou guardar um módulo em lista/dicionário/atributo); `getattr` já é proibido.
- Varredura anti-vazamento de letras: ver as limitações em `test_anti_leak.py`.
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
        "secrets",
        "uuid",
        "importlib",
    }
)

_FORBIDDEN_RULES_CALLS: frozenset[str] = frozenset(
    {"open", "print", "input", "getattr", "__import__", "eval", "exec", "compile", "os.urandom"}
)

_CLOCK_ATTRS: frozenset[str] = frozenset({"now", "today", "utcnow"})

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
                    # `from app import infrastructure` importa o submódulo `app.infrastructure`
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


def _import_aliases(tree: ast.AST) -> dict[str, str]:
    """Mapeia nome local -> nome qualificado (`import datetime as d` -> d: datetime)."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                aliases[local] = alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return aliases


def _dotted(node: ast.expr, aliases: dict[str, str]) -> str | None:
    """Nome qualificado de `a.b.c` com o primeiro segmento resolvido por alias."""
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value, aliases)
        return f"{base}.{node.attr}" if base else None
    return None


def _seed_e_none(call: ast.Call) -> bool:
    """True se a seed passada ao construtor é a constante `None` (posicional ou por keyword)."""
    valores = [*call.args[:1], *(kw.value for kw in call.keywords if kw.arg in ("x", "seed"))]
    return any(isinstance(v, ast.Constant) and v.value is None for v in valores)


def find_rules_purity_violations(source: str) -> list[str]:
    """Pureza de `rules.py` (INV-42, RNF-15): sem I/O, relógio global, `random` global ou
    imports dinâmicos. Resolve aliases e cadeias de atributo antes de comparar."""
    tree = ast.parse(source)
    aliases = _import_aliases(tree)
    violations: list[str] = []
    modulos = {
        a.asname or a.name.split(".")[0]
        for n in ast.walk(tree)
        if isinstance(n, ast.Import)
        for a in n.names
    }

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == "*" for a in node.names):
            violations.append(f"import com curinga proibido: from {node.module} import *")
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            valor = node.value
            if isinstance(valor, ast.Name) and valor.id in modulos:
                # `r = random; r.shuffle(x)` esconderia o módulo atrás de um nome novo.
                violations.append(f"atribuição de módulo importado a outro nome: {valor.id}")

    for mod in sorted(_imports_in_source(source, ["app", "domain"])):
        if mod.split(".")[0] in _FORBIDDEN_RULES_IO_MODULES:
            violations.append(f"import proibido: {mod}")

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = _dotted(func, aliases)
        sem_args = not node.args and not node.keywords
        if isinstance(func, ast.Attribute) and func.attr in _CLOCK_ATTRS:
            violations.append(f"chamada de relógio proibida: .{func.attr}()")
        elif name in _FORBIDDEN_RULES_CALLS:
            violations.append(f"chamada proibida: {name}()")
        elif name is None:
            continue
        elif name.split(".")[0] in _FORBIDDEN_RULES_IO_MODULES:
            violations.append(f"chamada de módulo proibido: {name}()")
        elif name == "random.SystemRandom":
            violations.append("random.SystemRandom() proibido (entropia do SO)")
        elif name == "random.Random":
            if sem_args:
                violations.append("random.Random() sem seed explícita")
            elif _seed_e_none(node):
                violations.append("random.Random(None) equivale a sem seed")
        elif name.startswith("random.") and name.split(".")[-1] in _FORBIDDEN_GLOBAL_RANDOM_FUNCS:
            violations.append(f"chamada global de random proibida: {name}()")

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
        "from app import infrastructure\n",
        "from app import api\n",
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
        "from app import infrastructure\n",
        "from app import api\n",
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
    assert find_api_violations(
        "from app import infrastructure\n", ["app", "api", "routers"], "users.py"
    )
    assert find_infrastructure_violations("from app import api\n", ["app", "infrastructure"])


@pytest.mark.parametrize(
    "impure_source",
    [
        "from datetime import datetime\nx = datetime.now()\n",
        "from datetime import date\nx = date.today()\n",
        "import datetime\nx = datetime.datetime.now()\n",
        "import datetime as d\nx = d.datetime.now()\n",
        "from datetime import datetime as D\nx = D.now()\n",
        "x = relogio.utcnow()\n",
        "x = obj.inner.today()\n",
        "import random\nrandom.shuffle([1, 2])\n",
        "import random as r\nr.shuffle([1, 2])\n",
        "from random import Random\nrng = Random()\n",
        "from random import Random as R\nrng = R()\n",
        "import random\nrng = random.Random()\n",
        "import random\nrng = random.SystemRandom()\n",
        "from os import *\n",
        "from random import *\n",
        "import random\nr = random\nr.shuffle([1, 2])\n",
        "import random as rnd\nr = rnd\n",
        "import random\nr: object = random\n",
        "import random\nrng = random.Random(None)\n",
        "import random\nrng = random.Random(seed=None)\n",
        "import random\nrng = random.Random(x=None)\n",
        "from random import Random\nrng = Random(None)\n",
        "from random import choice\nchoice([1, 2])\n",
        "from random import choice as c\nc([1, 2])\n",
        "import secrets\n",
        "import uuid\n",
        "import os\nos.urandom(4)\n",
        "from os import urandom\nurandom(4)\n",
        "x = getattr(obj, 'now')()\n",
        "import importlib\n",
        "m = __import__('os')\n",
        "import os\n",
        "open('x.txt')\n",
        "print('x')\n",
    ],
)
def test_autoteste_pureza_rules_detecta_io_e_estado_global(impure_source: str) -> None:
    assert find_rules_purity_violations(impure_source)


def test_autoteste_pureza_rules_aceita_codigo_puro_com_seed_e_now_injetados() -> None:
    puro = (
        "import random\n"
        "from datetime import datetime, timedelta\n"
        "def f(now: datetime, rng: random.Random) -> datetime:\n"
        "    rng.shuffle([1, 2])\n"
        "    return now + timedelta(days=1)\n"
        "def g(seed: int) -> random.Random:\n"
        "    return random.Random(seed)\n"
    )
    assert not find_rules_purity_violations(puro)


def test_autoteste_response_model_detecta_rota_sem_contrato() -> None:
    bad_app = FastAPI()

    @bad_app.get("/sem-anotacao")
    def _sem_anotacao():  # type: ignore[no-untyped-def]
        return {"ok": "nao"}

    @bad_app.get("/dict-cru")
    def _dict_cru() -> dict[str, str]:
        return {"ok": "nao"}

    assert find_routes_without_response_model(bad_app) == ["/sem-anotacao", "/dict-cru"]


def test_autoteste_response_model_aceita_anotacao_de_retorno_pydantic() -> None:
    """Sem `response_model=`, mas com `-> Modelo`, o FastAPI infere o contrato (aceito)."""

    class Saida(BaseModel):
        ok: bool

    app = FastAPI()

    @app.get("/anotada")
    def _anotada() -> Saida:
        return Saida(ok=True)

    assert find_routes_without_response_model(app) == []
