"""Bloqueia as funções do LangChain 0.3 com aviso aceito (#31, `docs/debito-tecnico.md`).

A linha 0.3 é exigida pelo SDK v2 do Langfuse e as correções só existem na 1.x; o projeto não
precisa de nenhuma dessas funções, então elas passam a levantar erro. É defesa contra uso
acidental, não sandbox.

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
}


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


def _patch(module: ModuleType) -> None:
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


class _PatchOnImport(MetaPathFinder):
    """Aplica o bloqueio logo depois que o módulo alvo é executado."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        if fullname not in _BLOCKED:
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
    for name in _BLOCKED:
        if name in sys.modules:
            _patch(sys.modules[name])
