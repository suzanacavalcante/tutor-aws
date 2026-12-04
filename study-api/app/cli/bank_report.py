"""Comando somente leitura do relatório do banco de questões (RF-33, RF-34, D-60, issue #85).

Executar no contêiner via `docker compose exec study-api python -m app.cli.bank_report`
(ou localmente com `python -m app.cli.bank_report [--json]`).
Não abre porta HTTP, não escreve no banco e não expõe nomes de alunos (RC-07, RNF-07, RNF-30).
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from sqlalchemy import Engine

from app.application.use_cases.bank_report import (
    GenerateBankReportUseCase,
    bank_report_to_dict,
    format_bank_report_text,
)
from app.config import Settings
from app.infrastructure.db import create_db_engine, create_session_factory
from app.infrastructure.repositories import SQLAlchemyBankReportQueryRepository


def run_bank_report(engine: Engine, *, as_json: bool = False) -> str:
    """Executa o relatório somente leitura sobre `engine` e retorna o texto formatado."""
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        repo = SQLAlchemyBankReportQueryRepository(session)
        report = GenerateBankReportUseCase(repo).execute()
    if as_json:
        return json.dumps(bank_report_to_dict(report), ensure_ascii=False, indent=2)
    return format_bank_report_text(report)


def main(argv: Sequence[str] | None = None, *, engine: Engine | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.bank_report",
        description="Relatório somente leitura do banco de questões (RF-33, RF-34, sem HTTP).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emite o relatório em formato JSON.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    owns_engine = engine is None
    db_engine = engine or create_db_engine(Settings.from_env().database_url)
    try:
        output = run_bank_report(db_engine, as_json=args.as_json)
        print(output)
        return 0
    finally:
        if owns_engine:
            db_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
