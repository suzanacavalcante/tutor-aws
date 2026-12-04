"""Testes de CLI sem rede e de isolamento arquitetural da ferramenta (ADR-0015, INV-74, RNF-03)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest

from question_drafts.cli import main
from question_drafts.exam_spec import DOMAIN_IDS, REPO_ROOT, TOPIC_IDS
from question_drafts.source_checker import SourceChecker
from tests.test_generator import SAMPLE_SOURCE_TEXT, VALID_SOURCE_URL, FakeLLM, _valid_question_dict


def test_cli_generate_review_check_sources_e_promote_stats_sem_rede(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source_file = tmp_path / "aws_doc.txt"
    source_file.write_text(SAMPLE_SOURCE_TEXT, encoding="utf-8")
    out_dir = tmp_path / "question-drafts"

    gen_llm = FakeLLM(json.dumps({"questions": [_valid_question_dict("draft-cc-001")]}))
    rc_gen = main(
        [
            "generate",
            "--domain",
            "cloud_concepts",
            "--topic",
            "cloud_benefits",
            "--source-ref",
            VALID_SOURCE_URL,
            "--count",
            "1",
            "--source-file",
            str(source_file),
            "--output-dir",
            str(out_dir),
        ],
        generator_client=gen_llm,
    )
    assert rc_gen == 0
    draft_files = list(out_dir.glob("drafts_*.json"))
    assert len(draft_files) == 1

    rev_llm = FakeLLM(json.dumps({"suspicions": []}), provider="bedrock", model="sonnet-fake")
    report_file = tmp_path / "review.md"
    rc_rev = main(
        [
            "review",
            "--drafts-file",
            str(draft_files[0]),
            "--source-file",
            str(source_file),
            "--output",
            str(report_file),
        ],
        reviewer_client=rev_llm,
    )
    assert rc_rev == 0
    assert report_file.is_file()

    # check-sources com 200 OK -> exit 0
    seed_ok = tmp_path / "seed_ok.json"
    seed_ok.write_text(
        json.dumps(
            {
                "bank_version": "2.0.0",
                "questions": [{"id": "cc-001", "source_ref": VALID_SOURCE_URL, "is_active": True}],
            }
        ),
        encoding="utf-8",
    )
    ok_checker = SourceChecker(
        http_client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200)))
    )
    assert (
        main(["check-sources", "--seed-file", str(seed_ok), "--json"], source_checker=ok_checker)
        == 0
    )

    # check-sources com 404 -> exit 1
    bad_checker = SourceChecker(
        http_client=httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(404)))
    )
    assert main(["check-sources", "--seed-file", str(seed_ok)], source_checker=bad_checker) == 1

    # promote-stats -> exit 0
    assert main(["promote-stats", "--generated", "10", "--approved", "8"]) == 0
    out = capsys.readouterr().out
    assert "8/10 (80.0%)" in out


def test_isolamento_gitignore_exam_spec_e_sem_credenciais_no_repositorio() -> None:
    # 1) /question-drafts/ está no .gitignore (ADR-0015, INV-74; sem ignorar tools/question-drafts/)
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "/question-drafts/" in gitignore.splitlines()

    # 2) Lista fechada carregada direto do exam_spec da study-api (RNF-21, D-12)
    assert len(DOMAIN_IDS) == 4
    assert len(TOPIC_IDS) == 19

    # 3) Nenhum serviço importa question_drafts e nenhuma credencial AWS no diretório da ferramenta
    for service_dir in ("study-api/app", "mcp-server/app"):
        path = REPO_ROOT / service_dir
        if path.is_dir():
            for py_file in path.rglob("*.py"):
                content = py_file.read_text(encoding="utf-8")
                assert "question_drafts" not in content, py_file

    aws_key_pattern = re.compile(r"AKIA[0-9A-Z]{16}|aws_secret_access_key\s*=", re.IGNORECASE)
    tool_dir = REPO_ROOT / "tools" / "question-drafts"
    for py_file in tool_dir.rglob("*.py"):
        if ".venv" in py_file.parts:
            continue
        assert not aws_key_pattern.search(py_file.read_text(encoding="utf-8")), py_file
