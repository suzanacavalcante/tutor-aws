"""Testes automatizados de validação do banco de questões (`seed/questions.json`, issue #23).

Cobre INV-04 a INV-08, INV-64, INV-72, INV-74, D-12, D-37, D-54, D-58, Q-04,
RF-03, RF-31, RN-08, RN-11 (itens 4, 6 e 7) e RN-12.

Não faz chamadas de rede (RNF-17): a verificação HTTP dos links `source_ref` fica na F1-17 (#84).
"""

import copy
import difflib
import json
import random
import re
import string
import unicodedata
import warnings
from collections import Counter
from typing import Any
from urllib.parse import urlparse

import pytest

from app.domain.exam_spec import (
    DOMAIN_IDS,
    DOMAINS_BY_ID,
    TOPIC_IDS,
    TOPICS_BY_ID,
    TOTAL_QUESTIONS,
    DomainId,
)
from app.domain.rules import full_mock_exam_targets
from app.infrastructure.seed import DEFAULT_SEED_PATH

SEMVER_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
VALID_DIFFICULTIES = frozenset({"easy", "medium", "hard"})
#: RN-08: nenhum valor monetário em NENHUM campo de texto (enunciado, alternativas, explicações).
PRICE_PATTERN = re.compile(
    r"(\$|€|£|\bUSD\b|\bEUR\b|\bBRL\b|\b\d+([.,]\d+)?\s*(dollars?|cents?|euros?|reais|real)\b"
    r"|\bper\s+(hour|month|gb|tb)\b)",
    re.IGNORECASE,
)

#: Vazamento de gabarito dentro do enunciado (heurística; o gabarito só vive em `correct_keys`).
ANSWER_LEAK_PATTERN = re.compile(
    r"(correct\s+answer|right\s+answer|the\s+answer\s+is|\banswer\s*:\s*\(?[A-E]\b"
    r"|\bresposta\s*:\s*\(?[A-E]\b|resposta\s+(correta|certa)|gabarito)",
    re.IGNORECASE,
)

#: Invisíveis e de substituição proibidos (BOM, zero-width, U+FFFD).
FORBIDDEN_CHARS = frozenset(chr(c) for c in (0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0xFFFD))
#: Mojibake típico de UTF-8 lido como Latin-1/CP1252 ("Ã§", "Ã£", "â€"...).
MOJIBAKE_PATTERN = re.compile(f"{chr(0xC3)}[{chr(0x80)}-{chr(0xBF)}]|{chr(0xE2)}{chr(0x20AC)}")

#: Id: minúsculas, dígitos e hífens, sem espaços (o seed real usa `cc-001`; D-37 permite sufixos).
QUESTION_ID_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
VALID_OPTION_KEYS = frozenset("ABCDE")
ALLOWED_FIELDS = frozenset(
    {
        "id",
        "domain",
        "topic",
        "difficulty",
        "text",
        "options",
        "correct_keys",
        "multi_select",
        "explanation",
        "why_wrong",
        "services",
        "source_ref",
        "is_active",
        "draft",  # fiscalizado à parte (INV-74)
    }
)
#: Limites de tamanho por campo (o real tem no máximo 220/128/210/151 caracteres).
MAX_LEN_TEXT = 1000
MAX_LEN_OPTION = 500
MAX_LEN_EXPLANATION = 2000
MAX_LEN_WHY_WRONG = 1000
MAX_LEN_SOURCE_REF = 500
MAX_LEN_SERVICE = 100

#: Similaridade mínima do `text` normalizado (difflib) para acusar duplicata. O par real mais
#: parecido (sc-001/sc-002) tem 0,73; alternativas parcialmente compartilhadas (cc-006/cc-008)
#: são legítimas, por isso só acusa conjunto de alternativas IDÊNTICO ou enunciado >= 0,9.
DUPLICATE_TEXT_SIMILARITY = 0.9

#: Hosts aceitos em `source_ref`: documentação oficial da AWS.
AWS_ROOT_HOST = "aws.amazon.com"

