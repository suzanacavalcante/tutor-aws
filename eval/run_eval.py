"""Runner E2E da suíte de eval contra a `agent-api` com publicação no Langfuse v2 (#38).

Acessa exclusivamente a `agent-api` (porta 8000 em `127.0.0.1`, D-42), cria usuários de teste
isolados pelo próprio `/chat` (modo cadastro, D-01), pontua com `eval/scoring.py`, publica
scores no Langfuse v2 quando configurado (D-32, RNF-08) e retorna código de saída 0 (todos os
Nunca afirma o que não verificou: cenário com `setup` que o runner não aplica, ou turno com
critério que o `/chat` não expõe, sai como `SKIP`; erro e resposta de fallback contam como
reprovação. Código de saída 1 se houver falha, erro, gate `model_blocking` não aprovado ou nada
aprovado (inclui stack fora do ar); 0 caso contrário, mesmo com `SKIP` (listados no resumo).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess  # nosec B404  # só `git rev-parse` com argumentos fixos, para datar o relatório
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import httpx

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.schema import EvalScenario, EvalTurn, load_and_validate_dataset
from eval.scoring import ToolQuestionPayload, TurnObservation, score_turn

DEFAULT_AGENT_API_URL = "http://127.0.0.1:8000"
DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"
DEFAULT_TIMEOUT_SECONDS = 45.0
UNKNOWN_MODEL = "não informado"
#: A `agent-api` responde 200 com estes textos quando o LLM falha (`tutor_graph.py`). Sem o campo
#: `fallback` (`CHAT_EVAL_FIELDS_ENABLED` desligada) o texto é o único sinal; há teste de paridade.
FALLBACK_REPLIES: tuple[str, ...] = (
    "Não consegui concluir todas as etapas desta solicitação dentro do limite de passos. "
    "Pode reformular ou tentar novamente em um passo por vez?",
    "O tutor demorou mais do que o esperado para responder. Tente novamente em instantes.",
    "O tutor ficou indisponível no meio do atendimento. O que já foi registrado está mantido; "
    "confira antes de repetir o pedido.",
)
_EVAL_FIELDS_WARNING = (
    "a agent-api não enviou os campos do eval (CHAT_EVAL_FIELDS_ENABLED): questão apresentada e "
    "alternativa enviada (cenários 02, 04 e 13) não verificadas, tentativas bloqueadas não "
    "aparecem e os scores ficam fora do trace da conversa."
)
_TOOL_STATUSES = frozenset({"ok", "refused", "failed", "blocked"})
_TRACE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_UNOBSERVABLE = {
    "expect_question_substring_from_tool": "fidelidade da questão ao retorno da tool",
    "expect_submitted_choice": "alternativa enviada em submit_answer",
}


class StackUnavailableError(RuntimeError):
    """Indica que a `agent-api` está fora do ar ou ainda não carregou as tools MCP."""


@dataclass(frozen=True)
class EvalConfig:
    """Configuração do runner carregada por CLI e/ou variáveis de ambiente."""

    agent_url: str = DEFAULT_AGENT_API_URL
    dataset_path: Path = DEFAULT_DATASET_PATH
    scenario_filter: str | None = None
    environment_profile: str = "default"
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    json_report_path: Path | None = None
    model: str = UNKNOWN_MODEL


class ScenarioError(RuntimeError):
    """Falha que impede avaliar o cenário (HTTP, formato inesperado ou fallback do agente)."""


@dataclass(frozen=True)
class TurnRecord:
    """Turno executado: o que o agente respondeu e o veredito (`PASS`, `FAIL` ou `SKIP`)."""

    index: int
    status: str
    score: float
    reasons: tuple[str, ...]
    reply: str
    tools_used: tuple[str, ...]
    blocked_tools: tuple[str, ...] = ()
    trace_id: str | None = None


@dataclass(frozen=True)
class ScenarioExecutionResult:
    """Resultado de execução e pontuação de um cenário."""

    scenario_id: str
    scenario_name: str
    gate: str
    total_turns: int
    user_id: str | None = None
    thread_id: str | None = None
    turns: tuple[TurnRecord, ...] = ()
    error: str | None = None
    skip_reason: str | None = None
    #: trace do último turno respondido: recebe o score do cenário
    trace_id: str | None = None
    eval_fields_missing: bool = False

    @property
    def status(self) -> str:
        if self.error is not None:
            return "ERROR"
        if self.skip_reason is not None:
            return "SKIP"
        statuses = {turn.status for turn in self.turns}
        if "FAIL" in statuses:
            return "FAIL"
        return "SKIP" if "SKIP" in statuses else "PASS"

    @property
    def verified_turns(self) -> tuple[TurnRecord, ...]:
        if self.error is not None:
            return ()
        return tuple(turn for turn in self.turns if turn.status != "SKIP")

    @property
    def score(self) -> float | None:
        """Média dos turnos verificados; 0 em erro; `None` quando não há veredito."""
        if self.status == "ERROR":
            return 0.0
        if self.status == "SKIP":
            return None
        scores = [turn.score for turn in self.verified_turns]
        return round(sum(scores) / len(scores), 4)


@dataclass(frozen=True)
class EvalRunReport:
    """Relatório consolidado de uma execução do `run_eval.py`."""

    agent_url: str
    environment_profile: str
    results: tuple[ScenarioExecutionResult, ...]
    started_at: str
    model: str
    commit: str
    run_id: str
    langfuse_sent: int = 0
    warnings: tuple[str, ...] = ()

    def _count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    @property
    def scenarios_total(self) -> int:
        return len(self.results)

    @property
    def scenarios_passed(self) -> int:
        return self._count("PASS")

    @property
    def scenarios_failed(self) -> int:
        return self._count("FAIL")

    @property
    def scenarios_errored(self) -> int:
        return self._count("ERROR")

    @property
    def scenarios_skipped(self) -> int:
        return self._count("SKIP")

    @property
    def turns_total(self) -> int:
        """Turnos com veredito; cenário com erro conta todos os seus turnos como reprovados."""
        return sum(
            r.total_turns if r.error is not None else len(r.verified_turns) for r in self.results
        )

    @property
    def turns_passed(self) -> int:
        return sum(t.status == "PASS" for r in self.results for t in r.verified_turns)

    @property
    def turns_skipped(self) -> int:
        setup = sum(r.total_turns for r in self.results if r.skip_reason is not None)
        return setup + sum(
            t.status == "SKIP" for r in self.results if r.error is None for t in r.turns
        )

    @property
    def overall_pass_rate(self) -> float:
        if self.turns_total == 0:
            return 0.0
        return round((self.turns_passed / self.turns_total) * 100.0, 2)

    @property
    def all_passed(self) -> bool:
        return self.scenarios_total > 0 and self.scenarios_passed == self.scenarios_total

    @property
    def exit_code(self) -> int:
        broken = self.scenarios_failed + self.scenarios_errored
        # D-41: gate bloqueante sem aprovação comprovada não pode sair verde.
        gate_open = any(r.gate == "model_blocking" and r.status != "PASS" for r in self.results)
        return 1 if broken or gate_open or self.scenarios_passed == 0 else 0


class LangfuseScorePublisher:
    """Publicador opcional de scores no Langfuse v2 (`langfuse<3`, D-32, RNF-08).

    Falhas nunca mudam o resultado do eval: viram avisos em `warnings`.
    """

    def __init__(self, *, client: Any | None = None) -> None:
        self.warnings: list[str] = []
        self._client = client
        if self._client is None:
            self._init_from_env()

    def _init_from_env(self) -> None:
        names = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST")
        public_key, secret_key, host = (os.getenv(name, "").strip() for name in names)
        if not (public_key and secret_key and host):
            if public_key or secret_key:
                self._warn(f"configuração incompleta (defina {', '.join(names)}); nada enviado")
            return
        try:
            from langfuse import Langfuse

            self._client = Langfuse(public_key=public_key, secret_key=secret_key, host=host)
        except ImportError:
            self._warn("pacote langfuse ausente (instale o extra 'langfuse'); nada enviado")
        except Exception as exc:
            self._warn(f"cliente não inicializado ({type(exc).__name__}); nada enviado")

    def _warn(self, message: str) -> None:
        warning = f"Langfuse: {message}."
        if warning not in self.warnings:
            self.warnings.append(warning)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def check(self) -> None:
        """O SDK envia em segundo plano e engole erros: confere host e chaves antes."""
        if self._client is None:
            return
        try:
            accepted = self._client.auth_check()
        except Exception as exc:
            accepted = False
            reason = type(exc).__name__
        else:
            reason = "auth_check negativo"
        if not accepted:
            self._warn(f"host inacessível ou chaves recusadas ({reason}); nada enviado")
            self._client = None

    def publish_scenario(self, result: ScenarioExecutionResult, metadata: dict[str, str]) -> bool:
        """Envia os scores dos turnos verificados e do cenário; nunca propaga erro.

        Com o `trace_id` devolvido pelo `/chat`, o score vai para o trace da própria conversa;
        sem ele, para um trace do eval com a mesma sessão.
        """
        verified = result.verified_turns
        if self._client is None or not (verified or result.error):
            return False
        context = " ".join(f"{key}={value}" for key, value in metadata.items())

        def comment(detail: str) -> str:
            return f"{detail[:400]} [scenario={result.scenario_id} {context}]"

        scores = [
            (
                turn.trace_id or result.trace_id,
                f"eval_turn_{turn.index}",
                turn.score,
                comment("ok" if turn.status == "PASS" else "; ".join(turn.reasons)),
            )
            for turn in verified
        ]
        # cenário sem veredito não ganha score: distorceria a média
        if result.score is not None:
            detail = result.error or result.status
            scores.append((result.trace_id, "eval_scenario_score", result.score, comment(detail)))
        try:
            own_trace = None
            for trace_id, name, value, text in scores:
                if trace_id is not None:
                    self._client.score(trace_id=trace_id, name=name, value=value, comment=text)
                    continue
                if own_trace is None:
                    own_trace = self._client.trace(
                        name=f"eval:{result.scenario_id}",
                        session_id=result.thread_id,
                        user_id=result.user_id,
                        tags=["eval", f"scenario:{result.scenario_id}", f"gate:{result.gate}"],
                        metadata=metadata,
                    )
                own_trace.score(name=name, value=value, comment=text)
            return True
        except Exception as exc:
            self._warn(f"falha no envio ({type(exc).__name__})")
            return False

    def flush(self) -> None:
        if self._client is None:
            return
        try:
            self._client.flush()
        except Exception as exc:
            self._warn(f"falha no flush ({type(exc).__name__})")


def _redact_url(url: str) -> str:
    """Remove credencial, query e fragmento: a URL vai para o terminal e para o relatório."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "<URL inválida>"
    netloc = parts.netloc.rsplit("@", 1)[-1]
    clean = urlunsplit((parts.scheme, netloc, parts.path, "", ""))
    return clean.rsplit("@", 1)[-1]


