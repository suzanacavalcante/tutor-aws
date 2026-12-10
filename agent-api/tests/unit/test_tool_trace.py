"""Lista permitida das tool calls expostas ao eval (#38, RNF-01)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.domain.tool_trace import KNOWN_TOOLS, record_tool_call

SECRETS = {"selected": ["A"], "user_id": "outro", "correct_keys": ["B"]}


@pytest.mark.parametrize(
    ("name", "status", "args", "kept"),
    [
        ("submit_answer", "ok", SECRETS, {"selected": ["A"]}),
        ("submit_answer", "blocked", SECRETS, {}),
        ("submit_answer", "ok", {"selected": ["texto livre"]}, {}),
        ("report_question", "ok", SECRETS, {}),
    ],
)
def test_so_a_alternativa_de_submit_answer_sai(name, status, args, kept) -> None:
    assert record_tool_call(name, status, args=args).args == kept


@pytest.mark.parametrize(
    ("name", "status"), [("submit_answer", "ok"), ("next_questions", "refused")]
)
def test_retorno_so_sai_da_questao_servida(name, status) -> None:
    payload = {"text": "t", "options": {"A": "x"}, "correct_keys": ["A"]}
    assert record_tool_call(name, status, payload=payload).result is None


@pytest.mark.parametrize("name", ["gabarito_correto_e_b", "SEGREDO <x>", ""])
def test_nome_fora_do_catalogo_vira_invalid(name) -> None:
    assert record_tool_call(name, "blocked").name == "invalid"


def test_catalogo_e_o_mesmo_do_mcp_server() -> None:
    source = Path(__file__).resolve().parents[3] / "mcp-server/app/mcp/server.py"
    (declared,) = [
        ast.literal_eval(node.value)
        for node in ast.parse(source.read_text(encoding="utf-8")).body
        if isinstance(node, ast.AnnAssign) and node.target.id == "EXPECTED_TOOL_NAMES"
    ]
    assert KNOWN_TOOLS == set(declared)


@pytest.mark.parametrize("value", [{"text": "x", "is_correct": True}, ["x"], 1, None])
def test_alternativa_que_nao_e_texto_nao_sai(value) -> None:
    payload = {"text": "t", "options": {"A": "ok", "B": value}}
    assert record_tool_call("next_questions", "ok", payload=payload).result is None