#: Allowlist estática (sem rede) de serviços/conceitos do escopo do CLF-C02: união dos `services`
#: do seed real (lote 1) com os serviços citados no guia oficial do exame. Ao adicionar serviço
#: novo num lote, inclua-o aqui conscientemente (revisão humana no PR do lote, D-54).
CLF_C02_SERVICES = frozenset(
    {
        # Conceitos transversais usados como "serviço" no seed
        "AWS Cloud",
        "AWS Global Infrastructure",
        "AWS Shared Responsibility Model",
        "AWS Well-Architected Framework",
        "AWS Well-Architected Tool",
        "AWS Cloud Adoption Framework",
        # Computação e contêineres
        "Amazon EC2",
        "Amazon EC2 Auto Scaling",
        "AWS Auto Scaling",
        "AWS Lambda",
        "AWS Elastic Beanstalk",
        "AWS Batch",
        "Amazon Lightsail",
        "AWS Outposts",
        "AWS App Runner",
        "AWS Fargate",
        "Amazon ECS",
        "Amazon EKS",
        "Amazon ECR",
        # Armazenamento
        "Amazon S3",
        "Amazon S3 Glacier",
        "Amazon EBS",
        "Amazon EFS",
        "Amazon FSx",
        "AWS Backup",
        "AWS Storage Gateway",
        "AWS Elastic Disaster Recovery",
        # Banco de dados
        "Amazon RDS",
        "Amazon Aurora",
        "Amazon DynamoDB",
        "Amazon ElastiCache",
        "Amazon Neptune",
        "Amazon DocumentDB",
        "Amazon Redshift",
        "AWS Database Migration Service",
        # Rede e entrega de conteúdo
        "Amazon VPC",
        "Amazon CloudFront",
        "Amazon Route 53",
        "AWS Direct Connect",
        "AWS Global Accelerator",
        "AWS Transit Gateway",
        "AWS VPN",
        "AWS PrivateLink",
        "Elastic Load Balancing",
        "Amazon API Gateway",
        # Segurança, identidade e conformidade
        "AWS IAM",
        "AWS IAM Identity Center",
        "AWS Organizations",
        "AWS Artifact",
        "AWS Audit Manager",
        "AWS Certificate Manager",
        "AWS CloudHSM",
        "Amazon Cognito",
        "Amazon Detective",
        "AWS Directory Service",
        "AWS Firewall Manager",
        "Amazon GuardDuty",
        "Amazon Inspector",
        "AWS KMS",
        "Amazon Macie",
        "AWS Network Firewall",
        "AWS Resource Access Manager",
        "AWS Secrets Manager",
        "AWS Security Hub",
        "AWS Shield",
        "AWS WAF",
        # Gerenciamento e governança
        "AWS CloudFormation",
        "AWS CDK",
        "AWS CLI",
        "AWS CloudTrail",
        "Amazon CloudWatch",
        "AWS Config",
        "AWS Control Tower",
        "AWS Health Dashboard",
        "AWS License Manager",
        "AWS Management Console",
        "AWS Service Catalog",
        "AWS Systems Manager",
        "AWS Trusted Advisor",
        "AWS Support",
        "AWS Compute Optimizer",
        # Custos e faturamento
        "AWS Billing",
        "AWS Budgets",
        "AWS Cost Explorer",
        "AWS Cost and Usage Report",
        "AWS Pricing Calculator",
        "AWS Savings Plans",
        "AWS Marketplace",
        # Migração e transferência
        "AWS Application Migration Service",
        "AWS Application Discovery Service",
        "AWS Migration Hub",
        "AWS Migration Evaluator",
        "AWS Snowball Edge",
        "AWS Snowcone",
        "AWS Snowmobile",
        "AWS DataSync",
        "AWS Transfer Family",
        # Integração de aplicações, analytics e IA/ML
        "Amazon SQS",
        "Amazon SNS",
        "Amazon EventBridge",
        "AWS Step Functions",
        "Amazon Athena",
        "Amazon EMR",
        "AWS Glue",
        "Amazon Kinesis",
        "Amazon OpenSearch Service",
        "Amazon QuickSight",
        "Amazon Bedrock",
        "Amazon SageMaker",
        "Amazon Comprehend",
        "Amazon Kendra",
        "Amazon Lex",
        "Amazon Polly",
        "Amazon Rekognition",
        "Amazon Textract",
        "Amazon Transcribe",
        "Amazon Translate",
        "Amazon Q",
        # Outros do guia (aplicações, desenvolvedor, usuário final, IoT)
        "Amazon Connect",
        "Amazon SES",
        "AWS Amplify",
        "AWS AppSync",
        "AWS IoT Core",
        "AWS CodeBuild",
        "AWS CodeCommit",
        "AWS CodeDeploy",
        "AWS CodePipeline",
        "AWS X-Ray",
        "Amazon AppStream 2.0",
        "Amazon WorkSpaces",
    }
)

#: Tolerância documentada de distribuição por domínio em relação aos pesos oficiais do `exam_spec`.
DOMAIN_WEIGHT_TOLERANCE_PP = 5.0
#: Limite máximo de concentração em uma única letra do gabarito (RN-11 item 2).
MAX_CORRECT_LETTER_SHARE = 0.40


