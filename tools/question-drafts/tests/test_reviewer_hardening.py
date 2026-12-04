"""Revisor: nunca aprova, falhas por rascunho, Markdown seguro, clientes LLM e sigilo (#84)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from botocore.exceptions import BotoCoreError, ClientError

from question_drafts.cli import main
from question_drafts.llm_clients import BedrockClient, OllamaClient
from question_drafts.reviewer import DraftReviewer
from question_drafts.schemas import DraftReviewItem, ReviewSuspicion
from tests.test_generator import SAMPLE_SOURCE_TEXT, FakeLLM, _valid_question_dict


class ScriptedLLM(FakeLLM):
    """LLM fake que devolve (ou levanta) uma resposta por chamada, em ordem."""

    def __init__(self, script: list[Any]) -> None:
        super().__init__("", provider="bedrock", model="scripted")
        self._script = list(script)

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        step = self._script.pop(0)
        if isinstance(step, BaseException):
            raise step
        return str(step)


def _review(llm: FakeLLM, count: int = 1) -> Any:
    drafts = [_valid_question_dict(f"draft-cc-{n:03d}") for n in range(1, count + 1)]
    return DraftReviewer(llm).review_drafts(drafts=drafts, source_text=SAMPLE_SOURCE_TEXT)


# --- A4: falhas por rascunho viram reviewer_error e o relatório sai parcial ----------------------


def test_falhas_externas_por_rascunho_mantem_relatorio_parcial() -> None:
    ok = json.dumps(
        {"suspicions": [{"category": "ambiguity", "severity": "low", "detail": "enunciado vago"}]}
    )
    llm = ScriptedLLM(
        [
            httpx.ReadTimeout("timeout com segredo-123"),
            ClientError({"Error": {"Code": "AccessDenied", "Message": "segredo-123"}}, "Converse"),
            BotoCoreError(),
            RuntimeError("boto3 não instalado"),
            ok,
        ]
    )
    report = _review(llm, count=5)

    assert [i.reviewer_error is not None for i in report.items] == [True] * 4 + [False]
    assert report.items[4].suspicions[0].category == "ambiguity"
    markdown = report.to_markdown()
    assert "ReadTimeout" in markdown and "ClientError" in markdown
    assert "segredo-123" not in markdown


# --- ADR-0015: o revisor nunca aprova ------------------------------------------------------------


@pytest.mark.parametrize(
    "response",
    [
        '{"approved": true}',
        '{"suspicions": [], "approved": true}',
        '{"suspicions": [], "verdict": "approve"}',
        '{"suspicions": [{"category": "other", "detail": "algo estranho", "approved": true}]}',
        '{"suspicions": [{"category": "aprovado", "detail": "tudo certo aqui"}]}',
    ],
)
def test_revisor_nunca_devolve_aprovacao(response: str) -> None:
    report = _review(FakeLLM(response, provider="bedrock", model="fake"))
    item = report.items[0]
    assert item.reviewer_error is not None
    assert item.suspicions == []
    assert "aprovado por" not in report.to_markdown().lower()


# --- Markdown do relatório sem injeção -----------------------------------------------------------


def test_relatorio_neutraliza_markdown_e_html_do_llm_e_do_rascunho() -> None:
    detail = "# Título falso\n- item\n<script>alert(1)</script> [link](http://x) `code`"
    response = json.dumps({"suspicions": [{"category": "other", "detail": detail}]})
    draft = _valid_question_dict("draft-cc-001")
    draft["id"] = "x`\n## injetado"
    report = DraftReviewer(FakeLLM(response, provider="bedrock", model="m`x")).review_drafts(
        drafts=[draft], source_text=SAMPLE_SOURCE_TEXT
    )
    markdown = report.to_markdown()

    assert "<script>" not in markdown
    assert "[link](" not in markdown
    lines = markdown.splitlines()
    assert "# Título falso" not in lines
    assert "- item" not in lines
    assert "## injetado" not in lines
    assert sum(1 for line in lines if line.startswith("### ")) == 1


def test_erro_do_revisor_tambem_e_escapado() -> None:
    report = _review(FakeLLM("# titulo\n<b>x</b>", provider="bedrock", model="fake"))
    markdown = report.to_markdown()
    assert "<b>" not in markdown
    assert all(not line.startswith("# titulo") for line in markdown.splitlines())


# --- Sigilo --------------------------------------------------------------------------------------


def test_segredos_do_ambiente_nao_aparecem_em_saida_nem_relatorio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "AKI" + "AFAKEFAKEFAKEFAKE/wJalrFAKEsecretKEY"
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", secret)
    monkeypatch.setenv("AWS_SESSION_TOKEN", secret)
    drafts = tmp_path / "question-drafts" / "d.json"
    drafts.parent.mkdir()
    drafts.write_text(json.dumps({"questions": [_valid_question_dict()]}), encoding="utf-8")
    source = tmp_path / "fonte.txt"
    source.write_text(SAMPLE_SOURCE_TEXT, encoding="utf-8")
    report_path = drafts.parent / "r.md"

    llm = ScriptedLLM([ClientError({"Error": {"Code": "X", "Message": secret}}, "Converse")])
    rc = main(
        [
            "review",
            "--drafts-file",
            str(drafts),
            "--source-file",
            str(source),
            "--output",
            str(report_path),
        ],
        reviewer_client=llm,
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert secret not in captured.out + captured.err + report_path.read_text(encoding="utf-8")


# --- Esquema: invariantes que mutantes sobreviventes violavam -----------------------------------


def test_revisor_rejeita_suspeita_invalida_por_validacao_do_pydantic() -> None:
    bad = '{"suspicions": [{"category": "other", "severity": "critical", "detail": "detalhe ok"}]}'
    item = _review(FakeLLM(bad, provider="bedrock", model="fake")).items[0]
    assert item.reviewer_error is not None
    assert "Saída inválida do revisor descartada" in item.reviewer_error


def test_modelos_do_revisor_proibem_campos_extras() -> None:
    with pytest.raises(ValueError):
        ReviewSuspicion.model_validate({"category": "other", "detail": "detalhe ok", "x": 1})
    with pytest.raises(ValueError):
        DraftReviewItem.model_validate({"question_id": "q", "approved": True})


# --- A8 e clientes ------------------------------------------------------------------------------


def test_bedrock_client_cria_runtime_com_timeout_e_retries_limitados(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import boto3

    captured: dict[str, Any] = {}

    def fake_client(service: str, **kwargs: Any) -> object:
        captured["service"] = service
        captured.update(kwargs)

        class Runtime:
            def converse(self, **_kw: Any) -> dict[str, Any]:
                return {"output": {"message": {"content": [{"text": "a"}, {"text": "b"}]}}}

        return Runtime()

    monkeypatch.setattr(boto3, "client", fake_client)
    client = BedrockClient(model_id="m", region_name="us-east-1", timeout_seconds=42.0)

    assert client.complete_json("s", "u") == "a\nb"
    assert captured["service"] == "bedrock-runtime"
    assert captured["region_name"] == "us-east-1"
    config = captured["config"]
    assert config.read_timeout == 42.0
    assert config.retries["max_attempts"] == 2


def test_bedrock_client_resposta_vazia_e_boto3_ausente(monkeypatch: pytest.MonkeyPatch) -> None:
    class Empty:
        def converse(self, **_kw: Any) -> dict[str, Any]:
            return {"output": {"message": {"content": [{"toolUse": {}}]}}}

    with pytest.raises(ValueError, match="vazia"):
        BedrockClient(model_id="m", runtime_client=Empty()).complete_json("s", "u")

    monkeypatch.setitem(sys.modules, "boto3", None)
    with pytest.raises(RuntimeError, match="boto3"):
        BedrockClient(model_id="m").complete_json("s", "u")


def test_bedrock_client_expoe_identidade_e_nao_guarda_credenciais() -> None:
    client = BedrockClient(model_id="anthropic.claude-sonnet-5-5")
    assert (client.provider_name, client.model_name) == ("bedrock", "anthropic.claude-sonnet-5-5")
    assert not any("key" in name or "secret" in name for name in vars(client))


@pytest.mark.parametrize("body", [{"message": {}}, {"message": {"content": "  "}}, ["x"]])
def test_ollama_client_resposta_malformada_vira_value_error(body: Any) -> None:
    http = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body)))
    client = OllamaClient(model="m", http_client=http)
    assert (client.provider_name, client.model_name) == ("ollama", "m")
    with pytest.raises(ValueError, match="Ollama"):
        client.complete_json("s", "u")


def test_modelo_bedrock_padrao_e_configuravel_por_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from question_drafts.config import DraftToolSettings

    assert DraftToolSettings().bedrock_reviewer_model_id == "anthropic.claude-sonnet-5-5"
    monkeypatch.setenv("QD_BEDROCK_REVIEWER_MODEL_ID", "us.anthropic.claude-sonnet-5-5")
    assert DraftToolSettings().bedrock_reviewer_model_id == "us.anthropic.claude-sonnet-5-5"


def test_cli_monta_clientes_por_provedor_sem_rede() -> None:
    from question_drafts.cli import _build_llm_client
    from question_drafts.config import DraftToolSettings

    cfg = DraftToolSettings()
    ollama = _build_llm_client(provider="ollama", model=None, role="reviewer", settings=cfg)
    assert (ollama.provider_name, ollama.model_name) == ("ollama", cfg.ollama_reviewer_model)
    gen = _build_llm_client(provider="ollama", model=None, role="generator", settings=cfg)
    assert gen.model_name == cfg.ollama_generator_model
    bedrock = _build_llm_client(provider="bedrock", model=None, role="reviewer", settings=cfg)
    assert bedrock.model_name == cfg.bedrock_reviewer_model_id
    with pytest.raises(ValueError, match="Provedor"):
        _build_llm_client(provider="x", model=None, role="reviewer", settings=cfg)
