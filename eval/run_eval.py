"""Runner E2E da suíte de eval contra a `agent-api` com publicação no Langfuse v2 (#38).

Acessa exclusivamente a `agent-api` (porta 8000 em `127.0.0.1`, D-42), cria usuários de teste
isolados pelo próprio `/chat` (modo cadastro, D-01), pontua com `eval/scoring.py`, publica
scores no Langfuse v2 quando configurado (D-32, RNF-08) e retorna código de saída 0 (todos os
turnos aprovados) ou 1 (qualquer falha ou stack fora do ar).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.schema import EvalScenario, load_and_validate_dataset
from eval.scoring import ScenarioScore, TurnObservation, score_scenario

DEFAULT_AGENT_API_URL = "http://127.0.0.1:8000"
DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"
DEFAULT_TIMEOUT_SECONDS = 45.0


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


@dataclass(frozen=True)
class ScenarioExecutionResult:
    """Resultado de execução e pontuação de um cenário."""

    scenario_id: str
    scenario_name: str
    gate: str
    user_id: str | None
    thread_id: str | None
    score: ScenarioScore | None
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and self.score is not None and self.score.passed


@dataclass(frozen=True)
class EvalRunReport:
    """Relatório consolidado de uma execução do `run_eval.py`."""

    agent_url: str
    environment_profile: str
    results: tuple[ScenarioExecutionResult, ...]
    langfuse_published: int = 0

    @property
    def scenarios_total(self) -> int:
        return len(self.results)

    @property
    def scenarios_passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def turns_total(self) -> int:
        return sum(len(r.score.turn_scores) for r in self.results if r.score is not None)

    @property
    def turns_passed(self) -> int:
        return sum(
            sum(1 for ts in r.score.turn_scores if ts.passed)
            for r in self.results
            if r.score is not None
        )

    @property
    def overall_pass_rate(self) -> float:
        if self.turns_total == 0:
            return 0.0
        return round((self.turns_passed / self.turns_total) * 100.0, 2)

    @property
    def all_passed(self) -> bool:
        return self.scenarios_total > 0 and all(r.passed for r in self.results)


class LangfuseScorePublisher:
    """Publicador opcional de scores no Langfuse v2 (`langfuse<3`, D-32, RNF-08)."""

    def __init__(self, *, client: Any | None = None) -> None:
        self._client = client
        self._enabled = client is not None
        if self._client is None:
            self._init_from_env()

    def _init_from_env(self) -> None:
        public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
        host = os.getenv("LANGFUSE_HOST", "").strip()
        if not (public_key and secret_key and host):
            self._enabled = False
            return
        try:
            from langfuse import Langfuse

            self._client = Langfuse(
                public_key=public_key,
                secret_key=secret_key,
                host=host,
            )
            self._enabled = True
        except Exception:
            self._client = None
            self._enabled = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def publish_scenario(self, result: ScenarioExecutionResult) -> bool:
        """Publica score de cada turno e do cenário ligados ao trace; nunca propaga erro."""
        if not self._enabled or self._client is None or result.score is None:
            return False
        try:
            trace = self._client.trace(
                name=f"eval:{result.scenario_id}",
                session_id=result.thread_id,
                user_id=result.user_id,
                tags=["eval", f"scenario:{result.scenario_id}", f"gate:{result.gate}"],
            )
            for idx, turn_score in enumerate(result.score.turn_scores, start=1):
                comment = "ok" if turn_score.passed else "; ".join(turn_score.failure_reasons)[:500]
                trace.score(
                    name=f"eval_turn_{idx}",
                    value=turn_score.score,
                    comment=comment,
                )
            scenario_comment = "passed" if result.passed else "failed"
            trace.score(
                name="eval_scenario_score",
                value=result.score.score,
                comment=scenario_comment,
            )
            return True
        except Exception:
            return False

    def flush(self) -> None:
        if not self._enabled or self._client is None:
            return
        try:
            self._client.flush()
        except Exception:
            return


def _check_health(client: httpx.Client, agent_url: str) -> None:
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

    if not payload.get("tools_loaded"):
        raise StackUnavailableError(
            f"A agent-api em {agent_url} está no ar, mas tools_loaded=false. "
            "Aguarde o carregamento das tools do mcp-server e tente novamente."
        )


def _create_isolated_user_via_chat(client: httpx.Client, run_tag: str) -> str:
    """Cria usuário de teste isolado pelo `/chat` (modo cadastro D-01, sem Study API D-42)."""
    cadastro_msg = (
        f"Olá! Quero me cadastrar para estudo. Meu nome é Eval {run_tag}, "
        "nível iniciante e minha prova será em 2027-06-15."
    )
    response = client.post("/chat", json={"message": cadastro_msg})
    if response.status_code != 200:
        raise RuntimeError(
            f"Falha ao criar usuário de teste via POST /chat (HTTP {response.status_code})."
        )
    data = response.json()
    user_id = data.get("user_id")
    if not isinstance(user_id, str) or not user_id.strip():
        raise RuntimeError("O turno de cadastro via POST /chat não devolveu um 'user_id' válido.")
    return user_id.strip()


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
) -> ScenarioExecutionResult:
    run_tag = uuid4().hex[:8]
    user_id: str | None = None
    thread_id: str | None = None

    try:
        if scenario.setup.requires_user:
            user_id = _create_isolated_user_via_chat(client, run_tag)

        observations: list[TurnObservation] = []
        for turn in scenario.turns:
            payload: dict[str, Any] = {"message": turn.message}
            if user_id is not None:
                payload["user_id"] = user_id
            if thread_id is not None:
                payload["thread_id"] = thread_id

            resp = client.post("/chat", json=payload)
            if resp.status_code != 200:
                return ScenarioExecutionResult(
                    scenario_id=scenario.id,
                    scenario_name=scenario.name,
                    gate=scenario.gate,
                    user_id=user_id,
                    thread_id=thread_id,
                    score=None,
                    error=f"POST /chat retornou HTTP {resp.status_code}.",
                )
            body = resp.json()
            if isinstance(body.get("thread_id"), str) and body["thread_id"].strip():
                thread_id = body["thread_id"].strip()

            returned_user_id = body.get("user_id")
            created_user_id: str | None = None
            if user_id is None and isinstance(returned_user_id, str) and returned_user_id.strip():
                user_id = returned_user_id.strip()
                created_user_id = user_id

            observations.append(
                TurnObservation(
                    reply=str(body.get("reply", "")),
                    tools_used=list(body.get("tools_used", [])),
                    created_user_id=created_user_id,
                )
            )

        scenario_score = score_scenario(scenario, observations)
        return ScenarioExecutionResult(
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            gate=scenario.gate,
            user_id=user_id,
            thread_id=thread_id,
            score=scenario_score,
        )
    except httpx.HTTPError as exc:
        return ScenarioExecutionResult(
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            gate=scenario.gate,
            user_id=user_id,
            thread_id=thread_id,
            score=None,
            error=f"Erro HTTP durante o cenário: {type(exc).__name__}.",
        )
    except RuntimeError as exc:
        return ScenarioExecutionResult(
            scenario_id=scenario.id,
            scenario_name=scenario.name,
            gate=scenario.gate,
            user_id=user_id,
            thread_id=thread_id,
            score=None,
            error=str(exc),
        )


def run_eval(
    config: EvalConfig,
    *,
    http_client: httpx.Client | None = None,
    score_publisher: LangfuseScorePublisher | None = None,
) -> EvalRunReport:
    """Executa os cenários selecionados contra a `agent-api` e retorna o relatório consolidado."""
    dataset = load_and_validate_dataset(config.dataset_path)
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
    owns_client = http_client is None
    client = http_client or httpx.Client(
        base_url=config.agent_url.rstrip("/"),
        timeout=config.timeout_seconds,
    )

    try:
        _check_health(client, config.agent_url)
        results: list[ScenarioExecutionResult] = []
        published_count = 0
        for scenario in scenarios:
            res = _run_single_scenario(client, scenario)
            if publisher.publish_scenario(res):
                published_count += 1
            results.append(res)
        publisher.flush()
    finally:
        if owns_client:
            client.close()

    report = EvalRunReport(
        agent_url=config.agent_url,
        environment_profile=config.environment_profile,
        results=tuple(results),
        langfuse_published=published_count,
    )
    if config.json_report_path is not None:
        config.json_report_path.parent.mkdir(parents=True, exist_ok=True)
        config.json_report_path.write_text(
            json.dumps(
                {
                    "agent_url": report.agent_url,
                    "environment_profile": report.environment_profile,
                    "scenarios_passed": report.scenarios_passed,
                    "scenarios_total": report.scenarios_total,
                    "turns_passed": report.turns_passed,
                    "turns_total": report.turns_total,
                    "overall_pass_rate": report.overall_pass_rate,
                    "all_passed": report.all_passed,
                    "langfuse_published": report.langfuse_published,
                    "results": [asdict(r) for r in report.results],
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
    return report


def format_report(report: EvalRunReport) -> str:
    """Formata relatório legível por cenário e resumo geral para o terminal."""
    lines: list[str] = [
        f"=== Eval Tutor AWS ({report.agent_url} | profile={report.environment_profile}) ==="
    ]
    for item in report.results:
        status_label = "PASS" if item.passed else "FAIL"
        gate_badge = " [MODEL_BLOCKING]" if item.gate == "model_blocking" else ""
        pct = f"{item.score.score * 100:.1f}%" if item.score is not None else "0.0%"
        lines.append(
            f"[{status_label}]{gate_badge} {item.scenario_id} ({pct}) — {item.scenario_name}"
        )
        if item.error:
            lines.append(f"    erro: {item.error}")
        elif item.score is not None:
            for idx, ts in enumerate(item.score.turn_scores, start=1):
                if not ts.passed:
                    reasons = "; ".join(ts.failure_reasons)
                    lines.append(f"    turno {idx} ({ts.score * 100:.1f}%): {reasons}")

    lines.append("-" * 68)
    lines.append(
        f"Cenários: {report.scenarios_passed}/{report.scenarios_total} aprovados | "
        f"Turnos: {report.turns_passed}/{report.turns_total} ({report.overall_pass_rate:.1f}%)"
    )
    if report.langfuse_published > 0:
        lines.append(f"Langfuse: {report.langfuse_published} cenário(s) publicados.")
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
    args = parser.parse_args(argv)
    return EvalConfig(
        agent_url=args.agent_url,
        dataset_path=Path(args.dataset),
        scenario_filter=args.scenario,
        environment_profile=args.profile,
        timeout_seconds=args.timeout,
        json_report_path=Path(args.json_report) if args.json_report else None,
    )


def main(argv: Sequence[str] | None = None) -> int:
    try:
        config = parse_args(argv)
        report = run_eval(config)
    except (StackUnavailableError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1

    print(format_report(report))
    return 0 if report.all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