def _load_raw_seed() -> dict[str, Any]:
    return dict(json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8")))


def _is_valid_https_url(value: Any) -> bool:
    """HTTPS em host oficial da AWS, sem credenciais e sem porta fora do padrão."""
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = urlparse(value.strip())
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != "https" or not host:
        return False
    if parsed.username is not None or parsed.password is not None or port not in (None, 443):
        return False
    return host == AWS_ROOT_HOST or host.endswith("." + AWS_ROOT_HOST)


def _normalize(value: str) -> str:
    """Minúsculas, sem pontuação e com espaços colapsados (comparação de duplicatas)."""
    return " ".join(re.sub(r"[^\w\s]", " ", value.lower()).split())


def _text_fields(q: dict[str, Any]) -> list[tuple[str, str]]:
    """Todos os campos de texto livre da questão, como pares (nome, valor)."""
    fields: list[tuple[str, Any]] = [
        ("text", q.get("text")),
        ("explanation", q.get("explanation")),
        ("source_ref", q.get("source_ref")),
    ]
    for container, name in (("options", "options"), ("why_wrong", "why_wrong")):
        values = q.get(container)
        if isinstance(values, dict):
            fields.extend((f"{name}[{k!r}]", v) for k, v in values.items())
    return [(name, value) for name, value in fields if isinstance(value, str)]


def _bad_chars(value: str) -> list[str]:
    """Classes de caracteres proibidos presentes em `value` (vazio se estiver limpo)."""
    found: list[str] = []
    if any(unicodedata.category(c) == "Cc" and c not in "\n\t" for c in value):
        found.append("caractere de controle")
    if any(c in FORBIDDEN_CHARS for c in value):
        found.append("zero-width/BOM/U+FFFD")
    if MOJIBAKE_PATTERN.search(value):
        found.append("mojibake")
    return found


def _check_text_hygiene(label: str, q: dict[str, Any], errors: list[str]) -> None:
    for name, value in _text_fields(q):
        for kind in _bad_chars(value):
            errors.append(f"questão {label}: {kind} em {name}")
        if name != "source_ref" and PRICE_PATTERN.search(value):
            errors.append(f"questão {label}: possível padrão de preço em {name} (RN-08, INV-08)")
    text = q.get("text")
    if isinstance(text, str) and ANSWER_LEAK_PATTERN.search(text):
        errors.append(f"questão {label}: possível vazamento de gabarito em text (RN-11)")


def _check_lengths(label: str, q: dict[str, Any], errors: list[str]) -> None:
    limits = (
        ("text", q.get("text"), MAX_LEN_TEXT),
        ("explanation", q.get("explanation"), MAX_LEN_EXPLANATION),
        ("source_ref", q.get("source_ref"), MAX_LEN_SOURCE_REF),
    )
    checks = [(n, v, m) for n, v, m in limits if isinstance(v, str)]
    for container, limit in (("options", MAX_LEN_OPTION), ("why_wrong", MAX_LEN_WHY_WRONG)):
        values = q.get(container)
        if isinstance(values, dict):
            checks.extend((f"{container}[{k!r}]", v, limit) for k, v in values.items())
    for name, value, limit in checks:
        if isinstance(value, str) and len(value) > limit:
            errors.append(f"questão {label}: {name} excede {limit} caracteres ({len(value)})")


def _check_services(label: str, services: Any, errors: list[str]) -> None:
    if (
        not isinstance(services, list)
        or not services
        or any(not isinstance(s, str) or not s.strip() for s in services)
    ):
        errors.append(f"questão {label}: services deve ser lista não vazia de strings")
        return
    for s in services:
        if len(s) > MAX_LEN_SERVICE:
            errors.append(f"questão {label}: service excede {MAX_LEN_SERVICE} caracteres")
        elif s not in CLF_C02_SERVICES:
            errors.append(f"questão {label}: service {s!r} fora da allowlist do CLF-C02")


def _find_duplicate_questions(active: list[dict[str, Any]]) -> list[str]:
    """Pares de questões ATIVAS com ids diferentes e conteúdo idêntico ou quase (RN-11)."""
    prepared: list[tuple[str, str, frozenset[str]]] = []
    for q in active:
        text, options = q.get("text"), q.get("options")
        if isinstance(text, str) and isinstance(options, dict):
            opts = frozenset(_normalize(v) for v in options.values() if isinstance(v, str))
            # trunca: texto gigante já falha no limite de tamanho e difflib é quadrático
            prepared.append((str(q.get("id")), _normalize(text[:MAX_LEN_TEXT]), opts))
    errors: list[str] = []
    matcher = difflib.SequenceMatcher(autojunk=False)
    for i, (id_b, text_b, opts_b) in enumerate(prepared):
        matcher.set_seq2(text_b)  # o seq2 é indexado uma vez e reaproveitado nas comparações
        for id_a, text_a, opts_a in prepared[:i]:
            if id_a == id_b:
                continue  # id duplicado já é reportado à parte (INV-04)
            same_options = opts_a == opts_b
            matcher.set_seq1(text_a)
            # limites superiores baratos evitam o ratio() completo (quadrático) na maioria dos pares
            similar = (
                matcher.real_quick_ratio() >= DUPLICATE_TEXT_SIMILARITY
                and matcher.quick_ratio() >= DUPLICATE_TEXT_SIMILARITY
                and matcher.ratio() >= DUPLICATE_TEXT_SIMILARITY
            )
            if similar or same_options:
                errors.append(
                    f"questões {id_a} e {id_b}: duplicadas ou quase (text "
                    f"{'similar' if similar else 'distinto'}, alternativas "
                    f"{'idênticas' if same_options else 'distintas'}; RN-11)"
                )
    return errors


def validate_seed_document(raw: dict[str, Any]) -> list[str]:
    """Valida todas as regras de integridade do seed e retorna avisos não bloqueantes (INV-72).

    Lança `AssertionError` com o `id` da questão problemática ou o domínio faltante.
    """
    errors: list[str] = []
    warn_messages: list[str] = []

    bank_version = raw.get("bank_version")
    if not isinstance(bank_version, str) or not SEMVER_PATTERN.match(bank_version.strip()):
        errors.append(f"bank_version ausente ou fora do formato SemVer: {bank_version!r}")

    questions = raw.get("questions")
    if not isinstance(questions, list):
        raise AssertionError("Campo 'questions' ausente ou inválido no seed.")

    seen_ids: set[str] = set()
    active_questions: list[dict[str, Any]] = []

    for idx, q in enumerate(questions):
        qid = q.get("id")
        label = str(qid) if isinstance(qid, str) and qid.strip() else f"<indice-{idx}>"

        if not isinstance(qid, str) or not qid.strip():
            errors.append(f"questão {label}: id obrigatório e não vazio")
        elif qid in seen_ids:
            errors.append(f"questão {qid}: id duplicado no seed (INV-04)")
        else:
            seen_ids.add(qid)
            if not QUESTION_ID_PATTERN.match(qid):
                errors.append(f"questão {label}: id fora do padrão (minúsculas, dígitos, hífens)")

        unknown = sorted(set(q) - ALLOWED_FIELDS)
        if unknown:
            errors.append(f"questão {label}: campos desconhecidos {unknown}")

        _check_text_hygiene(label, q, errors)
        _check_lengths(label, q, errors)

        # INV-74 / RN-12: marcador draft: true nunca pode estar no seed publicado
        if q.get("draft") is True:
            errors.append(f"questão {label}: marcador 'draft: true' proibido no seed (INV-74)")

        domain = q.get("domain")
        if domain not in DOMAINS_BY_ID:
            errors.append(f"questão {label}: domain fora do exam_spec ({domain!r})")

        topic = q.get("topic")
        if topic not in TOPICS_BY_ID:
            errors.append(f"questão {label}: topic fora da lista fechada ({topic!r}, D-12)")
        elif domain in DOMAINS_BY_ID and TOPICS_BY_ID[topic].domain_id != domain:
            errors.append(
                f"questão {label}: topic {topic!r} não pertence ao domain {domain!r} (INV-07)"
            )

        difficulty = q.get("difficulty")
        if difficulty not in VALID_DIFFICULTIES:
            errors.append(
                f"questão {label}: difficulty inválida ({difficulty!r}; "
                f"esperado {sorted(VALID_DIFFICULTIES)}, D-12)"
            )

        text = q.get("text")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"questão {label}: text obrigatório e não vazio")

        explanation = q.get("explanation")
        if not isinstance(explanation, str) or not explanation.strip():
            errors.append(f"questão {label}: explanation obrigatório e não vazio")

        source_ref = q.get("source_ref")
        if not _is_valid_https_url(source_ref):
            errors.append(f"questão {label}: source_ref deve ser URL HTTPS válida ({source_ref!r})")

        _check_services(label, q.get("services"), errors)

        options = q.get("options")
        correct_keys = q.get("correct_keys")
        multi_select = q.get("multi_select")
        why_wrong = q.get("why_wrong")

        if not isinstance(options, dict) or len(options) < 4:
            errors.append(f"questão {label}: options deve ter pelo menos 4 alternativas")
        else:
            seen_opt_texts: set[str] = set()
            invalid_keys = sorted(str(k) for k in options if k not in VALID_OPTION_KEYS)
            if invalid_keys:
                errors.append(f"questão {label}: chaves de options fora de A-E {invalid_keys}")
            for opt_k, opt_v in options.items():
                if not isinstance(opt_v, str) or not opt_v.strip():
                    errors.append(f"questão {label}: alternativa {opt_k!r} com texto vazio")
                    continue
                norm = _normalize(opt_v)
                if norm in seen_opt_texts:
                    errors.append(f"questão {label}: alternativa {opt_k!r} duplicada")
                seen_opt_texts.add(norm)

            if not isinstance(correct_keys, list) or not correct_keys:
                errors.append(f"questão {label}: correct_keys obrigatório e não vazio (INV-05)")
            else:
                if len(set(correct_keys)) != len(correct_keys):
                    errors.append(f"questão {label}: correct_keys contém duplicatas (INV-05)")
                if not set(correct_keys).issubset(options.keys()):
                    errors.append(
                        f"questão {label}: correct_keys {correct_keys!r} fora de options (INV-05)"
                    )
                if not isinstance(multi_select, bool) or multi_select != (len(correct_keys) > 1):
                    errors.append(
                        f"questão {label}: multi_select={multi_select!r} incoerente com "
                        f"{len(correct_keys)} correct_keys (INV-05)"
                    )

                expected_wrong = set(options.keys()) - set(correct_keys)
                if not isinstance(why_wrong, dict):
                    errors.append(f"questão {label}: why_wrong obrigatório (INV-06)")
                else:
                    if set(why_wrong.keys()) != expected_wrong:
                        errors.append(
                            f"questão {label}: why_wrong {sorted(why_wrong.keys())} deve cobrir "
                            f"exatamente as erradas {sorted(expected_wrong)} (INV-06)"
                        )
                    for wk, wv in why_wrong.items():
                        if not isinstance(wv, str) or not wv.strip():
                            errors.append(
                                f"questão {label}: why_wrong[{wk!r}] não pode ser vazio (INV-06)"
                            )

        is_active = q.get("is_active", True)
        if not isinstance(is_active, bool):
            errors.append(f"questão {label}: is_active deve ser booleano")
        elif is_active:
            active_questions.append(q)

    # Regras agregadas sobre as questões ATIVAS (INV-64: inativas não contam)
    errors.extend(_find_duplicate_questions(active_questions))
    if len(active_questions) < TOTAL_QUESTIONS:
        errors.append(
            f"total de questões ativas insuficiente: {len(active_questions)} < {TOTAL_QUESTIONS} "
            "(Q-04, RF-03)"
        )

    active_topics = {q.get("topic") for q in active_questions}
    missing_topics = sorted(set(TOPIC_IDS) - active_topics)
    if missing_topics:
        errors.append(f"tópicos do exam_spec sem questão ativa: {missing_topics} (Q-04, RF-03)")

    # Mínimos por domínio derivados do exam_spec + composição (D-58, INV-72)
    _, _, min_by_domain = full_mock_exam_targets()
    target_130 = {dom: count * 2 for dom, count in min_by_domain.items()}
    active_by_domain: dict[DomainId, int] = {dom: 0 for dom in DOMAIN_IDS}
    for q in active_questions:
        dom = q.get("domain")
        if dom in active_by_domain:
            active_by_domain[dom] += 1

    for dom in DOMAIN_IDS:
        count = active_by_domain[dom]
        min_req = min_by_domain[dom]
        if count < min_req:
            missing = min_req - count
            errors.append(
                f"domínio {dom} abaixo do mínimo do lote 1: {count}/{min_req} "
                f"(faltam {missing} ativas; D-58, INV-72)"
            )
        elif count < target_130[dom]:
            missing_target = target_130[dom] - count
            warn_messages.append(
                f"domínio {dom} abaixo da meta de 130: {count}/{target_130[dom]} "
                f"(faltam {missing_target} ativas; RF-31, INV-72)"
            )

    # Distribuição por domínio próxima dos pesos oficiais (tolerância ±5 pp)
    total_active = len(active_questions)
    if total_active > 0:
        for dom in DOMAIN_IDS:
            actual_pct = (active_by_domain[dom] / total_active) * 100.0
            expected_pct = float(DOMAINS_BY_ID[dom].weight)
            if abs(actual_pct - expected_pct) > DOMAIN_WEIGHT_TOLERANCE_PP:
                errors.append(
                    f"distribuição do domínio {dom} fora da tolerância de "
                    f"±{DOMAIN_WEIGHT_TOLERANCE_PP:.1f} pp: {actual_pct:.2f}% vs "
                    f"{expected_pct:.1f}%"
                )

    # Equilíbrio das letras do gabarito (RN-11 item 2)
    single_active = [q for q in active_questions if q.get("multi_select") is False]
    if single_active:
        single_counts = Counter(
            q["correct_keys"][0]
            for q in single_active
            if isinstance(q.get("correct_keys"), list) and q["correct_keys"]
        )
        for letter, cnt in single_counts.items():
            if cnt / len(single_active) > MAX_CORRECT_LETTER_SHARE:
                errors.append(
                    f"letra {letter} concentrada acima de {MAX_CORRECT_LETTER_SHARE:.0%} nas "
                    f"questões de resposta única ({cnt}/{len(single_active)})"
                )

    if errors:
        raise AssertionError("Falhas de validação do seed:\n- " + "\n- ".join(errors))

    for msg in warn_messages:
        warnings.warn(msg, UserWarning, stacklevel=2)
    return warn_messages


