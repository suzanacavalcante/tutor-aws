"""Interface de linha de comando da ferramenta de rascunhos e verificador de fontes.

Subcomandos:
- `generate`: gera até 20 rascunhos (D-62) com `draft: true` em `question-drafts/` (INV-74).
- `review`: executa o LLM revisor (Bedrock por padrão, Ollama como recuo D-64) sem alterar
  os rascunhos e grava o relatório de suspeitas em Markdown.
- `check-sources`: verifica `source_ref` do seed contra 404, redirecionamento e erro de rede.
- `promote-stats`: calcula a proporção de rascunhos aprovados por lote para o PR (ADR-0015).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx

from question_drafts.config import DraftToolSettings
from question_drafts.generator import DraftGenerator
from question_drafts.llm_clients import BedrockClient, LLMClient, OllamaClient
from question_drafts.paths import checked_output_file
from question_drafts.reviewer import DraftReviewer, format_approval_stats
from question_drafts.source_checker import SourceChecker
from question_drafts.source_fetcher import fetch_aws_doc_text


def _build_llm_client(
    *,
    provider: str,
    model: str | None,
    role: str,
    settings: DraftToolSettings,
) -> LLMClient:
    if provider == "ollama":
        chosen_model = model or (
            settings.ollama_generator_model
            if role == "generator"
            else settings.ollama_reviewer_model
        )
        return OllamaClient(
            model=chosen_model,
            base_url=settings.ollama_base_url,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    if provider == "bedrock":
        chosen_model = model or settings.bedrock_reviewer_model_id
        return BedrockClient(
            model_id=chosen_model,
            region_name=settings.bedrock_region,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    raise ValueError(f"Provedor não suportado: {provider!r}. Use 'ollama' ou 'bedrock'.")


def _build_parser(settings: DraftToolSettings) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="question-drafts",
        description=(
            "Ferramenta local de rascunhos CLF-C02, revisor e verificador de fontes (ADR-0015)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Gera rascunhos com draft=true em question-drafts/.")
    gen.add_argument("--domain", required=True, help="Domínio do exam_spec (D-12).")
    gen.add_argument("--topic", required=True, help="Tópico do exam_spec (D-12).")
    gen.add_argument(
        "--source-ref",
        required=True,
        help="URL HTTPS da página oficial da AWS que será o source_ref.",
    )
    gen.add_argument(
        "--count",
        type=int,
        default=5,
        help=f"Quantidade de rascunhos (1 a {settings.max_batch_size}; D-62).",
    )
    gen.add_argument(
        "--source-file",
        type=Path,
        default=None,
        help="Arquivo local opcional com o texto extraído da página AWS (evita download).",
    )
    gen.add_argument(
        "--output-dir",
        type=Path,
        default=settings.output_dir,
        help="Diretório de saída (padrão: question-drafts/, fora de seed/).",
    )
    gen.add_argument(
        "--allow-outside",
        action="store_true",
        help="Permite saída fora de question-drafts/ (nunca dentro de seed/).",
    )
    gen.add_argument(
        "--provider",
        choices=("ollama", "bedrock"),
        default="ollama",
        help="Provedor do gerador (padrão: ollama local, D-64).",
    )
    gen.add_argument("--model", default=None, help="Nome/ID do modelo (sobrescreve o padrão).")

    rev = sub.add_parser("review", help="Revisa rascunhos apontando apenas suspeitas (ADR-0015).")
    rev.add_argument("--drafts-file", type=Path, required=True, help="Arquivo JSON de rascunhos.")
    rev.add_argument(
        "--source-file",
        type=Path,
        default=None,
        help="Arquivo local opcional com texto da fonte (senão baixa do source_ref do lote).",
    )
    rev.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Caminho do relatório Markdown (padrão: <drafts-file>_review_report.md).",
    )
    rev.add_argument(
        "--allow-outside",
        action="store_true",
        help="Permite relatório fora de question-drafts/ (nunca dentro de seed/).",
    )
    rev.add_argument(
        "--force",
        action="store_true",
        help="Permite sobrescrever um relatório já existente (nunca o arquivo de rascunhos).",
    )
    rev.add_argument(
        "--provider",
        choices=("bedrock", "ollama"),
        default="bedrock",
        help="Provedor do revisor (padrão: bedrock D-64; recuo: ollama).",
    )
    rev.add_argument("--model", default=None, help="Nome/ID do modelo revisor.")

    chk = sub.add_parser("check-sources", help="Verifica source_ref do seed (RF-36, D-63).")
    chk.add_argument(
        "--seed-file",
        type=Path,
        default=settings.seed_path,
        help="Caminho do seed (padrão: study-api/seed/questions.json).",
    )
    chk.add_argument(
        "--timeout",
        type=float,
        default=settings.http_timeout_seconds,
        help="Timeout HTTP em segundos.",
    )
    chk.add_argument(
        "--include-inactive",
        action="store_true",
        help="Também verifica questões marcadas com is_active=false.",
    )
    chk.add_argument("--json", action="store_true", dest="as_json", help="Imprime saída em JSON.")

    stats = sub.add_parser(
        "promote-stats",
        help="Formata a proporção de rascunhos aprovados no lote para o PR (ADR-0015).",
    )
    stats.add_argument("--generated", type=int, required=True, help="Total de rascunhos gerados.")
    stats.add_argument("--approved", type=int, required=True, help="Total aprovados para o seed.")

    return parser


def _short_error(exc: BaseException) -> str:
    """Mensagem curta e sem detalhes sensíveis (sem traceback, URLs ou respostas de serviço)."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code} ao acessar serviço externo."
    if isinstance(exc, (httpx.HTTPError, httpx.InvalidURL)):
        return f"falha de rede/HTTP ({type(exc).__name__})."
    if isinstance(exc, FileNotFoundError):
        return f"arquivo não encontrado: {exc.filename}"
    if isinstance(exc, (ValueError, RuntimeError)):
        first_line = (str(exc).splitlines() or [""])[0]
        return first_line[:300] or type(exc).__name__
    if isinstance(exc, OSError):
        return f"erro de E/S ({type(exc).__name__})."
    return f"falha no provedor de LLM ({type(exc).__name__})."


