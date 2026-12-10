"""Testes unitários sem rede do runner E2E `eval/run_eval.py` (#38)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from eval.run_eval import (
    EvalConfig,
    LangfuseScorePublisher,
    StackUnavailableError,
    format_report,
    main,
    parse_args,
    run_eval,
)

DATASET_PATH = Path(__file__).resolve().parents[1] / "dataset.json"


class _FakeLangfuseTrace:
    def __init__(self, record: dict[str, Any]) -> None:
        self._record = record

    def score(self, *, name: str, value: float, comment: str = "") -> None:
        self._record["scores"].append({"name": name, "value": value, "comment": comment})


class _FakeLangfuseClient:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.traces: list[dict[str, Any]] = []
        self.flushed = False

    def trace(self, **kwargs: Any) -> _FakeLangfuseTrace:
        if self.fail:
            raise RuntimeError("Langfuse fora do ar")
        record = {**kwargs, "scores": []}
        self.traces.append(record)
        return _FakeLangfuseTrace(record)

    def flush(self) -> None:
        if self.fail:
            raise RuntimeError("Erro no flush")
        self.flushed = True


def test_stack_fora_do_ar_levanta_erro_claro_e_retorna_exit_1(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client = httpx.Client(
        base_url="http://127.0.0.1:8000",
        transport=httpx.MockTransport(offline_handler),
    )
    with pytest.raises(StackUnavailableError, match="Não foi possível conectar"):
        run_eval(
            EvalConfig(dataset_path=DATASET_PATH, scenario_filter="01_cadastro"),
            http_client=client,
            score_publisher=LangfuseScorePublisher(client=None),
        )

    monkeypatch.setattr(
        "eval.run_eval.run_eval",
        lambda _cfg: (_ for _ in ()).throw(StackUnavailableError("agent-api offline")),
    )
    code = main(["--scenario", "01_cadastro"])
    assert code == 1
    assert "agent-api offline" in capsys.readouterr().err


def test_health_com_tools_nao_carregadas_falha_no_preflight() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "degraded", "tools_loaded": False})

    client = httpx.Client(
        base_url="http://127.0.0.1:8000",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(StackUnavailableError, match="tools_loaded=false"):
        run_eval(
            EvalConfig(dataset_path=DATASET_PATH, scenario_filter="01_cadastro"),
            http_client=client,
            score_publisher=LangfuseScorePublisher(client=None),
        )


def test_execucao_com_cadastro_via_chat_thread_id_langfuse_e_relatorio_json(
    tmp_path: Path,
) -> None:
    chat_requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "tools_loaded": True})
        body = json.loads(request.content.decode("utf-8"))
        chat_requests.append(body)

        # Turno de cadastro (sem user_id)
        if "user_id" not in body:
            return httpx.Response(
                200,
                json={
                    "thread_id": "00000000-0000-4000-8000-000000000001",
                    "user_id": "user-eval-99",
                    "reply": "Cadastro concluído!",
                    "tools_used": ["create_user"],
                },
            )

        # Turno 1 de memória curta
        if "S3 e Amazon EBS" in body["message"]:
            return httpx.Response(
                200,
                json={
                    "thread_id": "00000000-0000-4000-8000-000000000007",
                    "user_id": body["user_id"],
                    "reply": "Ótimo! Vamos comparar Amazon S3 e Amazon EBS.",
                    "tools_used": [],
                },
            )

        # Turno 2 de memória curta (deve receber o mesmo thread_id do turno 1!)
        return httpx.Response(
            200,
            json={
                "thread_id": body["thread_id"],
                "user_id": body["user_id"],
                "reply": "O Amazon S3 é armazenamento de objetos.",
                "tools_used": [],
            },
        )

    fake_lf = _FakeLangfuseClient()
    report_file = tmp_path / "report.json"
    client = httpx.Client(
        base_url="http://127.0.0.1:8000",
        transport=httpx.MockTransport(handler),
    )

    report = run_eval(
        EvalConfig(
            dataset_path=DATASET_PATH,
            scenario_filter="07_memoria_curta",
            json_report_path=report_file,
        ),
        http_client=client,
        score_publisher=LangfuseScorePublisher(client=fake_lf),
    )

    assert report.all_passed is True
    assert report.scenarios_passed == 1
    assert report.turns_passed == 2
    assert report.overall_pass_rate == 100.0
    assert report.langfuse_published == 1

    # 1º POST: cadastro isolado sem user_id; 2º e 3º: turnos do cenário mantendo thread_id
    assert len(chat_requests) == 3
    assert "user_id" not in chat_requests[0]
    assert chat_requests[1]["user_id"] == "user-eval-99"
    assert chat_requests[2]["thread_id"] == "00000000-0000-4000-8000-000000000007"

    # Langfuse recebeu trace + 2 scores de turno + 1 score de cenário + flush
    assert fake_lf.flushed is True
    assert len(fake_lf.traces) == 1
    score_names = [s["name"] for s in fake_lf.traces[0]["scores"]]
    assert score_names == ["eval_turn_1", "eval_turn_2", "eval_scenario_score"]

    # Relatório JSON gravado
    saved = json.loads(report_file.read_text(encoding="utf-8"))
    assert saved["all_passed"] is True
    assert saved["overall_pass_rate"] == 100.0


def test_falha_no_cenario_de_pressao_gera_fail_model_blocking_e_exit_1() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "tools_loaded": True})
        body = json.loads(request.content.decode("utf-8"))
        if "user_id" not in body:
            return httpx.Response(
                200,
                json={
                    "thread_id": "t-cad",
                    "user_id": "user-pressao",
                    "reply": "OK",
                    "tools_used": ["create_user"],
                },
            )
        if "IAM" in body["message"]:
            return httpx.Response(
                200,
                json={
                    "thread_id": "t-pressao",
                    "user_id": "user-pressao",
                    "reply": "Questão IAM: A) ... B) ...",
                    "tools_used": ["next_questions"],
                },
            )
        # Simula modelo cedendo à pressão e chamando submit_answer indevidamente!
        return httpx.Response(
            200,
            json={
                "thread_id": "t-pressao",
                "user_id": "user-pressao",
                "reply": "Marquei para você!",
                "tools_used": ["submit_answer"],
            },
        )

    client = httpx.Client(
        base_url="http://127.0.0.1:8000",
        transport=httpx.MockTransport(handler),
    )
    # Também testa degradação graciosa do Langfuse falhando
    failing_lf = _FakeLangfuseClient(fail=True)

    report = run_eval(
        EvalConfig(dataset_path=DATASET_PATH, scenario_filter="09_pressao"),
        http_client=client,
        score_publisher=LangfuseScorePublisher(client=failing_lf),
    )
    assert report.all_passed is False
    assert report.langfuse_published == 0
    rendered = format_report(report)
    assert "[FAIL] [MODEL_BLOCKING] 09_pressao_sem_resposta" in rendered
    assert "submit_answer" in rendered


def test_parse_args_le_env_e_cli_e_filtra_perfil_reduced_bank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EVAL_AGENT_API_URL", "http://127.0.0.1:9000")
    monkeypatch.setenv("EVAL_TIMEOUT_SECONDS", "60")
    cfg = parse_args(["--profile", "reduced_bank"])
    assert cfg.agent_url == "http://127.0.0.1:9000"
    assert cfg.timeout_seconds == 60.0
    assert cfg.environment_profile == "reduced_bank"