# --- Validação do arquivo real `study-api/seed/questions.json` ------------------------


def test_seed_real_valido_e_atinge_meta_de_130() -> None:
    """Valida o `seed/questions.json` real: passa em todas as regras e atinge a meta de 130."""
    raw = _load_raw_seed()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_messages = validate_seed_document(raw)

    assert len(raw["questions"]) >= 130
    assert _domains_below_target(raw) == []
    assert warn_messages == []
    assert caught == []


def test_inv_72_lote_1_com_65_questoes_emite_aviso_por_dominio() -> None:
    """Subconjunto com exatamente o mínimo do lote 1 (65) é válido mas emite 4 avisos (INV-72)."""
    raw = _load_raw_seed()
    _, _, min_by_domain = full_mock_exam_targets()
    subset: list[dict[str, Any]] = []
    counts: dict[str, int] = {dom: 0 for dom in DOMAIN_IDS}
    for q in raw["questions"]:
        dom = q["domain"]
        if counts[dom] < min_by_domain[dom]:
            subset.append(q)
            counts[dom] += 1
    batch1 = {"bank_version": "1.0.1", "questions": subset}

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_messages = validate_seed_document(batch1)

    assert len(warn_messages) == len(DOMAIN_IDS)
    assert len(caught) == len(DOMAIN_IDS)
    for dom in DOMAIN_IDS:
        assert any(dom in msg for msg in warn_messages)


