"""Comando somente leitura do relatório do banco de questões (RF-33, RF-34, D-60, issue #85).

Executar via `python -m app.cli.bank_report [--json]` (no contêiner da study-api;
`docker compose exec` só vale quando existir o Compose, Fase 6).
Não abre porta HTTP, não escreve no banco e não expõe nomes de alunos (RC-07, RNF-07, RNF-30).

Códigos de saída:
  0  relatório emitido em stdout;
  2  falha tratada (configuração ausente/inválida, banco inacessível, dados inconsistentes):
     mensagem curta em stderr, sem URL, host, senha nem traceback;
  2  também para argumentos inválidos (convenção do argparse).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from pydantic import ValidationError as ConfigValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from app.application.use_cases.bank_report import (
    GenerateBankReportUseCase,
    bank_report_to_dict,
    format_bank_report_text,
)
from app.config import get_settings
from app.domain.errors import InconsistentDataError
from app.infrastructure.db import create_db_engine, create_session_factory
from app.infrastructure.repositories import SQLAlchemyBankReportQueryRepository

EXIT_OK = 0
EXIT_FAILURE = 2


def run_bank_report(engine: Engine, *, as_json: bool = False) -> str:
    """Executa o relatório somente leitura sobre `engine` e retorna o texto formatado."""
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        repo = SQLAlchemyBankReportQueryRepository(session)
        report = GenerateBankReportUseCase(repo).execute()
    if as_json:
        return json.dumps(bank_report_to_dict(report), ensure_ascii=False, indent=2)
    return format_bank_report_text(report)


def _use_utf8_output() -> None:
    """Força UTF-8 na saída: o console do Windows usa cp1252 e quebraria os acentos."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except (ValueError, OSError):
                pass


def _fail(message: str) -> int:
    # Mensagens fixas ou só com o tipo do erro: o texto do driver pode trazer URL, host e senha.
    print(f"Erro: {message}", file=sys.stderr)
    return EXIT_FAILURE


def main(argv: Sequence[str] | None = None, *, engine: Engine | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli.bank_report",
        description="Relatório somente leitura do banco de questões (RF-33, RF-34, sem HTTP). "
        "Saída 0 em sucesso; 2 em falha tratada (configuração, banco ou dados inconsistentes).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emite o relatório em formato JSON.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    _use_utf8_output()

    owns_engine = engine is None
    db_engine: Engine | None = engine
    try:
        if db_engine is None:
            database_url = get_settings().database_url
            try:
                db_engine = create_db_engine(database_url)
            except (ArgumentError, ValueError):
                # URL malformada (ex.: porta "abc") ou dialeto desconhecido: erro de configuração,
                # não de dados. A mensagem do SQLAlchemy cita a URL, então não é repassada.
                return _fail("configuração inválida; verifique o formato de DATABASE_URL.")
        output = run_bank_report(db_engine, as_json=args.as_json)
    except ConfigValidationError:
        return _fail("configuração inválida; defina DATABASE_URL no ambiente.")
    except InconsistentDataError as exc:
        return _fail(f"dados inconsistentes no banco: {exc}")
    except SQLAlchemyError as exc:
        return _fail(
            f"não foi possível ler o banco ({type(exc).__name__}); verifique DATABASE_URL."
        )
    except OSError as exc:
        return _fail(f"falha de E/S ou de rede ao acessar o banco ({type(exc).__name__}).")
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        return _fail(f"dados inconsistentes no banco ({type(exc).__name__}).")
    finally:
        if owns_engine and db_engine is not None:
            db_engine.dispose()
    print(output)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
