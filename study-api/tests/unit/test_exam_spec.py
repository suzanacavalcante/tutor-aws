"""Testes do exam_spec (issue #11; RN-01, RNF-21, INV-51, D-12, D-57)."""

import ast
import sys
from datetime import date
from pathlib import Path
from typing import get_args

import pytest

from app.domain import exam_spec as spec

APP_DIR = Path(spec.__file__).resolve().parents[1]


# --- Domínios ---------------------------------------------------------------------------


def test_soma_dos_pesos_dos_dominios_e_100():
    assert sum(d.weight for d in spec.DOMAINS) == 100


def test_pesos_oficiais_do_clf_c02():
    assert [d.weight for d in spec.DOMAINS] == [24, 30, 34, 12]


def test_ids_de_dominio_sao_unicos():
    ids = [d.id for d in spec.DOMAINS]
    assert len(ids) == len(set(ids)) == 4


def test_dominios_tem_nomes_em_pt_e_en():
    for d in spec.DOMAINS:
        assert d.name_pt.strip()
        assert d.name_en.strip()
        assert d.weight > 0


def test_literal_de_dominio_igual_a_domains():
    assert set(get_args(spec.DomainId)) == set(spec.DOMAIN_IDS)
    assert len(get_args(spec.DomainId)) == len(spec.DOMAINS)


# --- Tópicos ----------------------------------------------------------------------------


def test_ids_de_topico_sao_unicos():
    ids = [t.id for t in spec.TOPICS]
    assert len(ids) == len(set(ids))


def test_todo_topico_pertence_a_um_dominio():
    for t in spec.TOPICS:
        assert t.domain_id in spec.DOMAINS_BY_ID, t.id


def test_ha_19_topicos_distribuidos_4_4_8_3():
    assert len(spec.TOPICS) == 19
    por_dominio = [len(spec.topics_of(d.id)) for d in spec.DOMAINS]
    assert por_dominio == [4, 4, 8, 3]


def test_todo_dominio_tem_ao_menos_um_topico():
    for d in spec.DOMAINS:
        assert spec.topics_of(d.id), d.id


def test_task_statements_unicos_e_coerentes_com_o_dominio():
    codigos = [t.task_statement for t in spec.TOPICS]
    assert len(codigos) == len(set(codigos))
    numero_do_dominio = {d.id: str(i) for i, d in enumerate(spec.DOMAINS, start=1)}
    for t in spec.TOPICS:
        assert t.task_statement.startswith(numero_do_dominio[t.domain_id] + "."), t.id


def test_topicos_tem_nomes_em_pt_e_en():
    for t in spec.TOPICS:
        assert t.name_pt.strip(), t.id
        assert t.name_en.strip(), t.id


# Cópia literal do guia oficial (CLF-C02, task statements 1.1 a 4.3): qualquer
# divergência no exam_spec precisa ser conferida contra o guia antes de mudar aqui.
TASK_STATEMENTS_DO_GUIA = [
    ("1.1", "Benefits of the AWS Cloud"),
    ("1.2", "Design principles of the AWS Cloud"),
    ("1.3", "Benefits of and strategies for migration to the AWS Cloud"),
    ("1.4", "Concepts of cloud economics"),
    ("2.1", "AWS shared responsibility model"),
    ("2.2", "AWS Cloud security, governance, and compliance concepts"),
    ("2.3", "AWS access management capabilities"),
    ("2.4", "Components and resources for security"),
    ("3.1", "Methods of deploying and operating in the AWS Cloud"),
    ("3.2", "AWS global infrastructure"),
    ("3.3", "AWS compute services"),
    ("3.4", "AWS database services"),
    ("3.5", "AWS network services"),
    ("3.6", "AWS storage services"),
    (
        "3.7",
        "AWS artificial intelligence and machine learning (AI/ML) services and analytics services",
    ),
    ("3.8", "Services from other in-scope AWS service categories"),
    ("4.1", "AWS pricing models"),
    ("4.2", "Resources for billing, budget, and cost management"),
    ("4.3", "AWS technical resources and AWS Support options"),
]