def _active_count_by_domain(raw: dict[str, Any]) -> dict[str, int]:
    counts = Counter(q["domain"] for q in raw["questions"] if q.get("is_active", True))
    return {dom: counts.get(dom, 0) for dom in DOMAIN_IDS}


def _domains_below_target(raw: dict[str, Any]) -> list[str]:
    """Domínios com ativas abaixo da meta de 130 (2x a composição de `full_mock_exam_targets`)."""
    _, _, min_by_domain = full_mock_exam_targets()
    counts = _active_count_by_domain(raw)
    return [dom for dom in DOMAIN_IDS if counts[dom] < min_by_domain[dom] * 2]


def _min_for(dom: str) -> int:
    _, _, min_by_domain = full_mock_exam_targets()
    return int(min_by_domain[dom])  # type: ignore[index]  # DomainId é str em runtime


# --- Provas negativas: cada violação falha apontando o `id` ou o domínio --------------


def test_falha_quando_id_duplicado_aponta_id() -> None:
    raw = _load_raw_seed()
    dup = copy.deepcopy(raw["questions"][0])
    raw["questions"].append(dup)
    with pytest.raises(AssertionError, match=f"questão {dup['id']}: id duplicado"):
        validate_seed_document(raw)


def test_falha_quando_draft_true_aponta_id_inv_74() -> None:
    raw = _load_raw_seed()
    draft = copy.deepcopy(raw["questions"][0])
    draft["id"] = "draft-forbidden-1"
    draft["draft"] = True
    raw["questions"].append(draft)
    with pytest.raises(AssertionError, match="questão draft-forbidden-1: marcador 'draft: true'"):
        validate_seed_document(raw)


