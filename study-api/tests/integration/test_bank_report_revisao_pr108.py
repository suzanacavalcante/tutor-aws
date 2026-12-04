"""Acertos da revisão do PR #108 (issue #85): CLI sem engine, erros, somente leitura e agregação."""

from __future__ import annotations

import io
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import Engine, text

from app.application.use_cases.bank_report import GenerateBankReportUseCase
from app.cli import bank_report as cli
from app.cli.bank_report import main as bank_report_main
from app.cli.bank_report import run_bank_report
from app.domain.entities import Attempt, MockExam, MockExamItem, Question, User
from app.infrastructure.db import create_db_engine, create_session_factory, init_db
from app.infrastructure.repositories import (
    SQLAlchemyAttemptRepository,
    SQLAlchemyBankReportQueryRepository,
    SQLAlchemyMockExamRepository,
    SQLAlchemyQuestionRepository,
    SQLAlchemyUserRepository,
)

T0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
SENHA = "SenhaSuperSecreta123"


def _question(qid: str, *, correct: tuple[str, ...] = ("A",), active: bool = True) -> Question:
    return Question(
        id=qid,
        domain="billing_pricing_support",
        topic="pricing_models",
        difficulty="easy",
        text=f"Pergunta {qid}?",
        options={"A": "a", "B": "b", "C": "c", "D": "d"},
        correct_keys=correct,
        multi_select=len(correct) > 1,
        explanation="Explicação.",
        why_wrong={},
        services=("AWS Cloud",),
        source_ref="https://docs.aws.amazon.com/whitepapers/latest/aws-overview/",
        is_active=active,
    )


def _attempt(
    aid: str,
    user: str,
    qid: str,
    selected: tuple[str, ...],
    *,
    correct: bool,
    at: datetime = T0,
    mock_exam_id: str | None = None,
    scored: bool = True,
) -> Attempt:
    return Attempt(
        id=aid,
        user_id=user,
        question_id=qid,
        selected=selected,
        correct=correct,
        answered_at=at,
        mock_exam_id=mock_exam_id,
        scored=scored,
    )


def _seed(engine: Engine, *, users: int = 1, questions: tuple[Question, ...] = ()) -> None:
    with create_session_factory(engine)() as session:
        u_repo = SQLAlchemyUserRepository(session)
        for i in range(users):
            u_repo.create(User(id=f"zz{i}", name=f"Aluna Sigilosa{i}", level="iniciante"))
        q_repo = SQLAlchemyQuestionRepository(session)
        for q in questions:
            q_repo.upsert(q)
        session.commit()


def _report(engine: Engine) -> dict[str, Any]:
    return json.loads(run_bank_report(engine, as_json=True))


# ---------------------------------------------------------------- B1 CLI sem engine injetado


@pytest.fixture()
def file_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Engine:
    """SQLite em arquivo com schema e DATABASE_URL apontando para ele (como no contêiner)."""
    url = f"sqlite:///{tmp_path / 'banco.db'}"
    engine = create_db_engine(url)
    init_db(engine)
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.chdir(tmp_path)  # evita ler um .env do diretório do projeto
    yield engine
    engine.dispose()