def test_task_statements_e_nomes_en_conferem_com_o_guia():
    assert [(t.task_statement, t.name_en) for t in spec.TOPICS] == TASK_STATEMENTS_DO_GUIA


def test_literal_de_topico_igual_a_topics():
    assert set(get_args(spec.TopicId)) == set(spec.TOPIC_IDS)
    assert len(get_args(spec.TopicId)) == len(spec.TOPICS)


def test_topics_of_dominio_desconhecido_e_erro():
    with pytest.raises(KeyError):
        spec.topics_of("dominio_que_nao_existe")


def test_consultas_sao_somente_leitura():
    with pytest.raises(TypeError):
        spec.DOMAINS_BY_ID["novo"] = spec.DOMAINS[0]  # type: ignore[index]
    with pytest.raises(TypeError):
        spec.TOPICS_BY_ID["novo"] = spec.TOPICS[0]  # type: ignore[index]


# --- Formato da prova e nota --------------------------------------------------------------


def test_valores_oficiais_do_exame():
    assert spec.EXAM_CODE == "CLF-C02"
    assert spec.TOTAL_QUESTIONS == 65
    assert spec.SCORED_QUESTIONS == 50
    assert spec.UNSCORED_QUESTIONS == 15
    assert spec.DURATION_MINUTES == 90
    assert spec.SCALE_MIN == 100
    assert spec.SCALE_MAX == 1000
    assert spec.PASSING_SCALED_SCORE == 700


def test_pontuadas_mais_nao_pontuadas_somam_o_total():
    assert spec.SCORED_QUESTIONS + spec.UNSCORED_QUESTIONS == spec.TOTAL_QUESTIONS


def test_nota_de_aprovacao_esta_dentro_da_escala():
    assert spec.SCALE_MIN < spec.PASSING_SCALED_SCORE <= spec.SCALE_MAX


# --- Fonte e data de verificação -----------------------------------------------------------


def test_fontes_sao_urls_https_da_aws():
    assert spec.GUIDE_URL.startswith("https://docs.aws.amazon.com/")
    assert spec.EXAM_PAGE_URL.startswith("https://aws.amazon.com/")


def test_data_de_verificacao_registrada():
    assert isinstance(spec.VERIFIED_ON, date)
    assert spec.VERIFIED_ON >= spec.GUIDE_VERSION_DATE
    assert spec.GUIDE_VERSION


# --- Arquitetura: domain só com a biblioteca padrão; valores do exame em um lugar só ------


def test_exam_spec_importa_so_biblioteca_padrao():
    arvore = ast.parse(Path(spec.__file__).read_text(encoding="utf-8"))
    raizes = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            raizes.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            raizes.add(no.module.split(".")[0])
    fora_da_stdlib = {r for r in raizes if r not in sys.stdlib_module_names}
    assert not fora_da_stdlib, fora_da_stdlib


def test_valores_do_exame_nao_aparecem_fora_do_exam_spec():
    # Busca textual por valores que só podem ser definidos no exam_spec (RNF-21).
    proibidos = [spec.EXAM_CODE, spec.GUIDE_URL, spec.EXAM_PAGE_URL, spec.EXAM_NAME]
    for arquivo in APP_DIR.rglob("*.py"):
        if arquivo.name == "exam_spec.py":
            continue
        texto = arquivo.read_text(encoding="utf-8")
        for valor in proibidos:
            assert valor not in texto, f"{valor!r} repetido em {arquivo}"


def test_ids_de_dominio_e_topico_nao_aparecem_como_string_fora_do_exam_spec():
    # Ids só entram no código pelo exam_spec (constantes ou Literal); uma string solta
    # igual a um id é uma cópia que não acompanharia uma mudança do guia (RNF-21).
    ids = set(spec.DOMAIN_IDS) | set(spec.TOPIC_IDS)
    for arquivo in APP_DIR.rglob("*.py"):
        if arquivo.name == "exam_spec.py":
            continue
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Constant) and isinstance(no.value, str):
                assert no.value not in ids, f"{no.value!r} repetido em {arquivo}:{no.lineno}"
