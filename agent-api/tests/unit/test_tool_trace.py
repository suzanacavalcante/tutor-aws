"""Lista permitida das tool calls expostas ao eval (#38, RNF-01)."""

from __future__ import annotations

import pytest

from app.domain.tool_trace import record_tool_call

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
