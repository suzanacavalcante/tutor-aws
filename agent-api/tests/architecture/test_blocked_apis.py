"""Fitness function: `app/` não usa as APIs do LangChain e do LangGraph com aviso aceito.

Segunda camada além do bloqueio em execução (`dependency_guard.py`). É análise por nome:
`getattr` com string montada em execução escapa.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[2] / "app"

_FORBIDDEN_MODULES = (
    "langchain_openai",  # PYSEC-2026-2562
    "langchain_core.prompts.loading",  # PYSEC-2026-2193
    "langchain.prompts.loading",  # PYSEC-2026-2193
    "langchain.chains.loading",  # PYSEC-2026-2192
    "langchain.agents.loading",  # PYSEC-2026-2192
    "langchain.agents.middleware",  # PYSEC-2026-2192
    "langchain_anthropic.middleware",  # PYSEC-2026-2192
    "langgraph_sdk",  # PYSEC-2026-2194, PYSEC-2026-2575, PYSEC-2026-4240 (#33)
    "langgraph.checkpoint",  # PYSEC-2026-83, PYSEC-2026-2573, PYSEC-2026-2574 (#33)
    "langgraph.cache",  # PYSEC-2026-2574 (#33)
    "langgraph.pregel.remote",  # cliente do langgraph_sdk (#33)
)
_FORBIDDEN_NAMES = frozenset(
    {
        "load_prompt",
        "load_prompt_from_config",
        "load_chain",
        "load_chain_from_config",
        "load_agent",
        "load_agent_from_config",
        "split_text_from_url",  # PYSEC-2026-77
        "get_num_tokens_from_messages",
        "checkpointer",  # PYSEC-2026-83, PYSEC-2026-2573 (#33)
        "CachePolicy",  # PYSEC-2026-2574 (#33)
        "cache_policy",
    }
)
# `cache` é nome comum: só é proibido como argumento de quem monta um grafo.
_GRAPH_BUILDERS = frozenset({"compile", "entrypoint", "create_react_agent", "Pregel"})


def _is_forbidden_module(name: str) -> bool:
    return any(name == m or name.startswith(f"{m}.") for m in _FORBIDDEN_MODULES)


def find_blocked_api_uses(source: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        modules: list[str] = []
        names: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.Attribute):
            names = [node.attr]
        elif isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, ast.Call):
            function = node.func
            called = getattr(function, "attr", getattr(function, "id", None))
            names = [k.arg for k in node.keywords if k.arg]
            if called in _GRAPH_BUILDERS and "cache" in names:
                found.add("cache")
            if called in ("import_module", "__import__"):
                modules = [
                    a.value
                    for a in node.args
                    if isinstance(a, ast.Constant) and isinstance(a.value, str)
                ]
        found.update(m for m in modules if _is_forbidden_module(m))
        found.update(n for n in names if n in _FORBIDDEN_NAMES)
    return found


def test_app_nao_usa_apis_bloqueadas() -> None:
    for path in APP_DIR.rglob("*.py"):
        assert not find_blocked_api_uses(path.read_text(encoding="utf-8")), path


@pytest.mark.parametrize(
    "source",
    [
        "import langchain_openai\n",
        "from langchain_openai import ChatOpenAI\n",
        "from langchain_core.prompts import load_prompt\n",
        "from langchain_core.prompts import loading\n",
        "import langchain.chains.loading as l\n",
        "from langchain.agents import load_agent as carregar\n",
        "from langchain.agents.middleware import FilesystemFileSearchMiddleware\n",
        "from langchain_anthropic.middleware import anthropic_tools\n",
        "prompts.load_prompt_from_config({})\n",
        "load_chain('x.json')\n",
        "splitter.split_text_from_url(url)\n",
        "llm.get_num_tokens_from_messages(m)\n",
        "importlib.import_module('langchain_openai')\n",
        "from langgraph_sdk import get_client\n",
        "import langgraph_sdk.auth\n",
        "from langgraph.pregel.remote import RemoteGraph\n",
        "from langgraph.checkpoint.memory import InMemorySaver\n",
        "from langgraph import checkpoint\n",
        "from langgraph.cache.memory import InMemoryCache\n",
        "builder.compile(checkpointer=saver)\n",
        "builder.compile(cache=store)\n",
        "entrypoint(cache=store)\n",
        "graph.checkpointer = saver\n",
        "from langgraph.types import CachePolicy\n",
        "builder.add_node('a', f, cache_policy=policy)\n",
    ],
)
def test_autoteste_acusa_uso_bloqueado(source: str) -> None:
    assert find_blocked_api_uses(source)


@pytest.mark.parametrize(
    "source",
    [
        "from langchain_core.runnables import RunnableLambda\n",
        "from langchain_core.prompts import ChatPromptTemplate\n",
        "from langchain_anthropic import ChatAnthropic\n",
        "splitter.split_text(html)\n",
        "from langgraph.graph import END, START, StateGraph\n",
        "builder.compile()\n",
        "Settings(cache=True)\n",
    ],
)
def test_autoteste_aceita_uso_normal(source: str) -> None:
    assert not find_blocked_api_uses(source)