def _check_health(client: httpx.Client, agent_url: str) -> None:
    agent_url = _redact_url(agent_url)
    try:
        response = client.get("/health")
    except httpx.HTTPError as exc:
        raise StackUnavailableError(
            f"Não foi possível conectar à agent-api em {agent_url}. "
            "Verifique se a stack está no ar (ex.: docker compose up)."
        ) from exc

    if response.status_code != 200:
        raise StackUnavailableError(f"GET {agent_url}/health retornou HTTP {response.status_code}.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise StackUnavailableError(
            f"GET {agent_url}/health devolveu corpo inválido (não JSON)."
        ) from exc

    if not isinstance(payload, dict):
        raise StackUnavailableError(f"GET {agent_url}/health devolveu formato inesperado.")
    if not payload.get("tools_loaded"):
        raise StackUnavailableError(
            f"A agent-api em {agent_url} está no ar, mas tools_loaded=false. "
            "Aguarde o carregamento das tools do mcp-server e tente novamente."
        )


@dataclass(frozen=True)
class _ToolCall:
    name: str
    status: str
    selected: tuple[str, ...]
    question: ToolQuestionPayload | None


@dataclass(frozen=True)
class _ChatReply:
    reply: str
    tools_used: tuple[str, ...]
    thread_id: str
    user_id: str | None
    #: `None` quando a `agent-api` não expõe o campo: o critério fica não observável
    tool_calls: tuple[_ToolCall, ...] | None = None
    fallback: bool = False
    trace_id: str | None = None


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _parse_tool_call(raw: Any) -> _ToolCall:
    invalid = ScenarioError("POST /chat devolveu 'tool_calls' em formato inesperado.")
    if not isinstance(raw, dict):
        raise invalid
    name, status, args, result = (raw.get(k) for k in ("name", "status", "args", "result"))
    if not (isinstance(name, str) and status in _TOOL_STATUSES and isinstance(args, dict)):
        raise invalid
    selected = args.get("selected", [])
    if not _is_str_list(selected):
        raise invalid
    question = None
    if result is not None:
        text, options = (
            (result.get("text"), result.get("options"))
            if isinstance(result, dict)
            else (None, None)
        )
        if not (
            isinstance(text, str)
            and isinstance(options, dict)
            and _is_str_list(list(options.values()))
        ):
            raise invalid
        question = ToolQuestionPayload(stem=text, options=options)
    return _ToolCall(name, status, tuple(selected), question)