def test_cli_sem_engine_le_database_url_e_emite_texto_e_json(
    file_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(file_db, users=1, questions=(_question("q-1"), _question("q-2")))
    with create_session_factory(file_db)() as session:
        SQLAlchemyAttemptRepository(session).add(_attempt("a1", "zz0", "q-1", ("A",), correct=True))
        session.commit()

    assert bank_report_main([]) == 0
    captured = capsys.readouterr()
    assert "Questões ativas: 2" in captured.out
    assert "q-1" in captured.out
    assert captured.err == ""

    assert bank_report_main(["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_active_questions"] == 2
    assert [q["question_id"] for q in data["by_question"]] == ["q-1", "q-2"]
    for forbidden in ("Aluna Sigilosa0", "zz0"):
        assert forbidden not in json.dumps(data)


# ------------------------------------------------------------- A1 erros sem traceback nem segredo


def test_cli_url_invalida_nao_vaza_senha_e_sai_com_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"usuario:{SENHA}@host-invalido")
    assert bank_report_main([]) == 2
    captured = capsys.readouterr()
    assert SENHA not in captured.out + captured.err
    assert "host-invalido" not in captured.out + captured.err
    assert captured.err.startswith("Erro:")
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_cli_banco_inacessivel_nao_vaza_url_e_sai_com_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    # Porta 1 recusa a conexão na hora; o driver psycopg é dependência do serviço.
    monkeypatch.setenv("DATABASE_URL", f"postgresql+psycopg://study_app:{SENHA}@127.0.0.1:1/study")
    assert bank_report_main([]) == 2
    captured = capsys.readouterr()
    assert SENHA not in captured.out + captured.err
    assert "127.0.0.1" not in captured.out + captured.err
    assert "Traceback" not in captured.err
    assert "Erro:" in captured.err


def test_cli_sem_database_url_explica_e_sai_com_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert bank_report_main([]) == 2
    err = capsys.readouterr().err
    assert "DATABASE_URL" in err
    assert "Traceback" not in err


def test_cli_questao_corrompida_informa_qual_e_sai_com_2(
    file_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(file_db, questions=(_question("q-ok"), _question("q-quebrada")))
    with file_db.begin() as conn:
        conn.execute(text("UPDATE questions SET options = '\"nao-e-dict\"' WHERE id='q-quebrada'"))
    assert bank_report_main([]) == 2
    captured = capsys.readouterr()
    assert "q-quebrada" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_cli_documenta_codigos_de_saida_no_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        bank_report_main(["--help"])
    assert excinfo.value.code == 0
    out = " ".join(capsys.readouterr().out.split())
    assert "Saída 0" in out and "2 em falha" in out
    assert "Códigos de saída" in (cli.__doc__ or "")


def test_stdout_e_reconfigurado_para_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = io.BytesIO()
    fake = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", fake)
    cli._use_utf8_output()
    print("Relatório — ação", file=fake)
    fake.flush()
    assert raw.getvalue().decode("utf-8").strip() == "Relatório — ação"


def test_stdout_sem_reconfigure_nao_quebra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", MagicMock(spec=[]))  # sem o método reconfigure
    cli._use_utf8_output()


# ------------------------------------------------------------------- A2 sessão somente leitura


def _fake_session(dialect: str) -> MagicMock:
    session = MagicMock()
    session.get_bind.return_value.dialect.name = dialect
    return session


def test_postgres_abre_transacao_repeatable_read_somente_leitura() -> None:
    session = _fake_session("postgresql")
    SQLAlchemyBankReportQueryRepository(session).begin_read_only_snapshot()
    (stmt,), _ = session.execute.call_args
    sql = str(stmt)
    assert "REPEATABLE READ" in sql and "READ ONLY" in sql and sql.startswith("SET TRANSACTION")


def test_sqlite_ignora_o_comando_de_snapshot() -> None:
    session = _fake_session("sqlite")
    SQLAlchemyBankReportQueryRepository(session).begin_read_only_snapshot()
    session.execute.assert_not_called()


def test_caso_de_uso_abre_o_snapshot_antes_de_qualquer_consulta() -> None:
    calls: list[str] = []
    repo = MagicMock()
    repo.begin_read_only_snapshot.side_effect = lambda: calls.append("snapshot")
    repo.list_active_questions_metadata.side_effect = lambda: calls.append("questions") or []
    repo.count_students_exhausted_by_domain.side_effect = lambda: calls.append("exh") or {}
    repo.get_finished_full_mock_repeated_stats.side_effect = lambda: (
        calls.append("mocks")
        or MagicMock(finished_full_mocks_count=0, avg_repeated_scored_count=None)
    )
    repo.count_first_attempts_by_answer.side_effect = lambda: calls.append("attempts") or []
    GenerateBankReportUseCase(repo).execute()
    assert calls[0] == "snapshot"
    assert len(calls) == 5


# ------------------------------------------------------- A3 / A6 / M7 / M8 / scored / selected


def test_primeira_tentativa_empate_em_answered_at_desempata_por_id(db_engine: Engine) -> None:
    _seed(db_engine, questions=(_question("q-1"),))
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyAttemptRepository(session)
        # Mesmo instante; ids em ordem inversa à de inserção: vence o menor id ("a-1", errada).
        repo.add(_attempt("a-2", "zz0", "q-1", ("A",), correct=True))
        repo.add(_attempt("a-1", "zz0", "q-1", ("B",), correct=False))
        session.commit()
    item = _report(db_engine)["by_question"][0]
    assert item["sample_size"] == 1
    assert item["first_attempt_accuracy_pct"] == 0.0
    assert item["option_distribution"]["B"] == 1


def test_tentativa_nao_pontuada_de_simulado_conta_como_primeira(db_engine: Engine) -> None:
    """Decisão (A/scored=false): conta; filtrar `scored` promoveria a 2ª exposição a "primeira"."""
    _seed(db_engine, questions=(_question("q-1"),))
    with create_session_factory(db_engine)() as session:
        SQLAlchemyMockExamRepository(session).create(
            MockExam(
                id="m1",
                user_id="zz0",
                kind="full",
                domain=None,
                items=(MockExamItem(position=1, question_id="q-1", scored=False),),
                started_at=T0,
            )
        )
        attempts = SQLAlchemyAttemptRepository(session)
        attempts.add(
            _attempt("n1", "zz0", "q-1", ("B",), correct=False, mock_exam_id="m1", scored=False)
        )
        attempts.add(_attempt("n2", "zz0", "q-1", ("A",), correct=True, at=T0 + timedelta(days=1)))
        session.commit()
    item = _report(db_engine)["by_question"][0]
    assert item["sample_size"] == 1
    assert item["first_attempt_accuracy_pct"] == 0.0


def test_selected_com_chave_fora_das_opcoes_entra_na_distribuicao(db_engine: Engine) -> None:
    _seed(db_engine, questions=(_question("q-1"),))
    with create_session_factory(db_engine)() as session:
        SQLAlchemyAttemptRepository(session).add(
            _attempt("a1", "zz0", "q-1", ("Z",), correct=False)
        )
        session.commit()
    item = _report(db_engine)["by_question"][0]
    assert item["option_distribution"] == {"A": 0, "B": 0, "C": 0, "D": 0, "Z": 1}
    assert item["sample_size"] == 1


def test_selecao_multipla_agrega_por_alternativa_e_em_ordens_diferentes(db_engine: Engine) -> None:
    _seed(db_engine, users=3, questions=(_question("q-m", correct=("A", "C")),))
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyAttemptRepository(session)
        repo.add(_attempt("a0", "zz0", "q-m", ("A", "C"), correct=True))
        repo.add(_attempt("a1", "zz1", "q-m", ("C", "A"), correct=True))
        repo.add(_attempt("a2", "zz2", "q-m", ("B", "C"), correct=False))
        session.commit()
    item = _report(db_engine)["by_question"][0]
    assert item["sample_size"] == 3
    assert item["option_distribution"] == {"A": 2, "B": 1, "C": 3, "D": 0}
    assert item["first_attempt_accuracy_pct"] == 66.67


def test_media_de_repetidas_ignora_dominio_nao_finalizados_e_abandonados(
    db_engine: Engine,
) -> None:
    """Mutantes: tirar `kind == full` ou `status == finished` do filtro deve quebrar este teste."""
    _seed(db_engine, users=3, questions=(_question("q-1"),))
    with create_session_factory(db_engine)() as session:
        exams = SQLAlchemyMockExamRepository(session)
        # Um aluno por completo: INV-54 permite só um completo em andamento por aluno.
        for mid, kind, domain, uid in (
            ("full-ok", "full", None, "zz0"),
            ("dom-fin", "domain", "billing_pricing_support", "zz0"),
            ("full-andamento", "full", None, "zz1"),
            ("full-abandonado", "full", None, "zz2"),
        ):
            exams.create(
                MockExam(
                    id=mid,
                    user_id=uid,
                    kind=kind,  # type: ignore[arg-type]
                    domain=domain,  # type: ignore[arg-type]
                    items=(MockExamItem(position=1, question_id="q-1", scored=True),),
                    started_at=T0,
                )
            )
        exams.finish(
            "full-ok",
            finish_mode="manual",
            finished_at=T0,
            score_pct=80.0,
            estimated_scaled_score=800,
            repeated_scored_count=10,
        )
        exams.finish(
            "dom-fin",
            finish_mode="manual",
            finished_at=T0,
            score_pct=80.0,
            estimated_scaled_score=None,
            repeated_scored_count=None,
        )
        exams.mark_abandoned("full-abandonado", finished_at=T0)
        session.commit()
    # Valores altos plantados direto no banco nas linhas que NÃO podem entrar na média.
    with db_engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE mock_exams SET repeated_scored_count = 50 "
                "WHERE id IN ('dom-fin', 'full-andamento', 'full-abandonado')"
            )
        )
    data = _report(db_engine)
    assert data["finished_full_mocks_count"] == 1
    assert data["avg_repeated_scored_in_full_mocks"] == 10.0