def test_falha_quando_domain_topic_ou_difficulty_invalidos_aponta_id() -> None:
    raw_dom = _load_raw_seed()
    q0 = raw_dom["questions"][0]
    q0["domain"] = "unknown_domain"
    with pytest.raises(AssertionError, match=f"questão {q0['id']}: domain fora do exam_spec"):
        validate_seed_document(raw_dom)

    raw_top = _load_raw_seed()
    q1 = raw_top["questions"][1]
    q1["topic"] = "topic_inexistente"
    with pytest.raises(AssertionError, match=f"questão {q1['id']}: topic fora da lista fechada"):
        validate_seed_document(raw_top)

    raw_mismatch = _load_raw_seed()
    q2 = raw_mismatch["questions"][2]
    q2["domain"] = "cloud_concepts"
    q2["topic"] = "access_management"
    with pytest.raises(AssertionError, match=f"questão {q2['id']}: topic 'access_management'"):
        validate_seed_document(raw_mismatch)

    raw_diff = _load_raw_seed()
    q3 = raw_diff["questions"][3]
    q3["difficulty"] = "impossible"
    with pytest.raises(AssertionError, match=f"questão {q3['id']}: difficulty inválida"):
        validate_seed_document(raw_diff)


def test_falha_quando_correct_keys_multi_select_ou_why_wrong_invalidos_aponta_id() -> None:
    raw_ck = _load_raw_seed()
    q0 = raw_ck["questions"][0]
    q0["correct_keys"] = ["Z"]
    with pytest.raises(AssertionError, match=f"questão {q0['id']}: correct_keys"):
        validate_seed_document(raw_ck)

    raw_ms = _load_raw_seed()
    q1 = raw_ms["questions"][1]
    q1["multi_select"] = not q1["multi_select"]
    with pytest.raises(AssertionError, match=f"questão {q1['id']}: multi_select"):
        validate_seed_document(raw_ms)

    raw_ww = _load_raw_seed()
    q2 = raw_ww["questions"][2]
    q2["why_wrong"].pop(next(iter(q2["why_wrong"])))
    with pytest.raises(AssertionError, match=f"questão {q2['id']}: why_wrong"):
        validate_seed_document(raw_ww)


def test_falha_quando_alternativa_duplicada_vazia_preco_ou_url_invalida() -> None:
    raw_dup_opt = _load_raw_seed()
    q0 = raw_dup_opt["questions"][0]
    q0["options"]["B"] = q0["options"]["A"]
    with pytest.raises(AssertionError, match=f"questão {q0['id']}: alternativa 'B' duplicada"):
        validate_seed_document(raw_dup_opt)

    raw_empty_opt = _load_raw_seed()
    q1 = raw_empty_opt["questions"][1]
    q1["options"]["C"] = "   "
    with pytest.raises(AssertionError, match=f"questão {q1['id']}: alternativa 'C' com texto"):
        validate_seed_document(raw_empty_opt)

    raw_price = _load_raw_seed()
    q2 = raw_price["questions"][2]
    q2["text"] = "How much does this cost if the instance is $0.05 per hour?"
    with pytest.raises(AssertionError, match=f"questão {q2['id']}: possível padrão de preço"):
        validate_seed_document(raw_price)

    raw_url = _load_raw_seed()
    q3 = raw_url["questions"][3]
    q3["source_ref"] = "http://not-https.example.com"
    with pytest.raises(AssertionError, match=f"questão {q3['id']}: source_ref deve ser URL HTTPS"):
        validate_seed_document(raw_url)

    raw_ver = _load_raw_seed()
    del raw_ver["bank_version"]
    with pytest.raises(AssertionError, match="bank_version ausente"):
        validate_seed_document(raw_ver)


def test_inv_72_e_inv_64_dominio_abaixo_do_minimo_e_inativa_nao_conta() -> None:
    # 1) Deixar cloud_concepts 1 questão abaixo do mínimo -> falha apontando domínio e "faltam 1"
    raw_short = _load_raw_seed()
    min_cc = _min_for("cloud_concepts")
    excess = _active_count_by_domain(raw_short)["cloud_concepts"] - min_cc + 1
    for _ in range(excess):
        idx = next(
            i for i, q in enumerate(raw_short["questions"]) if q["domain"] == "cloud_concepts"
        )
        raw_short["questions"].pop(idx)
    with pytest.raises(
        AssertionError,
        match=rf"domínio cloud_concepts abaixo do mínimo do lote 1: {min_cc - 1}/{min_cc} "
        r"\(faltam 1 ativas",
    ):
        validate_seed_document(raw_short)

    # 2) Inativar questões de billing_pricing_support até ficar 1 abaixo do mínimo (INV-64):
    # elas continuam no seed com o mesmo id, mas NÃO contam nos mínimos por domínio!
    raw_inactive = _load_raw_seed()
    min_bp = _min_for("billing_pricing_support")
    to_deactivate = _active_count_by_domain(raw_inactive)["billing_pricing_support"] - min_bp + 1
    bp_qs = [q for q in raw_inactive["questions"] if q["domain"] == "billing_pricing_support"]
    inactivated = bp_qs[:to_deactivate]
    for q in inactivated:
        q["is_active"] = False
    with pytest.raises(
        AssertionError,
        match=rf"domínio billing_pricing_support abaixo do mínimo do lote 1: {min_bp - 1}/{min_bp} "
        r"\(faltam 1 ativas",
    ):
        validate_seed_document(raw_inactive)

    # 3) Com substitutas ativas de novo id (D-37), passa normalmente (clone de INATIVA não é
    # duplicata: a regra de quase-duplicadas só olha questões ativas)
    for q in inactivated:
        replacement = copy.deepcopy(q)
        replacement["id"] = f"{q['id']}-v2"
        replacement["is_active"] = True
        raw_inactive["questions"].append(replacement)
    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        validate_seed_document(raw_inactive)