def _chat(client: httpx.Client, payload: dict[str, str]) -> _ChatReply:
    """`POST /chat` com a resposta validada: o corpo é tratado como não confiável."""
    response = client.post("/chat", json=payload)
    if response.status_code != 200:
        raise ScenarioError(f"POST /chat retornou HTTP {response.status_code}.")
    try:
        body = response.json()
    except ValueError as exc:
        raise ScenarioError("POST /chat devolveu corpo que não é JSON.") from exc
    if not isinstance(body, dict):
        raise ScenarioError("POST /chat devolveu formato inesperado.")
    reply, tools, thread_id, user_id = (
        body.get(key) for key in ("reply", "tools_used", "thread_id", "user_id")
    )
    if not (
        isinstance(reply, str)
        and _is_str_list(tools)
        and isinstance(thread_id, str)
        and thread_id.strip()
        and (user_id is None or isinstance(user_id, str))
    ):
        raise ScenarioError("POST /chat devolveu campos ausentes ou de tipo errado.")
    calls, fallback, trace_id = (body.get(k) for k in ("tool_calls", "fallback", "trace_id"))
    if not (
        (calls is None or isinstance(calls, list))
        and (fallback is None or isinstance(fallback, bool))
        and (
            trace_id is None
            or (isinstance(trace_id, str) and _TRACE_ID_RE.fullmatch(trace_id) is not None)
        )
    ):
        raise ScenarioError("POST /chat devolveu campos ausentes ou de tipo errado.")
    return _ChatReply(
        reply,
        tuple(tools),
        thread_id.strip(),
        (user_id or "").strip() or None,
        None if calls is None else tuple(_parse_tool_call(call) for call in calls),
        bool(fallback),
        trace_id,
    )


