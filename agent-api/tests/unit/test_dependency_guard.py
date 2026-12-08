"""Bloqueio em execução das funções do LangChain com aviso aceito (#31, débito técnico).

Chama as funções reais instaladas; a única biblioteca simulada é o `langchain_openai`,
que não é dependência do projeto.
"""

from __future__ import annotations

import importlib
import json
import socket
import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.infrastructure.dependency_guard import BlockedDependencyError, install

AGENT_API = Path(__file__).resolve().parents[2]


@pytest.fixture
def prompt_file(tmp_path: Path) -> Path:
    path = tmp_path / "prompt.json"
    path.write_text(
        json.dumps({"_type": "prompt", "input_variables": [], "template": "oi"}), encoding="utf-8"
    )
    return path


def _get(module: str, name: str) -> Any:
    return getattr(importlib.import_module(module), name)


@pytest.mark.parametrize(
    ("module", "name"),
    [
        ("langchain_core.prompts.loading", "load_prompt"),
        ("langchain_core.prompts", "load_prompt"),
        ("langchain.prompts", "load_prompt"),
        ("langchain.prompts.loading", "load_prompt"),
    ],
)
def test_load_prompt_bloqueado_em_todos_os_caminhos(
    module: str, name: str, prompt_file: Path
) -> None:
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-2193"):
        _get(module, name)(prompt_file)


@pytest.mark.parametrize("module", ["langchain_core.prompts.loading", "langchain.prompts.loading"])
def test_load_prompt_from_config_bloqueado(module: str) -> None:
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-2193"):
        _get(module, "load_prompt_from_config")({"_type": "prompt", "template": "oi"})


@pytest.mark.parametrize(
    ("module", "name", "argument"),
    [
        ("langchain.chains.loading", "load_chain", "chain.json"),
        ("langchain.chains", "load_chain", "chain.json"),
        ("langchain.chains.loading", "load_chain_from_config", {"_type": "llm_chain"}),
        ("langchain.agents.loading", "load_agent", "agent.json"),
        ("langchain.agents", "load_agent", "agent.json"),
        ("langchain.agents.loading", "load_agent_from_config", {"_type": "x"}),
    ],
)
def test_carregadores_de_chain_e_agent_bloqueados(module: str, name: str, argument: Any) -> None:
    with pytest.raises(BlockedDependencyError, match="PYSEC-2026-2192"):
        _get(module, name)(argument)


@pytest.mark.parametrize("module", ["langchain_text_splitters", "langchain.text_splitter"])
def test_split_text_from_url_bloqueado_sem_abrir_conexao(module: str) -> None:
    splitter = _get(module, "HTMLHeaderTextSplitter")([("h1", "titulo")])
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(0.3)
        with pytest.raises(BlockedDependencyError, match="PYSEC-2026-77"):
            splitter.split_text_from_url(f"http://127.0.0.1:{server.getsockname()[1]}", timeout=1)
        with pytest.raises(TimeoutError):
            server.accept()


def test_install_repetido_nao_duplica_o_gancho() -> None:
    before = len(sys.meta_path)
    install()
    install()
    assert len(sys.meta_path) == before


def _run(script: str, *extra_path: Path) -> str:
    """Processo novo: a ordem dos imports é o que está em teste."""
    path = [str(AGENT_API), *map(str, extra_path)]
    prelude = f"import sys\nsys.path[:0] = {path!r}\n"
    completed = subprocess.run(
        [sys.executable, "-c", prelude + textwrap.dedent(script)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def test_importar_app_nao_importa_o_langchain() -> None:
    _run(
        """
        import app
        loaded = [m for m in sys.modules if m.split(".")[0].startswith(("langchain", "langgraph"))]
        assert not loaded, loaded
        """
    )


def test_referencias_carregadas_antes_do_app_tambem_sao_bloqueadas(tmp_path: Path) -> None:
    """Arquivos inexistentes: se algo tentar ler o disco, o erro é outro e o teste falha."""
    missing = str(tmp_path / "nao-existe.json")
    _run(
        f"""
        from langchain_core.prompts.loading import load_prompt, load_prompt_from_config
        from langchain.chains.loading import load_chain
        from langchain.agents.loading import load_agent
        from langchain_text_splitters import HTMLHeaderTextSplitter
        alias = load_prompt
        # fora do namespace de um módulo: a troca de nomes não alcança estas referências
        held = {{
            "prompt": load_prompt,
            "config": load_prompt_from_config,
            "chain": load_chain,
            "agent": load_agent,
        }}

        import app
        from app.infrastructure.dependency_guard import BlockedDependencyError

        examples = {{
            "_type": "few_shot", "examples": "nao-existe.json", "input_variables": [],
            "example_prompt": {{}}, "suffix": "", "prefix": "",
        }}
        calls = [
            lambda: alias({missing!r}),
            lambda: held["prompt"]({missing!r}),
            lambda: held["config"]({{"_type": "prompt", "template_path": "nao-existe.txt"}}),
            lambda: held["chain"]({missing!r}),
            lambda: held["agent"]({missing!r}),
            lambda: HTMLHeaderTextSplitter([("h1", "t")]).split_text_from_url("http://x"),
        ]
        for call in calls:
            try:
                call()
            except BlockedDependencyError:
                continue
            raise AssertionError("passou sem bloqueio")

        from langchain_core.prompts import loading
        for reader, args in (
            (loading._load_examples, (examples,)),
            (loading._load_template, ("template", {{}})),
        ):
            try:
                reader(*args)
            except BlockedDependencyError:
                continue
            raise AssertionError("leitor de arquivo sem bloqueio")
        """
    )


@pytest.mark.parametrize("app_first", [True, False])
def test_contagem_de_tokens_de_imagem_do_chatopenai_bloqueada(
    tmp_path: Path, app_first: bool
) -> None:
    package = tmp_path / "langchain_openai" / "chat_models"
    package.mkdir(parents=True)
    (tmp_path / "langchain_openai" / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "base.py").write_text(
        textwrap.dedent(
            """
            def _url_to_size(source):
                return (1, 1)

            class BaseChatOpenAI:
                def get_num_tokens_from_messages(self, messages):
                    return 1

            class ChatOpenAI(BaseChatOpenAI):
                pass
            """
        ),
        encoding="utf-8",
    )
    imports = [
        "import app",
        "from langchain_openai.chat_models.base import ChatOpenAI, _url_to_size",
    ]
    if not app_first:
        imports.reverse()
    _run(
        "\n".join(imports)
        + textwrap.dedent(
            """
            from app.infrastructure.dependency_guard import BlockedDependencyError

            for call in (
                lambda: ChatOpenAI().get_num_tokens_from_messages([]),
                lambda: _url_to_size("http://x"),
            ):
                try:
                    call()
                except BlockedDependencyError as exc:
                    assert "PYSEC-2026-2562" in str(exc)
                    continue
                raise AssertionError("passou sem bloqueio")
            """
        ),
        tmp_path,
    )


def test_pacote_ausente_nao_e_erro() -> None:
    missing: Callable[[str], Any] = importlib.import_module
    install()
    with pytest.raises(ModuleNotFoundError):
        missing("langchain_openai")