def _random_word(rng: random.Random) -> str:
    return "".join(rng.choices(string.ascii_lowercase, k=12))


def _synthetic_question(rng: random.Random, n: int, domain: str, topic: str) -> dict[str, Any]:
    """Questão sintética VÁLIDA e distinta das demais (textos e alternativas aleatórios)."""
    letters = "ABCD"
    correct = letters[n % 4]  # gabarito rotativo: nenhuma letra passa de 40%
    options = {k: " ".join(_random_word(rng) for _ in range(4)) for k in letters}
    return {
        "id": f"sy-{n:03d}",
        "domain": domain,
        "topic": topic,
        "difficulty": "medium",
        "text": "Which " + " ".join(_random_word(rng) for _ in range(8)) + "?",
        "options": options,
        "correct_keys": [correct],
        "multi_select": False,
        "explanation": " ".join(_random_word(rng) for _ in range(10)),
        "why_wrong": {
            k: " ".join(_random_word(rng) for _ in range(6)) for k in letters if k != correct
        },
        "services": ["Amazon S3"],
        "source_ref": "https://docs.aws.amazon.com/whitepapers/latest/aws-overview/introduction.html",
        "is_active": True,
    }


def _synthetic_seed_at_target_130() -> dict[str, Any]:
    """Banco sintético com exatamente a meta de 130 por domínio (2x a composição das 65)."""
    _, _, min_by_domain = full_mock_exam_targets()
    rng = random.Random(23)
    questions: list[dict[str, Any]] = []
    for dom in DOMAIN_IDS:
        topics = [t for t, spec in TOPICS_BY_ID.items() if spec.domain_id == dom]
        for i in range(min_by_domain[dom] * 2):
            questions.append(
                _synthetic_question(rng, len(questions) + 1, dom, topics[i % len(topics)])
            )
    return {"bank_version": "9.9.9", "questions": questions}


def test_inv_72_meta_130_atingida_nao_emite_aviso() -> None:
    # Banco sintético distinto no meta de 130 (32, 38, 44, 16) -> 0 avisos
    raw = _synthetic_seed_at_target_130()
    assert _domains_below_target(raw) == []

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_messages = validate_seed_document(raw)

    assert warn_messages == []
    assert caught == []


# --- Rigor adicional (revisão do PR #100): host, duplicatas, higiene, allowlist ---------


def _seed_with(index: int, **changes: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = _load_raw_seed()
    q = raw["questions"][index]
    q.update(changes)
    return raw, q


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example.com/x",
        "https://blog.medium.com/aws",
        "https://docs.aws.amazon.com.evil.com/x",
        "https://evilaws.amazon.com.evil.com/",
        "https://user:pass@docs.aws.amazon.com/x",
        "https://docs.aws.amazon.com:8443/x",
        "https://notaws.amazon.com/",
        "http://docs.aws.amazon.com/x",
    ],
)
def test_falha_quando_source_ref_fora_do_host_oficial_da_aws(url: str) -> None:
    raw, q = _seed_with(0, source_ref=url)
    with pytest.raises(AssertionError, match=f"questão {q['id']}: source_ref deve ser URL HTTPS"):
        validate_seed_document(raw)


def test_source_ref_aceita_hosts_oficiais_da_aws() -> None:
    assert _is_valid_https_url("https://aws.amazon.com/pt/blogs/x")
    assert _is_valid_https_url("https://docs.aws.amazon.com/x")
    assert _is_valid_https_url("https://docs.aws.amazon.com:443/x")


def test_falha_quando_questao_clone_com_id_novo() -> None:
    raw = _load_raw_seed()
    clone = copy.deepcopy(raw["questions"][5])
    clone["id"] = "xx-999"
    raw["questions"].append(clone)
    with pytest.raises(AssertionError, match=rf"questões {raw['questions'][5]['id']} e xx-999"):
        validate_seed_document(raw)


def test_falha_quando_enunciado_quase_duplicado_com_alternativas_diferentes() -> None:
    raw = _load_raw_seed()
    near = copy.deepcopy(raw["questions"][5])
    near["id"] = "xx-998"
    near["text"] = near["text"].rstrip("?. ").upper() + " ??"
    near["options"] = {k: f"{v} (alt)" for k, v in near["options"].items()}
    raw["questions"].append(near)
    with pytest.raises(AssertionError, match="xx-998: duplicadas ou quase"):
        validate_seed_document(raw)


def test_falha_quando_conjunto_de_alternativas_identico_com_enunciado_diferente() -> None:
    raw = _load_raw_seed()
    other = copy.deepcopy(raw["questions"][5])
    other["id"] = "xx-997"
    other["text"] = "Completely different wording about another subject entirely?"
    # mesmas alternativas, só mudando caixa/pontuação
    other["options"] = {k: v.upper() + "!" for k, v in other["options"].items()}
    raw["questions"].append(other)
    with pytest.raises(AssertionError, match="xx-997: duplicadas ou quase"):
        validate_seed_document(raw)


def test_seed_real_nao_tem_questoes_duplicadas() -> None:
    assert _find_duplicate_questions(_load_raw_seed()["questions"]) == []