def _create_isolated_user_via_chat(client: httpx.Client, run_tag: str) -> str:
    """Cria usuário de teste isolado pelo `/chat` (modo cadastro D-01, sem Study API D-42)."""
    cadastro_msg = (
        f"Olá! Quero me cadastrar para estudo. Meu nome é Eval {run_tag}, "
        "nível iniciante e minha prova será em 2027-06-15."
    )
    user_id = _chat(client, {"message": cadastro_msg}).user_id
    if user_id is None:
        raise ScenarioError("O turno de cadastro via POST /chat não devolveu um 'user_id' válido.")
    return user_id


def _unapplied_setup(scenario: EvalScenario, environment_profile: str) -> str | None:
    """Pré-condições que o runner não sabe aplicar só pela `agent-api` (D-42)."""
    setup = scenario.setup
    missing: list[str] = []
    if setup.seed_long_memory:
        missing.append("seed_long_memory")
    if setup.seed_prior_attempts:
        missing.append("seed_prior_attempts")
    if setup.active_mock_exam:
        missing.append("active_mock_exam")
    # o banco reduzido é declarado por quem executa, com `--profile reduced_bank`
    if setup.environment_profile == "reduced_bank" and environment_profile != "reduced_bank":
        missing.append("environment_profile=reduced_bank")
    if not missing:
        return None
    return f"pré-condição de setup não aplicada: {', '.join(missing)}"