def test_flags_ponta_a_ponta_com_amostra_de_cinco_alunos(db_engine: Engine) -> None:
    _seed(
        db_engine,
        users=5,
        questions=(_question("q-dificil"), _question("q-facil"), _question("q-pouca")),
    )
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyAttemptRepository(session)
        for i in range(5):  # todos erram "q-dificil" escolhendo B; todos acertam "q-facil"
            repo.add(_attempt(f"d{i}", f"zz{i}", "q-dificil", ("B",), correct=False))
            repo.add(_attempt(f"f{i}", f"zz{i}", "q-facil", ("A",), correct=True))
        for i in range(4):  # 4 alunos: abaixo da amostra mínima, sem classificação
            repo.add(_attempt(f"p{i}", f"zz{i}", "q-pouca", ("B",), correct=False))
        session.commit()
    by_q = {q["question_id"]: q for q in _report(db_engine)["by_question"]}
    assert by_q["q-dificil"]["flags"] == ["low_accuracy", "distractor_beats_key"]
    assert by_q["q-facil"]["flags"] == ["high_accuracy"]
    assert by_q["q-pouca"]["flags"] == []
    assert by_q["q-pouca"]["sample_size"] == 4


def test_cli_nenhuma_saida_traz_nome_ou_id_de_aluno(
    file_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(file_db, users=2, questions=(_question("q-1"),))
    with create_session_factory(file_db)() as session:
        repo = SQLAlchemyAttemptRepository(session)
        repo.add(_attempt("a0", "zz0", "q-1", ("A",), correct=True))
        repo.add(_attempt("a1", "zz1", "q-1", ("B",), correct=False))
        session.commit()
    for argv in ([], ["--json"]):
        assert bank_report_main(argv) == 0
        captured = capsys.readouterr()
        for forbidden in ("Aluna Sigilosa", "Sigilosa", "zz0", "zz1"):
            assert forbidden not in captured.out + captured.err


# ------------------------------------------------------ ramos restantes do tratamento de erros


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (OSError("contém postgresql://u:SenhaSuperSecreta123@h/db"), "OSError"),
        (KeyError("chave"), "KeyError"),
        (AttributeError("x"), "AttributeError"),
    ],
)
def test_cli_erros_inesperados_viram_mensagem_curta_sem_o_texto_original(
    raised: Exception,
    expected: str,
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _boom(*_args: Any, **_kwargs: Any) -> str:
        raise raised

    monkeypatch.setattr(cli, "run_bank_report", _boom)
    assert bank_report_main([], engine=db_engine) == 2
    err = capsys.readouterr().err
    assert expected in err
    assert SENHA not in err and "Traceback" not in err


def test_reconfigure_que_falha_nao_derruba_o_comando(monkeypatch: pytest.MonkeyPatch) -> None:
    stream = MagicMock()
    stream.reconfigure.side_effect = ValueError("fluxo fechado")
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "stderr", stream)
    cli._use_utf8_output()


