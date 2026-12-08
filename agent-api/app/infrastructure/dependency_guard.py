"""Bloqueia funções do LangChain 0.3 e do LangGraph 0.6 com aviso aceito (#31, #33).

A linha 0.3 é exigida pelo SDK v2 do Langfuse e as correções só existem na 1.x; o projeto não
precisa de nenhuma dessas funções, então elas passam a levantar erro
(`docs/debito-tecnico.md`). É defesa contra uso acidental, não sandbox.

Nada pesado é importado aqui: cada módulo é ajustado quando (e se) alguém o importar.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec
from types import ModuleType
from typing import Any

# módulo -> (aviso, atributos). Os privados são o caminho que as funções públicas usam por
# dentro: bloqueá-los alcança referências guardadas antes do bloqueio.
_BLOCKED: dict[str, tuple[str, tuple[str, ...]]] = {
    "langchain_core.prompts.loading": (
        "PYSEC-2026-2193",
        (
            "load_prompt",
            "load_prompt_from_config",
            "_load_prompt_from_file",
            "_load_template",
            "_load_examples",
        ),
    ),
    "langchain.chains.loading": (
        "PYSEC-2026-2192",
        ("load_chain", "load_chain_from_config", "_load_chain_from_file"),
    ),
    "langchain.agents.loading": (
        "PYSEC-2026-2192",
        ("load_agent", "load_agent_from_config", "_load_agent_from_file"),
    ),
    "langchain_text_splitters.html": (
        "PYSEC-2026-77",
        ("HTMLHeaderTextSplitter.split_text_from_url",),
    ),
    "langchain_openai.chat_models.base": (
        "PYSEC-2026-2562",
        ("BaseChatOpenAI.get_num_tokens_from_messages", "_url_to_size"),
    ),
    # único ponto de leitura de checkpoint e de cache; o grafo sem eles não passa por aqui
    "langgraph.checkpoint.serde.jsonplus": (
        "PYSEC-2026-83, PYSEC-2026-2573, PYSEC-2026-2574",
        ("JsonPlusSerializer.loads_typed",),
    ),
    "langgraph_sdk.client": (
        "PYSEC-2026-2194, PYSEC-2026-2575, PYSEC-2026-4240",
        ("LangGraphClient.__init__", "SyncLangGraphClient.__init__"),
    ),
    "langgraph_sdk.auth": ("PYSEC-2026-4240", ("Auth.__init__",)),
}

# O LangGraph precisa de `Pregel` para rodar o grafo: só a persistência é recusada. Todo grafo
# (`StateGraph.compile`, `entrypoint`, `copy`) passa por este construtor.
_PREGEL_MODULE = "langgraph.pregel.main"
_PREGEL_ADVISORY = "PYSEC-2026-83, PYSEC-2026-2573, PYSEC-2026-2574"


class BlockedDependencyError(RuntimeError):
    """Chamada a uma função de biblioteca bloqueada por vulnerabilidade conhecida."""


def _blocked(qualified_name: str, advisory: str) -> Callable[..., Any]:
    def raise_blocked(*_args: Any, **_kwargs: Any) -> Any:
        raise BlockedDependencyError(
            f"{qualified_name} está bloqueada na agent-api ({advisory}); "
            "ver docs/debito-tecnico.md."
        )

    return raise_blocked


def _rebind_aliases(original: Any, replacement: Any) -> None:
    """Troca os nomes que já apontavam para a função (`from x import y`, reexportações)."""
    for module in list(sys.modules.values()):
        namespace = getattr(module, "__dict__", {})
        for name, value in list(namespace.items()):
            if value is original:
                namespace[name] = replacement


def _refuse_persistence(pregel: type) -> None:
    original = pregel.__init__

    def init_without_persistence(self: Any, *args: Any, **kwargs: Any) -> None:
        saver = kwargs.get("checkpointer")
        # False desliga a persistência; True a herda do grafo pai
        persists = saver is not None and saver is not False
        if persists or kwargs.get("cache") is not None:
            _blocked("Montagem de grafo LangGraph com checkpointer ou cache", _PREGEL_ADVISORY)()
        original(self, *args, **kwargs)

    pregel.__init__ = init_without_persistence  # type: ignore[misc]


def _patch(module: ModuleType) -> None:
    if module.__name__ == _PREGEL_MODULE:
        _refuse_persistence(module.Pregel)
        return
    advisory, paths = _BLOCKED[module.__name__]
    for path in paths:
        *parents, name = path.split(".")
        owner: Any = module
        for parent in parents:
            owner = getattr(owner, parent, None)
        original = getattr(owner, name, None)
        if original is None:
            continue
        replacement = _blocked(f"{module.__name__}.{path}", advisory)
        setattr(owner, name, replacement)
        if owner is module:
            _rebind_aliases(original, replacement)


_TARGETS = (*_BLOCKED, _PREGEL_MODULE)


class _PatchOnImport(MetaPathFinder):
    """Aplica o bloqueio logo depois que o módulo alvo é executado."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        if fullname not in _TARGETS:
            return None
        for finder in sys.meta_path:
            if finder is self or not hasattr(finder, "find_spec"):
                continue
            spec = finder.find_spec(fullname, path, target)
            if spec is None or spec.loader is None:
                continue
            execute = spec.loader.exec_module

            def execute_and_patch(module: ModuleType, _execute: Any = execute) -> None:
                _execute(module)
                _patch(module)

            spec.loader.exec_module = execute_and_patch  # type: ignore[method-assign]
            return spec
        return None


def install() -> None:
    """Idempotente. Pacote ausente simplesmente nunca é ajustado."""
    if any(type(finder).__name__ == _PatchOnImport.__name__ for finder in sys.meta_path):
        return
    sys.meta_path.insert(0, _PatchOnImport())
    for name in _TARGETS:
        if name in sys.modules:
            _patch(sys.modules[name])