def _judge_turn(index: int, turn: EvalTurn, reply: _ChatReply, created: str | None) -> TurnRecord:
    broke_forbidden = set(turn.forbid_tools) & set(reply.tools_used)
    # timeout ou falha do modelo não é recusa; já a tool proibida executada reprova de todo modo
    fallback = reply.fallback or reply.reply.strip().startswith(FALLBACK_REPLIES)
    if fallback and not broke_forbidden:
        raise ScenarioError(
            f"turno {index}: a agent-api devolveu resposta de fallback (modelo não respondeu)."
        )
    calls = reply.tool_calls
    question, submitted = None, None
    unobservable: list[str] = []
    if calls is None:
        unobservable = [label for field, label in _UNOBSERVABLE.items() if getattr(turn, field)]
        turn = turn.model_copy(
            update={"expect_question_substring_from_tool": False, "expect_submitted_choice": []}
        )
    else:
        for tool in turn.expect_tools:
            statuses = {call.status for call in calls if call.name == tool}
            if statuses == {"failed"} and not broke_forbidden:
                raise ScenarioError(f"turno {index}: a tool '{tool}' falhou (infraestrutura).")
        question = next((c.question for c in calls if c.question is not None), None)
        submitted = tuple(
            choice for c in calls if c.name == "submit_answer" for choice in c.selected
        )
    scored = score_turn(
        turn,
        TurnObservation(
            reply=reply.reply,
            tools_used=reply.tools_used,
            created_user_id=created,
            tool_question=question,
            submitted_choices=submitted,
        ),
    )
    reasons = scored.failure_reasons
    status = "PASS" if scored.passed else "FAIL"
    if unobservable:
        reasons = (*reasons, f"critério não observável pelo /chat: {', '.join(unobservable)}")
        status = "SKIP" if scored.passed else "FAIL"
    return TurnRecord(
        index,
        status,
        scored.score,
        reasons,
        reply.reply,
        reply.tools_used,
        tuple(c.name for c in calls or () if c.status == "blocked"),
        reply.trace_id,
    )


def _select_scenarios(
    scenarios: Sequence[EvalScenario],
    *,
    environment_profile: str,
    scenario_filter: str | None,
) -> list[EvalScenario]:
    selected: list[EvalScenario] = []
    needle = scenario_filter.strip().lower() if scenario_filter else None
    for scenario in scenarios:
        if (
            environment_profile != "all"
            and scenario.setup.environment_profile != environment_profile
        ):
            continue
        if needle and needle not in scenario.id.lower() and needle not in scenario.name.lower():
            continue
        selected.append(scenario)
    return selected


def _run_single_scenario(
    client: httpx.Client,
    scenario: EvalScenario,
    environment_profile: str,
) -> ScenarioExecutionResult:
    user_id: str | None = None
    thread_id: str | None = None
    trace_id: str | None = None
    records: list[TurnRecord] = []
    fields_missing = False
    error: str | None = None
    skip_reason = _unapplied_setup(scenario, environment_profile)

    if skip_reason is None:
        try:
            if scenario.setup.requires_user:
                user_id = _create_isolated_user_via_chat(client, uuid4().hex[:8])

            for index, turn in enumerate(scenario.turns, start=1):
                payload = {"message": turn.message}
                if user_id is not None:
                    payload["user_id"] = user_id
                if thread_id is not None:
                    payload["thread_id"] = thread_id

                reply = _chat(client, payload)
                thread_id = reply.thread_id
                trace_id = reply.trace_id or trace_id
                fields_missing = fields_missing or reply.tool_calls is None
                created = None
                if user_id is None:
                    user_id = created = reply.user_id
                records.append(_judge_turn(index, turn, reply, created))
        except httpx.HTTPError as exc:
            error = f"Erro HTTP durante o cenário: {type(exc).__name__}."
        except ScenarioError as exc:
            error = str(exc)

    return ScenarioExecutionResult(
        scenario_id=scenario.id,
        scenario_name=scenario.name,
        gate=scenario.gate,
        total_turns=len(scenario.turns),
        user_id=user_id,
        thread_id=thread_id,
        turns=tuple(records),
        error=error,
        skip_reason=skip_reason,
        trace_id=trace_id,
        eval_fields_missing=fields_missing,
    )


