"""Testes unitários sem rede do LLM revisor e clientes Ollama/Bedrock (ADR-0015, D-64, AM-36)."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from question_drafts.llm_clients import BedrockClient, OllamaClient
from question_drafts.prompts import build_reviewer_messages
from question_drafts.reviewer import DraftReviewer, format_approval_stats
from tests.test_generator import SAMPLE_SOURCE_TEXT, FakeLLM, _valid_question_dict


def test_revisor_gera_relatorio_de_suspeitas_e_nunca_altera_arquivo_de_rascunhos(
    tmp_path: Path,
) -> None:
    drafts_file = tmp_path / "drafts_batch.json"
    original_content = json.dumps(
        {
            "source_ref": "https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
            "questions": [
                _valid_question_dict("draft-cc-001"),
                _valid_question_dict("draft-cc-002"),
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
    drafts_file.write_text(original_content, encoding="utf-8")

    reviewer_response = json.dumps(
        {
            "suspicions": [
                {
                    "category": "plausible_distractor",
                    "severity": "medium",
                    "detail": (
                        "Verificar se a alternativa B não gera confusão com contrato híbrido."
                    ),
                }
            ]
        }
    )
    llm = FakeLLM(reviewer_response, provider="bedrock", model="claude-sonnet-fake")
    report_path = tmp_path / "report.md"

    report = DraftReviewer(llm).review_file(
        drafts_file=drafts_file,
        source_text=SAMPLE_SOURCE_TEXT,
        report_output_path=report_path,
    )

    # Arquivo de rascunhos permanece 100% intacto (byte a byte)
    assert drafts_file.read_text(encoding="utf-8") == original_content

    assert report.total_drafts == 2
    assert report.drafts_with_suspicions == 2
    assert report.total_suspicions == 2
    markdown = report_path.read_text(encoding="utf-8")
    assert "não aprova nem reprova" in markdown
    assert "plausible_distractor" in markdown
    assert "Proporção aprovados / gerados" in markdown


def test_revisor_trata_saida_invalida_como_erro_para_revisao_manual() -> None:
    llm = FakeLLM("resposta fora de json", provider="bedrock", model="claude-sonnet-fake")
    report = DraftReviewer(llm).review_drafts(
        drafts=[_valid_question_dict("draft-cc-001")],
        source_text=SAMPLE_SOURCE_TEXT,
    )
    assert report.total_drafts == 1
    assert report.items[0].suspicions == []
    assert report.items[0].reviewer_error is not None
    assert "Saída inválida do revisor descartada" in report.items[0].reviewer_error


def test_prompt_revisor_nao_aceita_reportes_de_alunos_am36() -> None:
    sig = inspect.signature(build_reviewer_messages)
    assert "report" not in " ".join(sig.parameters)


def test_ollama_client_com_mock_transport_sem_rede() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "qwen2.5:14b"
        assert body["format"] == "json"
        return httpx.Response(200, json={"message": {"content": '{"questions": []}'}})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = OllamaClient(model="qwen2.5:14b", http_client=http_client)
    assert client.complete_json("sys", "usr") == '{"questions": []}'


def test_bedrock_client_com_runtime_fake_sem_rede() -> None:
    captured: dict[str, Any] = {}

    class FakeBedrockRuntime:
        def converse(self, **kwargs: Any) -> dict[str, Any]:
            captured.update(kwargs)
            return {"output": {"message": {"content": [{"text": '{"suspicions": []}'}]}}}

    client = BedrockClient(
        model_id="us.anthropic.claude-sonnet-4-5-20250929-v1:0",
        runtime_client=FakeBedrockRuntime(),
    )
    assert client.complete_json("sys", "usr") == '{"suspicions": []}'
    assert captured["modelId"] == "us.anthropic.claude-sonnet-4-5-20250929-v1:0"


def test_format_approval_stats_calcula_proporcao_e_valida_limites() -> None:
    msg = format_approval_stats(generated=10, approved=7)
    assert "7/10 (70.0%)" in msg

    with pytest.raises(ValueError):
        format_approval_stats(generated=0, approved=0)
    with pytest.raises(ValueError):
        format_approval_stats(generated=5, approved=6)
