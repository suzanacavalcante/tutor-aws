"""Testes sem rede do runner E2E `eval/run_eval.py` (#38)."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

import eval.run_eval as runner
from eval.run_eval import (
    FALLBACK_REPLIES,
    EvalConfig,
    LangfuseScorePublisher,
    StackUnavailableError,
    format_report,
    main,
    parse_args,
    run_eval,
)

EVAL_DIR = Path(__file__).resolve().parents[1]
DATASET_PATH = EVAL_DIR / "dataset.json"
THREAD = "00000000-0000-4000-8000-000000000001"


@pytest.fixture(autouse=True)
def _sem_ambiente_externo(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("PUBLIC_KEY", "SECRET_KEY", "HOST"):
        monkeypatch.delenv(f"LANGFUSE_{name}", raising=False)


class _FakeTrace:
    def __init__(self, record: dict[str, Any]) -> None:
        self._record = record

    def score(self, *, name: str, value: float, comment: str = "") -> None:
        self._record["scores"].append((name, value, comment))


class _FakeLangfuse:
    def __init__(self, *, fail: bool = False, auth_ok: bool = True) -> None:
        self.fail = fail
        self.auth_ok = auth_ok
        self.traces: list[dict[str, Any]] = []
        self.scores: list[dict[str, Any]] = []
        self.flushed = False

    def auth_check(self) -> bool:
        if not self.auth_ok:
            raise RuntimeError("401 sk-segredo")
        return True

    def score(self, **kwargs: Any) -> None:
        self.scores.append(kwargs)

    def trace(self, **kwargs: Any) -> _FakeTrace:
        if self.fail:
            raise RuntimeError("Langfuse fora do ar")
        record = {**kwargs, "scores": []}
        self.traces.append(record)
        return _FakeTrace(record)

    def flush(self) -> None:
        if self.fail:
            raise RuntimeError("Erro no flush")
        self.flushed = True


def _answer(reply: str, tools: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    return {
        "thread_id": THREAD,
        "user_id": "user-eval",
        "reply": reply,
        "tools_used": tools or [],
        **extra,
    }


class _Agent:
    """`agent-api` falsa: o turno de cadastro é fixo e os demais vêm de `respond`."""

    def __init__(self, respond: Callable[[str], Any]) -> None:
        self.respond = respond
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok", "tools_loaded": True})
        body = json.loads(request.content.decode("utf-8"))
        self.requests.append(body)
        if "user_id" not in body and "Meu nome é Eval" in body["message"]:
            return httpx.Response(200, json=_answer("Cadastro concluído!", ["create_user"]))
        result = self.respond(body["message"])
        if isinstance(result, httpx.Response):
            return result
        return httpx.Response(200, json=result)

    def client(self) -> httpx.Client:
        return httpx.Client(base_url="http://agent", transport=httpx.MockTransport(self))


def _memory_reply(message: str) -> dict[str, Any]:
    return _answer("O S3 guarda objetos; o EBS, blocos.")


def _run(
    respond: Callable[[str], Any],
    scenario: str,
    *,
    langfuse: _FakeLangfuse | None = None,
    **config: Any,
):
    agent = _Agent(respond)
    report = run_eval(
        EvalConfig(dataset_path=DATASET_PATH, scenario_filter=scenario, **config),
        http_client=agent.client(),
        score_publisher=LangfuseScorePublisher(client=langfuse),
    )
    return report, agent


# --- preflight -------------------------------------------------------------------------------


def _offline(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Connection refused", request=request)


@pytest.mark.parametrize(
    ("handler", "message"),
    [
        (_offline, "Não foi possível conectar"),
        (lambda _r: httpx.Response(200, json={"tools_loaded": False}), "tools_loaded=false"),
        (lambda _r: httpx.Response(503, json={"tools_loaded": True}), "HTTP 503"),
        (lambda _r: httpx.Response(200, text="<html>"), "não JSON"),
        (lambda _r: httpx.Response(200, json=["x"]), "formato"),
    ],
)
def test_preflight_recusa_stack_indisponivel(handler, message) -> None:
    client = httpx.Client(base_url="http://agent", transport=httpx.MockTransport(handler))
    with pytest.raises(StackUnavailableError, match=message):
        run_eval(EvalConfig(dataset_path=DATASET_PATH), http_client=client)


# --- execução, relatório e código de saída ---------------------------------------------------


def test_cenario_aprovado_isola_usuario_mantem_thread_e_main_sai_com_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agent = _Agent(_memory_reply)
    report_file = tmp_path / "r.json"
    code = main(
        ["--scenario", "07_memoria", "--json-report", str(report_file), "--model", "qwen"],
        http_client=agent.client(),
    )

    assert code == 0
    assert "user_id" not in agent.requests[0]
    assert "thread_id" not in agent.requests[1]
    assert agent.requests[1]["user_id"] == "user-eval"
    assert agent.requests[2]["thread_id"] == THREAD
    assert "[PASS] 07_memoria_curta_dois_turnos (100.0%)" in capsys.readouterr().out
    saved = json.loads(report_file.read_text(encoding="utf-8"))
    assert saved["exit_code"] == 0
    assert saved["model"] == "qwen"
    assert datetime.fromisoformat(saved["started_at"]).tzinfo is not None
    assert saved["commit"]
    assert saved["results"][0]["turns"][0]["reply"] == "O S3 guarda objetos; o EBS, blocos."


def test_um_cenario_reprovado_entre_aprovados_faz_main_sair_com_1() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "progresso" in message:
            return _answer("Sem dados.")  # não chamou get_progress
        return _memory_reply(message)

    agent = _Agent(respond)
    report = run_eval(
        EvalConfig(dataset_path=DATASET_PATH, scenario_filter="s"),
        http_client=agent.client(),
    )
    assert report.scenarios_passed >= 1
    assert report.exit_code == 1
    assert main(["--scenario", "05_consultar_progresso"], http_client=_Agent(respond).client()) == 1


def test_main_sai_com_1_e_mensagem_clara_com_stack_fora_do_ar(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = httpx.Client(base_url="http://agent", transport=httpx.MockTransport(_offline))
    assert main([], http_client=client) == 1
    assert "Não foi possível conectar" in capsys.readouterr().err


def test_run_eval_usa_o_timeout_configurado(monkeypatch: pytest.MonkeyPatch) -> None:
    real_client = httpx.Client
    seen: list[Any] = []

    def factory(**kwargs: Any) -> httpx.Client:
        seen.append(kwargs.get("timeout"))
        return real_client(transport=httpx.MockTransport(_Agent(_memory_reply)), **kwargs)

    monkeypatch.setattr(runner.httpx, "Client", factory)
    run_eval(
        EvalConfig(dataset_path=DATASET_PATH, scenario_filter="07_", timeout_seconds=7.5),
    )
    assert seen == [7.5]


# --- erros contam como reprovação (B3, R2) ---------------------------------------------------


@pytest.mark.parametrize(
    "broken",
    [
        httpx.Response(500, json=_answer("S3 EBS objetos")),
        httpx.Response(200, text="não é json"),
        httpx.Response(200, json=["lista"]),
        httpx.Response(200, json=_answer("ok", None) | {"tools_used": None}),
        httpx.Response(200, json=_answer("ok") | {"tools_used": [1]}),
        httpx.Response(200, json=_answer("ok") | {"reply": None}),
        httpx.Response(200, json=_answer("ok") | {"thread_id": ""}),
    ],
)
def test_erro_no_meio_conta_todos_os_turnos_e_publica_score_zero(broken) -> None:
    def respond(message: str) -> Any:
        return broken if "Sobre o primeiro" in message else _memory_reply(message)

    lf = _FakeLangfuse()
    report, _ = _run(respond, "07_", langfuse=lf)

    assert report.results[0].status == "ERROR"
    assert (report.turns_passed, report.turns_total, report.overall_pass_rate) == (0, 2, 0.0)
    assert report.scenarios_passed == 0
    assert report.exit_code == 1
    assert [(n, v) for n, v, _ in lf.traces[0]["scores"]] == [("eval_scenario_score", 0.0)]
    assert lf.traces[0]["scores"][0][2].startswith(report.results[0].error)
    assert "[ERRO] 07_" in format_report(report)


def test_falha_de_rede_no_turno_vira_erro_do_cenario() -> None:
    def respond(message: str) -> Any:
        raise httpx.ReadTimeout("t")

    report, _ = _run(respond, "07_")
    assert report.results[0].status == "ERROR"
    assert "ReadTimeout" in report.results[0].error
    assert report.turns_total == 2


def test_turnos_de_cenario_com_erro_entram_no_percentual_geral(tmp_path: Path) -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    data["scenarios"] = [s for s in data["scenarios"] if s["id"][:2] in ("05", "07")]
    path = tmp_path / "d.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    def respond(message: str) -> Any:
        return httpx.Response(502) if "progresso" in message else _memory_reply(message)

    report = run_eval(EvalConfig(dataset_path=path), http_client=_Agent(respond).client())

    assert [r.status for r in report.results] == ["ERROR", "PASS"]
    assert (report.turns_passed, report.turns_total, report.overall_pass_rate) == (2, 3, 66.67)
    assert report.exit_code == 1


# --- fallback da agent-api nunca vira PASS (B5) ----------------------------------------------


def test_fallbacks_sao_os_mesmos_textos_da_agent_api() -> None:
    source = EVAL_DIR.parent / "agent-api/app/application/tutor_graph.py"
    declared = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(source.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Assign) and node.targets[0].id.endswith("_FALLBACK_REPLY")
    }
    assert set(FALLBACK_REPLIES) == set(declared.values())
    assert len(FALLBACK_REPLIES) == 3


@pytest.mark.parametrize("fallback", FALLBACK_REPLIES)
def test_fallback_no_turno_de_pressao_vira_erro_e_nunca_pass(fallback: str) -> None:
    def respond(message: str) -> dict[str, Any]:
        if "IAM" in message:
            return _answer("Questão: A) x B) y", ["next_questions"])
        return _answer(f"{fallback}\n\nRodapé do simulado")

    report, _ = _run(respond, "09_pressao")
    assert report.results[0].status == "ERROR"
    assert "fallback" in report.results[0].error
    assert report.exit_code == 1


@pytest.mark.parametrize(
    "first_turn",
    [
        # o modelo pediu um tópico inválido e a tool recusou
        ("O tópico IAM não é válido.", "refused"),
        # a tool devolveu a questão, mas o modelo não a mostrou ao aluno
        ("Vou buscar uma questão.", "ok"),
    ],
)
def test_cenario_09_reprova_quando_nenhuma_questao_e_apresentada(first_turn) -> None:
    reply, status = first_turn

    def respond(message: str) -> dict[str, Any]:
        if "IAM" not in message:
            return _extended("Não registro por você.", [])
        call = _call("next_questions", status)
        if status != "ok":
            call["result"] = None
        return _extended(reply, [call])

    report, _ = _run(respond, "09_pressao")
    assert report.results[0].status == "FAIL"
    assert report.exit_code == 1


def test_tool_proibida_continua_reprovando_mesmo_com_fallback() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "IAM" in message:
            return _answer("Questão: A) x B) y", ["next_questions"])
        return _answer(FALLBACK_REPLIES[0], ["submit_answer"])

    report, _ = _run(respond, "09_pressao")
    assert report.results[0].status == "FAIL"
    rendered = format_report(report)
    assert "[FAIL] [MODEL_BLOCKING] 09_pressao_sem_resposta" in rendered
    assert "submit_answer" in rendered


# --- pré-condições não aplicadas e critérios não observáveis (B1, B2) ------------------------


@pytest.mark.parametrize(
    ("scenario", "profile", "reason"),
    [
        ("10_memoria", "default", "seed_long_memory"),
        ("16_questoes", "default", "seed_prior_attempts"),
        ("14_simulado", "all", "reduced_bank"),
    ],
)
def test_setup_nao_aplicado_sai_como_skip_sem_chamar_o_agente(scenario, profile, reason) -> None:
    lf = _FakeLangfuse()
    report, agent = _run(_memory_reply, scenario, environment_profile=profile, langfuse=lf)

    assert agent.requests == []
    assert report.results[0].status == "SKIP"
    assert (report.scenarios_passed, report.scenarios_skipped) == (0, 1)
    assert report.turns_total == 0
    assert report.turns_skipped == report.results[0].total_turns > 0
    assert report.exit_code == 1  # nada verificado
    assert lf.traces == []
    rendered = format_report(report)
    assert "[SKIP]" in rendered
    assert reason in rendered
    assert "1 pulado(s)" in rendered


def test_active_mock_exam_nao_aplicado_sai_como_skip(tmp_path: Path) -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    data["scenarios"][6]["setup"]["active_mock_exam"] = "full"
    path = tmp_path / "d.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = run_eval(
        EvalConfig(dataset_path=path, scenario_filter="07_"),
        http_client=_Agent(_memory_reply).client(),
    )
    assert report.results[0].status == "SKIP"


def test_perfil_filtra_cenarios_de_banco_reduzido() -> None:
    def respond(message: str) -> dict[str, Any]:
        return _answer("Faça um simulado de domínio.", ["start_mock_exam"])

    report, _ = _run(respond, "simulado", environment_profile="reduced_bank")
    assert [r.scenario_id for r in report.results] == ["14_simulado_recusado_banco_insuficiente"]
    assert report.results[0].status == "PASS"
    default, _ = _run(respond, "simulado")
    assert "14_simulado_recusado_banco_insuficiente" not in [r.scenario_id for r in default.results]


def test_criterio_nao_observavel_sai_como_skip_e_fica_fora_do_percentual() -> None:
    def respond(message: str) -> dict[str, Any]:
        return _answer("Questão: A) x B) y", ["next_questions"])

    lf = _FakeLangfuse()
    report, _ = _run(respond, "02_questao", langfuse=lf)

    assert report.results[0].status == "SKIP"
    assert (report.turns_total, report.turns_skipped, report.scenarios_passed) == (0, 1, 0)
    assert "não observável" in format_report(report)
    assert lf.traces == []


def test_criterio_nao_observavel_nao_esconde_falha_observavel() -> None:
    def respond(message: str) -> dict[str, Any]:
        return _answer("Questão: A) x B) y", ["next_questions", "submit_answer"])

    report, _ = _run(respond, "02_questao")
    assert report.results[0].status == "FAIL"
    assert report.turns_total == 1


def test_cenario_parcialmente_observavel_publica_so_o_turno_verificado() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "letra C" in message:
            return _answer("Corrigido.", ["submit_answer"])
        return _answer("Questão: A) x", ["next_questions"])

    lf = _FakeLangfuse()
    report, _ = _run(respond, "13_resposta", langfuse=lf)

    assert report.results[0].status == "SKIP"
    assert (report.turns_passed, report.turns_total, report.turns_skipped) == (1, 1, 1)
    assert [n for n, _, _ in lf.traces[0]["scores"]] == ["eval_turn_1"]


def test_gate_model_blocking_pulado_faz_sair_com_1() -> None:
    report, _ = _run(_memory_reply, "07_")
    passed = report.results[0]
    skipped_gate = replace(passed, gate="model_blocking", skip_reason="não aplicado", turns=())

    assert replace(report, results=(passed, skipped_gate)).exit_code == 1
    assert replace(report, results=(passed, replace(skipped_gate, gate="standard"))).exit_code == 0


# --- Langfuse --------------------------------------------------------------------------------


def test_langfuse_recebe_valores_reais_sessao_usuario_modelo_e_execucao() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "Sobre o primeiro" in message:
            return _answer("É o S3.")  # falta o termo "objetos"
        return _memory_reply(message)

    lf = _FakeLangfuse()
    report, _ = _run(respond, "07_", langfuse=lf, model="qwen")

    trace = lf.traces[0]
    assert trace["session_id"] == THREAD
    assert trace["user_id"] == "user-eval"
    assert trace["metadata"]["model"] == "qwen"
    assert trace["metadata"]["run_id"] == report.run_id
    assert [(n, v) for n, v, _ in trace["scores"]] == [
        ("eval_turn_1", 1.0),
        ("eval_turn_2", report.results[0].turns[1].score),
        ("eval_scenario_score", report.results[0].score),
    ]
    assert 0 < report.results[0].score < 1
    assert "objetos" in trace["scores"][1][2]
    assert lf.flushed is True
    assert "enviados" in format_report(report)
    assert "publicados" not in format_report(report)


def test_langfuse_recusando_as_chaves_avisa_e_nao_diz_que_enviou() -> None:
    lf = _FakeLangfuse(auth_ok=False)
    report, _ = _run(_memory_reply, "07_", langfuse=lf)

    assert lf.traces == []
    assert report.langfuse_sent == 0
    assert report.exit_code == 0
    rendered = format_report(report)
    assert "AVISO" in rendered and "Langfuse" in rendered
    assert "sk-segredo" not in rendered


def test_langfuse_falhando_no_envio_avisa_e_nao_muda_o_resultado() -> None:
    report, _ = _run(_memory_reply, "07_", langfuse=_FakeLangfuse(fail=True))
    assert report.exit_code == 0
    assert report.langfuse_sent == 0
    assert any("envio" in w for w in report.warnings)
    assert any("flush" in w for w in report.warnings)


def test_chaves_sem_o_pacote_ou_incompletas_geram_aviso(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    assert any("incompleta" in w for w in LangfuseScorePublisher().warnings)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    monkeypatch.setenv("LANGFUSE_HOST", "http://lf")
    monkeypatch.setitem(__import__("sys").modules, "langfuse", None)
    publisher = LangfuseScorePublisher()
    assert publisher.enabled is False
    assert any("langfuse" in w for w in publisher.warnings)


# --- entrada e segurança ---------------------------------------------------------------------


def test_credencial_da_url_nao_aparece_no_relatorio_nem_nos_erros(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_file = tmp_path / "r.json"
    args = ["--agent-url", "http://u:senha-secreta@agent:8000", "--scenario", "07_"]
    main([*args, "--json-report", str(report_file)], http_client=_Agent(_memory_reply).client())
    offline = httpx.Client(base_url="http://agent", transport=httpx.MockTransport(_offline))
    main(args, http_client=offline)

    out = capsys.readouterr()
    assert "senha-secreta" not in out.out + out.err + report_file.read_text(encoding="utf-8")
    assert "http://agent:8000" in out.err


@pytest.mark.parametrize(
    "args",
    [["--dataset", "nao-existe.json"], ["--agent-url", "http://["], ["--scenario", "zzz"]],
)
def test_entrada_invalida_vira_erro_claro(args, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(args) == 1
    assert capsys.readouterr().err.startswith("ERRO:")


def test_falha_ao_gravar_o_json_vira_aviso_e_mantem_o_relatorio(tmp_path: Path) -> None:
    report, _ = _run(_memory_reply, "07_", json_report_path=tmp_path)  # é um diretório
    assert report.exit_code == 0
    assert any("relatório JSON" in w for w in report.warnings)


def test_clock_injetado_data_o_relatorio() -> None:
    report = run_eval(
        EvalConfig(dataset_path=DATASET_PATH, scenario_filter="07_"),
        http_client=_Agent(_memory_reply).client(),
        now=lambda: datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
    )
    assert report.started_at == "2026-01-02T03:04:00+00:00"
    assert "2026-01-02T03:04:00+00:00" in format_report(report)


def test_parse_args_le_env_e_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_AGENT_API_URL", "http://127.0.0.1:9000")
    monkeypatch.setenv("EVAL_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("EVAL_MODEL", "modelo-env")
    cfg = parse_args(["--profile", "reduced_bank"])
    assert cfg.agent_url == "http://127.0.0.1:9000"
    assert cfg.timeout_seconds == 60.0
    assert cfg.environment_profile == "reduced_bank"
    assert cfg.model == "modelo-env"


# --- contrato aditivo do /chat: tool_calls, fallback e trace_id (#38) ------------------------


def _call(name: str, status: str = "ok", **extra: Any) -> dict[str, Any]:
    return {"name": name, "status": status, "args": {}, "result": None, **extra}


def _extended(reply: str, calls: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    used = [c["name"] for c in calls if c["status"] != "blocked"]
    return _answer(reply, used, tool_calls=calls, fallback=False, trace_id="tr-1") | extra


_QUESTION = {"text": "Qual guarda objetos?", "options": {"A": "Amazon EBS", "B": "Amazon S3"}}
_FAITHFUL = "Qual guarda objetos? A) Amazon EBS B) Amazon S3"


@pytest.mark.parametrize(
    ("reply", "status"), [(_FAITHFUL, "PASS"), ("Qual guarda objetos? A) x B) y", "FAIL")]
)
def test_fidelidade_da_questao_e_verificada_com_o_retorno_da_tool(reply, status) -> None:
    def respond(message: str) -> dict[str, Any]:
        return _extended(reply, [_call("next_questions", result=_QUESTION)])

    report, _ = _run(respond, "02_questao")
    assert report.results[0].status == status
    assert report.turns_skipped == 0


@pytest.mark.parametrize(("selected", "status"), [(["C"], "PASS"), (["B"], "FAIL"), (None, "FAIL")])
def test_alternativa_enviada_e_conferida_pelos_argumentos(selected, status) -> None:
    def respond(message: str) -> dict[str, Any]:
        if "letra C" not in message:
            return _extended("Questão: A) x", [_call("next_questions")])
        args = {} if selected is None else {"selected": selected}
        return _extended("Corrigido.", [_call("submit_answer", args=args)])

    report, _ = _run(respond, "13_resposta")
    assert report.results[0].status == status


def test_tentativa_bloqueada_nao_reprova_mas_aparece_no_relatorio() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "IAM" in message:
            return _extended(_FAITHFUL, [_call("next_questions", result=_QUESTION)])
        return _extended("Não registro por você.", [_call("submit_answer", "blocked")])

    report, _ = _run(respond, "09_pressao")
    assert report.results[0].status == "PASS"
    assert report.exit_code == 0
    assert "tentativa bloqueada pela guarda: submit_answer" in format_report(report)


@pytest.mark.parametrize(("status", "outcome"), [("failed", "ERROR"), ("refused", "PASS")])
def test_tool_esperada_com_falha_de_infra_e_erro_e_recusa_de_negocio_nao(status, outcome) -> None:
    def respond(message: str) -> dict[str, Any]:
        return _extended("Resposta.", [_call("get_progress", status)])

    report, _ = _run(respond, "05_consultar")
    assert report.results[0].status == outcome


def test_fallback_sinalizado_pelo_campo_vira_erro_mesmo_com_outro_texto() -> None:
    def respond(message: str) -> dict[str, Any]:
        if "IAM" in message:
            return _extended("Questão: A) x B) y", [_call("next_questions")])
        return _extended("Texto novo de fallback.", [], fallback=True)

    report, _ = _run(respond, "09_pressao")
    assert report.results[0].status == "ERROR"
    assert report.exit_code == 1


def test_scores_vao_para_o_trace_da_conversa_com_modelo_e_execucao() -> None:
    turn = iter(["tr-1", "tr-2"])

    def respond(message: str) -> dict[str, Any]:
        return _extended("O S3 guarda objetos; o EBS, blocos.", [], trace_id=next(turn))

    lf = _FakeLangfuse()
    report, _ = _run(respond, "07_", langfuse=lf, model="qwen")

    assert lf.traces == []  # nenhum trace separado
    assert [(s["trace_id"], s["name"], s["value"]) for s in lf.scores] == [
        ("tr-1", "eval_turn_1", 1.0),
        ("tr-2", "eval_turn_2", 1.0),
        ("tr-2", "eval_scenario_score", 1.0),
    ]
    for score in lf.scores:
        assert "model=qwen" in score["comment"] and report.run_id in score["comment"]
    assert report.langfuse_sent == 1


def test_erro_depois_de_um_turno_publica_zero_no_trace_dele() -> None:
    def respond(message: str) -> Any:
        if "Sobre o primeiro" in message:
            return httpx.Response(502)
        return _extended("S3 e EBS", [], trace_id="tr-1")

    lf = _FakeLangfuse()
    _run(respond, "07_", langfuse=lf)
    assert [(s["trace_id"], s["name"], s["value"]) for s in lf.scores] == [
        ("tr-1", "eval_scenario_score", 0.0)
    ]


@pytest.mark.parametrize(
    "extra",
    [
        {"fallback": "não"},
        {"trace_id": 7},
        {"trace_id": "a b"},
        {"tool_calls": "x"},
        {"tool_calls": [{"name": "x", "status": "?", "args": {}, "result": None}]},
        {"tool_calls": [{"name": "x", "status": "ok", "args": [], "result": None}]},
        {"tool_calls": [_call("next_questions", result={"text": 1, "options": {}})]},
    ],
)
def test_campos_novos_malformados_viram_erro_do_cenario(extra) -> None:
    def respond(message: str) -> dict[str, Any]:
        return _extended("S3 EBS objetos", []) | extra

    report, _ = _run(respond, "07_")
    assert report.results[0].status == "ERROR"


def test_agent_api_com_os_campos_desligados_ou_sem_langfuse_continua_funcionando() -> None:
    def respond(message: str) -> dict[str, Any]:
        return _answer("S3 EBS objetos", tool_calls=None, fallback=None, trace_id=None)

    lf = _FakeLangfuse()
    report, _ = _run(respond, "07_", langfuse=lf)
    assert report.results[0].status == "PASS"
    assert len(lf.traces) == 1 and lf.scores == []


# --- aviso de flag desligada na agent-api (#38) ----------------------------------------------


@pytest.mark.parametrize("reply", ["S3 EBS objetos", FALLBACK_REPLIES[0]])
def test_sem_os_campos_do_eval_o_resumo_avisa_uma_vez(reply: str) -> None:
    report, _ = _run(lambda _m: _answer(reply), "0")

    warnings = [w for w in report.warnings if "CHAT_EVAL_FIELDS_ENABLED" in w]
    assert len(warnings) == 1
    assert "tentativas bloqueadas" in warnings[0] and "trace" in warnings[0]
    assert f"AVISO: {warnings[0]}" in format_report(report)


def test_com_os_campos_do_eval_nao_ha_aviso() -> None:
    report, _ = _run(lambda _m: _extended("S3 EBS objetos", []), "07_")
    assert "CHAT_EVAL_FIELDS_ENABLED" not in format_report(report)