def _expected_errors() -> tuple[type[BaseException], ...]:
    errors: tuple[type[BaseException], ...] = (
        ValueError,
        RuntimeError,
        OSError,
        httpx.HTTPError,
        httpx.InvalidURL,
    )
    try:
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:  # extra bedrock não instalado
        return errors
    return (*errors, BotoCoreError, ClientError)


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: DraftToolSettings | None = None,
    generator_client: LLMClient | None = None,
    reviewer_client: LLMClient | None = None,
    source_checker: SourceChecker | None = None,
) -> int:
    """Ponto de entrada: erros esperados viram mensagem curta em stderr com rc=2."""
    try:
        return _run(
            argv,
            settings=settings,
            generator_client=generator_client,
            reviewer_client=reviewer_client,
            source_checker=source_checker,
        )
    except _expected_errors() as exc:
        print(f"erro: {_short_error(exc)}", file=sys.stderr)
        return 2


def _run(
    argv: Sequence[str] | None = None,
    *,
    settings: DraftToolSettings | None = None,
    generator_client: LLMClient | None = None,
    reviewer_client: LLMClient | None = None,
    source_checker: SourceChecker | None = None,
) -> int:
    cfg = settings or DraftToolSettings()
    parser = _build_parser(cfg)
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "generate":
        source_text = (
            args.source_file.read_text(encoding="utf-8")
            if args.source_file is not None
            else fetch_aws_doc_text(
                args.source_ref,
                timeout_seconds=cfg.http_timeout_seconds,
                max_chars=cfg.max_source_chars,
            )
        )
        llm = generator_client or _build_llm_client(
            provider=args.provider,
            model=args.model,
            role="generator",
            settings=cfg,
        )
        result = DraftGenerator(llm, max_batch_size=cfg.max_batch_size).generate(
            domain=args.domain,
            topic=args.topic,
            source_ref=args.source_ref,
            source_text=source_text,
            count=args.count,
            output_dir=args.output_dir,
            allow_outside=args.allow_outside,
        )
        print(
            f"Rascunhos válidos: {len(result.drafts)}/{result.requested_count} | "
            f"Descartados: {len(result.discarded)} | Arquivo: {result.output_path}"
        )
        for item in result.discarded:
            print(f"  [descartado #{item.index}] {item.reason}", file=sys.stderr)
        return 0 if result.drafts else 1

    if args.command == "review":
        raw_doc = json.loads(args.drafts_file.read_text(encoding="utf-8"))
        source_ref = raw_doc.get("source_ref", "") if isinstance(raw_doc, dict) else ""
        if args.source_file is not None:
            source_text = args.source_file.read_text(encoding="utf-8")
        elif isinstance(source_ref, str) and source_ref.strip():
            source_text = fetch_aws_doc_text(
                source_ref,
                timeout_seconds=cfg.http_timeout_seconds,
                max_chars=cfg.max_source_chars,
            )
        else:
            raise ValueError(
                "Informe --source-file ou garanta 'source_ref' no arquivo de rascunhos."
            )

        report_path = checked_output_file(
            args.output or args.drafts_file.with_name(f"{args.drafts_file.stem}_review_report.md"),
            protected=args.drafts_file,
            allow_outside=args.allow_outside,
            force=args.force,
        )
        llm = reviewer_client or _build_llm_client(
            provider=args.provider,
            model=args.model,
            role="reviewer",
            settings=cfg,
        )
        report = DraftReviewer(llm).review_file(
            drafts_file=args.drafts_file,
            source_text=source_text,
            report_output_path=report_path,
        )
        print(
            f"Revisão concluída (somente suspeitas): {report.total_drafts} rascunho(s), "
            f"{report.total_suspicions} suspeita(s). Relatório: {report_path}"
        )
        return 0

    if args.command == "check-sources":
        checker = source_checker or SourceChecker(timeout_seconds=args.timeout)
        report = checker.check_seed_file(
            args.seed_file,
            include_inactive=args.include_inactive,
        )
        if args.as_json:
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(report.to_text())
        return 1 if report.has_issues else 0

    if args.command == "promote-stats":
        print(format_approval_stats(args.generated, args.approved))
        return 0

    return 2