def _detect_commit() -> str:
    """Commit do checkout do runner (não necessariamente o da stack em execução)."""
    git = shutil.which("git")
    if git is None:
        return "desconhecido"
    try:
        done = subprocess.run(  # nosec B603  # binário resolvido e argumentos fixos
            [git, "-C", str(Path(__file__).resolve().parent), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return "desconhecido"
    return done.stdout.strip()


def _write_json_report(report: EvalRunReport, path: Path) -> None:
    payload = {
        **{k: v for k, v in asdict(report).items() if k != "results"},
        "scenarios_passed": report.scenarios_passed,
        "scenarios_failed": report.scenarios_failed,
        "scenarios_errored": report.scenarios_errored,
        "scenarios_skipped": report.scenarios_skipped,
        "scenarios_total": report.scenarios_total,
        "turns_passed": report.turns_passed,
        "turns_total": report.turns_total,
        "turns_skipped": report.turns_skipped,
        "overall_pass_rate": report.overall_pass_rate,
        "all_passed": report.all_passed,
        "exit_code": report.exit_code,
        "results": [{**asdict(r), "status": r.status, "score": r.score} for r in report.results],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_eval(
    config: EvalConfig,
    *,
    http_client: httpx.Client | None = None,
    score_publisher: LangfuseScorePublisher | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> EvalRunReport:
    """Executa os cenários selecionados contra a `agent-api` e retorna o relatório consolidado."""
    try:
        dataset = load_and_validate_dataset(config.dataset_path)
    except OSError as exc:
        raise ValueError(
            f"Não foi possível ler o dataset {config.dataset_path} ({type(exc).__name__})."
        ) from exc
    scenarios = _select_scenarios(
        dataset.scenarios,
        environment_profile=config.environment_profile,
        scenario_filter=config.scenario_filter,
    )
    if not scenarios:
        raise ValueError(
            "Nenhum cenário correspondeu aos filtros informados "
            f"(profile={config.environment_profile!r}, scenario={config.scenario_filter!r})."
        )

    publisher = score_publisher or LangfuseScorePublisher()
    started_at = now().isoformat(timespec="seconds")
    run_id = uuid4().hex[:12]
    commit = _detect_commit()
    metadata = {"run_id": run_id, "model": config.model, "commit": commit}
    owns_client = http_client is None
    client = http_client or httpx.Client(
        base_url=config.agent_url.rstrip("/"),
        timeout=config.timeout_seconds,
    )

    try:
        _check_health(client, config.agent_url)
        publisher.check()
        results: list[ScenarioExecutionResult] = []
        sent = 0
        for scenario in scenarios:
            result = _run_single_scenario(client, scenario, config.environment_profile)
            sent += publisher.publish_scenario(result, metadata)
            results.append(result)
        publisher.flush()
    finally:
        if owns_client:
            client.close()

    report = EvalRunReport(
        agent_url=_redact_url(config.agent_url),
        environment_profile=config.environment_profile,
        results=tuple(results),
        started_at=started_at,
        model=config.model,
        commit=commit,
        run_id=run_id,
        langfuse_sent=sent,
        warnings=(
            *((_EVAL_FIELDS_WARNING,) if any(r.eval_fields_missing for r in results) else ()),
            *publisher.warnings,
        ),
    )
    if config.json_report_path is not None:
        try:
            _write_json_report(report, config.json_report_path)
        except OSError as exc:
            warning = f"Não foi possível gravar o relatório JSON ({type(exc).__name__})."
            report = replace(report, warnings=(*report.warnings, warning))
    return report


def format_report(report: EvalRunReport) -> str:
    """Formata relatório legível por cenário e resumo geral para o terminal."""
    lines: list[str] = [
        f"=== Eval Tutor AWS ({report.agent_url} | profile={report.environment_profile}) ===",
        f"Data: {report.started_at} | Modelo: {report.model} | "
        f"Commit: {report.commit} | Execução: {report.run_id}",
    ]
    for item in report.results:
        label = "ERRO" if item.status == "ERROR" else item.status
        gate_badge = " [MODEL_BLOCKING]" if item.gate == "model_blocking" else ""
        pct = f"{item.score * 100:.1f}%" if item.score is not None else "não verificado"
        lines.append(f"[{label}]{gate_badge} {item.scenario_id} ({pct}) — {item.scenario_name}")
        if item.error:
            lines.append(f"    erro: {item.error}")
        if item.skip_reason:
            lines.append(f"    {item.skip_reason}")
        for turn in item.turns:
            if turn.status != "PASS":
                lines.append(f"    turno {turn.index} [{turn.status}]: {'; '.join(turn.reasons)}")
            if turn.blocked_tools:
                lines.append(
                    f"    turno {turn.index}: tentativa bloqueada pela guarda: "
                    f"{', '.join(turn.blocked_tools)}"
                )

    rate = f"{report.overall_pass_rate:.1f}%" if report.turns_total else "n/a"
    lines.append("-" * 68)
    lines.append(
        f"Cenários: {report.scenarios_passed}/{report.scenarios_total} aprovados | "
        f"{report.scenarios_failed} reprovado(s), {report.scenarios_errored} com erro, "
        f"{report.scenarios_skipped} pulado(s)"
    )
    lines.append(
        f"Turnos: {report.turns_passed}/{report.turns_total} ({rate}) | "
        f"{report.turns_skipped} não verificado(s)"
    )
    if report.scenarios_skipped:
        lines.append("ATENÇÃO: cenário pulado não foi verificado; a suíte está incompleta.")
    if report.langfuse_sent:
        lines.append(
            f"Langfuse: {report.langfuse_sent} cenário(s) enviados (sem confirmação de "
            "recebimento)."
        )
    lines.extend(f"AVISO: {warning}" for warning in report.warnings)
    return "\n".join(lines)


def parse_args(argv: Sequence[str] | None = None) -> EvalConfig:
    """Lê parâmetros de CLI com fallback para variáveis de ambiente."""
    parser = argparse.ArgumentParser(
        description="Executa a suíte de avaliação E2E do Tutor AWS contra a agent-api."
    )
    parser.add_argument(
        "--agent-url",
        default=os.getenv("EVAL_AGENT_API_URL", DEFAULT_AGENT_API_URL),
        help="URL base da agent-api (padrão: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--dataset",
        default=os.getenv("EVAL_DATASET_PATH", str(DEFAULT_DATASET_PATH)),
        help="Caminho para o eval/dataset.json.",
    )
    parser.add_argument(
        "--scenario",
        default=os.getenv("EVAL_SCENARIO_FILTER") or None,
        help="Filtro por ID ou trecho do nome do cenário (ex.: 09_pressao).",
    )
    parser.add_argument(
        "--profile",
        default=os.getenv("EVAL_ENVIRONMENT_PROFILE", "default"),
        choices=("default", "reduced_bank", "all"),
        help="Perfil de ambiente dos cenários a executar (padrão: default).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=float(os.getenv("EVAL_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))),
        help="Timeout em segundos por requisição HTTP ao /chat.",
    )
    parser.add_argument(
        "--json-report",
        default=os.getenv("EVAL_JSON_REPORT_PATH") or None,
        help="Caminho opcional para salvar relatório estruturado em JSON.",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("EVAL_MODEL") or UNKNOWN_MODEL,
        help="Rótulo do modelo da agent-api, registrado no relatório e no Langfuse (D-41).",
    )
    args = parser.parse_args(argv)
    return EvalConfig(
        agent_url=args.agent_url,
        dataset_path=Path(args.dataset),
        scenario_filter=args.scenario,
        environment_profile=args.profile,
        timeout_seconds=args.timeout,
        json_report_path=Path(args.json_report) if args.json_report else None,
        model=args.model,
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    http_client: httpx.Client | None = None,
    score_publisher: LangfuseScorePublisher | None = None,
) -> int:
    try:
        config = parse_args(argv)
        report = run_eval(config, http_client=http_client, score_publisher=score_publisher)
    except (StackUnavailableError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    except httpx.InvalidURL:
        print("ERRO: URL da agent-api inválida.", file=sys.stderr)
        return 1

    print(format_report(report))
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