def test_dominio_desconhecido_vira_erro_de_dados_com_o_id_da_questao() -> None:
    from app.application.ports import ActiveQuestionMetadata
    from app.domain.errors import InconsistentDataError

    repo = MagicMock()
    repo.list_active_questions_metadata.return_value = [
        ActiveQuestionMetadata(
            id="q-estranha",
            domain="dominio_inexistente",  # type: ignore[arg-type]
            topic="pricing_models",
            option_keys=("A",),
            correct_keys=("A",),
        )
    ]
    with pytest.raises(InconsistentDataError, match="q-estranha"):
        GenerateBankReportUseCase(repo).execute()


# ------------------------------------------------ gabarito inválido não passa em silêncio (QA)


@pytest.mark.parametrize(
    "raw_json",
    ["[]", "null", '"AB"', '["Z"]', "[1]", '["A", 1]', '{"A": true}'],
    ids=["vazio", "null", "string-AB", "fora-das-opcoes", "item-nao-string", "misto", "dict"],
)
def test_cli_gabarito_invalido_informa_a_questao_e_sai_com_2(
    raw_json: str, file_db: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed(file_db, questions=(_question("q-ok"), _question("q-gabarito-ruim")))
    with file_db.begin() as conn:
        conn.execute(
            text("UPDATE questions SET correct_keys = :v WHERE id = 'q-gabarito-ruim'"),
            {"v": raw_json},
        )
    assert bank_report_main([]) == 2
    captured = capsys.readouterr()
    assert "dados inconsistentes" in captured.err
    assert "q-gabarito-ruim" in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_gabarito_vazio_na_regra_de_dominio_falha_alto() -> None:
    from app.domain.rules import classify_question_usage_flags

    with pytest.raises(ValueError, match="correct_keys"):
        classify_question_usage_flags(
            sample_size=5, correct_count=0, option_distribution={"A": 5}, correct_keys=[]
        )


# ---------------------------------------- ordenação exata e agregação de grupos com count > 1


def test_ordenacao_por_acerto_nao_arredonda_antes_de_comparar() -> None:
    """9998/50000 = 19,996% e 10000/50000 = 20% arredondam ambos para 20,0; só a razão exata
    põe a questão de id maior primeiro. Mutante: ordenar pelo percentual arredondado."""
    from app.application.ports import ActiveQuestionMetadata, FirstAttemptGroup

    def meta(qid: str) -> ActiveQuestionMetadata:
        return ActiveQuestionMetadata(
            id=qid,
            domain="billing_pricing_support",
            topic="pricing_models",
            option_keys=("A", "B"),
            correct_keys=("A",),
        )

    repo = MagicMock()
    repo.list_active_questions_metadata.return_value = [meta("q-1"), meta("q-2")]
    repo.count_students_exhausted_by_domain.return_value = {}
    repo.get_finished_full_mock_repeated_stats.return_value = MagicMock(
        finished_full_mocks_count=0, avg_repeated_scored_count=None
    )
    repo.count_first_attempts_by_answer.return_value = [
        FirstAttemptGroup(question_id="q-1", correct=True, selected=("A",), count=10000),
        FirstAttemptGroup(question_id="q-1", correct=False, selected=("B",), count=40000),
        FirstAttemptGroup(question_id="q-2", correct=True, selected=("A",), count=9998),
        FirstAttemptGroup(question_id="q-2", correct=False, selected=("B",), count=40002),
    ]
    report = GenerateBankReportUseCase(repo).execute()
    assert [i.first_attempt_accuracy_pct for i in report.by_question] == [20.0, 20.0]
    assert [i.question_id for i in report.by_question] == ["q-2", "q-1"]


def test_distribuicao_soma_o_count_do_grupo_e_nao_um_por_grupo(db_engine: Engine) -> None:
    """Mutante: somar 1 em vez de `group.count` na distribuição."""
    _seed(db_engine, users=5, questions=(_question("q-1"),))
    with create_session_factory(db_engine)() as session:
        repo = SQLAlchemyAttemptRepository(session)
        for i in range(3):  # 3 alunos no mesmo grupo (errada, B)
            repo.add(_attempt(f"b{i}", f"zz{i}", "q-1", ("B",), correct=False))
        for i in (3, 4):  # 2 alunos no mesmo grupo (certa, A)
            repo.add(_attempt(f"a{i}", f"zz{i}", "q-1", ("A",), correct=True))
        session.commit()
    item = _report(db_engine)["by_question"][0]
    assert item["sample_size"] == 5
    assert item["option_distribution"] == {"A": 2, "B": 3, "C": 0, "D": 0}
    assert item["first_attempt_accuracy_pct"] == 40.0


# ------------------------------------------------------- URL malformada é erro de configuração


def test_cli_url_com_porta_invalida_e_configuracao_invalida_sem_vazar_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", f"postgresql+psycopg://study_app:{SENHA}@db-secreto:abc/s")
    assert bank_report_main([]) == 2
    err = capsys.readouterr().err
    assert "configuração inválida" in err
    assert "dados inconsistentes" not in err
    for segredo in (SENHA, "db-secreto", "study_app", "Traceback"):
        assert segredo not in err