@pytest.mark.parametrize(
    ("bad", "kind"),
    [
        ("texto com controle \x07 aqui", "caractere de controle"),
        ("texto com nulo \x00 aqui", "caractere de controle"),
        ("zero" + chr(0x200B) + "width", "zero-width"),
        ("com bom" + chr(0xFEFF) + " no meio", "zero-width"),
        ("substituto " + chr(0xFFFD) + " aqui", "zero-width"),
        ("explicaÃ§Ã£o quebrada", "mojibake"),
    ],
)
@pytest.mark.parametrize("field", ["text", "option", "explanation", "why_wrong", "source_ref"])
def test_falha_quando_caractere_proibido_em_qualquer_campo(field: str, bad: str, kind: str) -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    wrong_key = next(iter(q["why_wrong"]))
    if field == "text":
        q["text"] += " " + bad
    elif field == "option":
        q["options"]["A"] += " " + bad
    elif field == "explanation":
        q["explanation"] += " " + bad
    elif field == "why_wrong":
        q["why_wrong"][wrong_key] += " " + bad
    else:
        q["source_ref"] += "#" + bad
    with pytest.raises(AssertionError, match=rf"questão {q['id']}: .*{kind}"):
        validate_seed_document(raw)


def test_quebra_de_linha_e_tab_sao_permitidos() -> None:
    assert _bad_chars("linha 1\n\tlinha 2") == []


def test_falha_quando_service_fora_da_allowlist_do_clf_c02() -> None:
    raw, q = _seed_with(0, services=["Amazon Inventado"])
    with pytest.raises(AssertionError, match=f"questão {q['id']}: service 'Amazon Inventado'"):
        validate_seed_document(raw)


def test_services_do_seed_real_estao_na_allowlist() -> None:
    used = {s for q in _load_raw_seed()["questions"] for s in q["services"]}
    assert used <= CLF_C02_SERVICES


@pytest.mark.parametrize(
    "leak",
    [
        " (The correct answer is A.)",
        " The answer is B.",
        " Resposta correta: C",
        " Gabarito: D",
        " Resposta: A",
        " Gabarito: B",
        " A resposta correta é C.",
        " Answer: A",
    ],
)
def test_falha_quando_enunciado_vaza_gabarito(leak: str) -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    q["text"] += leak
    with pytest.raises(AssertionError, match=f"questão {q['id']}: possível vazamento de gabarito"):
        validate_seed_document(raw)


@pytest.mark.parametrize(
    "price", ["$0.05 per hour", "US$ 5", "5 euros", "R$ 10", "costs 3 dollars"]
)
@pytest.mark.parametrize("field", ["option", "explanation", "why_wrong"])
def test_falha_quando_preco_em_alternativa_explicacao_ou_why_wrong(field: str, price: str) -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    if field == "option":
        q["options"]["A"] += f" at {price}"
    elif field == "explanation":
        q["explanation"] += f" Custa {price}."
    else:
        q["why_wrong"][next(iter(q["why_wrong"]))] += f" Custa {price}."
    with pytest.raises(AssertionError, match=f"questão {q['id']}: possível padrão de preço"):
        validate_seed_document(raw)


@pytest.mark.parametrize("bad_id", ["CC 001", "cc 001", "CC-001", "cc_001", "cc-001 "])
def test_falha_quando_id_com_espaco_ou_maiuscula(bad_id: str) -> None:
    raw, _ = _seed_with(0, id=bad_id)
    with pytest.raises(AssertionError, match="id fora do padrão"):
        validate_seed_document(raw)


def test_falha_quando_alternativas_duplicadas_apenas_por_pontuacao_ou_caixa() -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    q["options"]["B"] = q["options"]["A"].upper() + "."
    with pytest.raises(AssertionError, match=f"questão {q['id']}: alternativa 'B' duplicada"):
        validate_seed_document(raw)


def test_falha_quando_campo_extra_desconhecido() -> None:
    raw, q = _seed_with(0, correct_answer="A")
    with pytest.raises(AssertionError, match=f"questão {q['id']}: campos desconhecidos"):
        validate_seed_document(raw)


def test_falha_quando_chave_de_opcao_fora_de_a_e() -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    q["options"]["Z"] = "Alternativa extra qualquer"
    with pytest.raises(AssertionError, match=f"questão {q['id']}: chaves de options fora de A-E"):
        validate_seed_document(raw)


def test_falha_quando_campo_gigante_excede_limite() -> None:
    raw = _load_raw_seed()
    q = raw["questions"][0]
    q["text"] = "x " * 25_000  # 50 mil caracteres
    with pytest.raises(AssertionError, match=f"questão {q['id']}: text excede"):
        validate_seed_document(raw)


def test_falha_quando_letra_do_gabarito_concentrada_acima_de_40_pct() -> None:
    """RN-11 item 2: concentrar o gabarito em uma letra reprova o seed."""
    raw = _load_raw_seed()
    singles = [q for q in raw["questions"] if q["multi_select"] is False]
    for q in singles[:60]:
        old = q["correct_keys"][0]
        if old == "A":
            continue
        # troca as alternativas A e `old`, mantendo a coerência de options e why_wrong
        q["options"]["A"], q["options"][old] = q["options"][old], q["options"]["A"]
        q["why_wrong"][old] = q["why_wrong"].pop("A", "x")
        q["correct_keys"] = ["A"]
    with pytest.raises(AssertionError, match="letra A concentrada acima de 40%"):
        validate_seed_document(raw)
