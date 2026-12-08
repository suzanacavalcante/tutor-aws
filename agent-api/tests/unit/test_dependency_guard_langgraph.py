"""Bloqueio de checkpointer, cache e `langgraph_sdk` (#33, débito técnico).

Chama as bibliotecas reais instaladas.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict

import pytest
from langgraph.cache.memory import InMemoryCache
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.func import entrypoint
from langgraph.graph import END, START, StateGraph
from langgraph_sdk import Auth, get_client, get_sync_client

from app.infrastructure.dependency_guard import BlockedDependencyError

AGENT_API = Path(__file__).resolve().parents[2]


class _State(TypedDict):
    value: int


def _builder() -> StateGraph:
    builder: StateGraph = StateGraph(_State)
    builder.add_node("soma", lambda state: {"value": state["value"] + 1})
    builder.add_edge(START, "soma")
    builder.add_edge("soma", END)
    return builder


@pytest.mark.parametrize(
    "build",
    [
        lambda: _builder().compile(checkpointer=InMemorySaver()),
        lambda: _builder().compile(InMemorySaver()),
        lambda: _builder().compile(checkpointer=True),
        lambda: _builder().compile(cache=InMemoryCache()),
        lambda: _builder().compile().copy(update={"checkpointer": InMemorySaver()}),
        lambda: entrypoint(checkpointer=InMemorySaver())(lambda value: value),
        lambda: entrypoint(cache=InMemoryCache())(lambda value: value),
    ],
    ids=[
        "checkpointer",
        "checkpointer-posicional",
        "checkpointer-true",
        "cache",
        "copy",
        "entrypoint-checkpointer",
        "entrypoint-cache",
    ],
)
def test_grafo_com_checkpointer_ou_cache_e_recusado(build: Callable[[], Any]) -> None:
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-2574"):
        build()


@pytest.mark.parametrize("options", [{}, {"checkpointer": False}, {"checkpointer": None}])
def test_grafo_sem_persistencia_continua_funcionando(options: dict[str, Any]) -> None:
    assert _builder().compile(**options).invoke({"value": 1}) == {"value": 2}


def test_desserializacao_de_checkpoint_e_cache_bloqueada() -> None:
    serializer = JsonPlusSerializer(pickle_fallback=True)
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-2573"):
        serializer.loads_typed(serializer.dumps_typed({"a": 1}))


@pytest.mark.parametrize(
    "call",
    [
        lambda: get_client(url="http://127.0.0.1:1"),
        lambda: get_sync_client(url="http://127.0.0.1:1"),
        Auth,
    ],
    ids=["get_client", "get_sync_client", "Auth"],
)
def test_clientes_e_auth_do_sdk_bloqueados(call: Callable[[], Any]) -> None:
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-4240"):
        call()


def test_referencias_do_langgraph_carregadas_antes_do_app_sao_bloqueadas() -> None:
    script = """
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
        from langgraph.graph import StateGraph
        from langgraph_sdk import Auth, get_client

        import app
        from app.infrastructure.dependency_guard import BlockedDependencyError

        builder = StateGraph(dict)
        builder.add_node("a", lambda state: state)
        builder.set_entry_point("a")
        for call in (
            lambda: builder.compile(checkpointer=InMemorySaver()),
            lambda: JsonPlusSerializer().loads_typed(("null", b"")),
            lambda: get_client(url="http://127.0.0.1:1"),
            Auth,
        ):
            try:
                call()
            except BlockedDependencyError:
                continue
            raise AssertionError("passou sem bloqueio")
        """
    prelude = f"import sys\nsys.path.insert(0, {str(AGENT_API)!r})\n"
    completed = subprocess.run(
        [sys.executable, "-c", prelude + textwrap.dedent(script)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
