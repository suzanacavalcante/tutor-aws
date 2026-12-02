"""Testes automatizados de validação do banco de questões (`seed/questions.json`, issue #23).

Cobre INV-04 a INV-08, INV-64, INV-72, INV-74, D-12, D-37, D-54, D-58, Q-04,
RF-03, RF-31, RN-08, RN-11 (itens 4, 6 e 7) e RN-12.

Não faz chamadas de rede (RNF-17): a verificação HTTP dos links `source_ref` fica na F1-17 (#84).
"""

import copy
import json
import re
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
PRICE_PATTERN = re.compile(
    r"(\$|USD\b|R\$|\b\d+\s*(dollars?|cents?)\b|\bper\s+(hour|month|gb|tb)\b)",
    re.IGNORECASE,
)

#: Tolerância documentada de distribuição por domínio em relação aos pesos oficiais do `exam_spec`.
DOMAIN_WEIGHT_TOLERANCE_PP = 5.0
#: Limite máximo de concentração em uma única letra do gabarito (RN-11 item 2).
MAX_CORRECT_LETTER_SHARE = 0.40


def _load_raw_seed() -> dict[str, Any]:
    return dict(json.loads(DEFAULT_SEED_PATH.read_text(encoding="utf-8")))


def _is_valid_https_url(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme == "https" and bool(parsed.netloc)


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
        elif PRICE_PATTERN.search(text):
            errors.append(f"questão {label}: possível padrão de preço em text (RN-08, INV-08)")

        explanation = q.get("explanation")
        if not isinstance(explanation, str) or not explanation.strip():
            errors.append(f"questão {label}: explanation obrigatório e não vazio")

        source_ref = q.get("source_ref")
        if not _is_valid_https_url(source_ref):
            errors.append(f"questão {label}: source_ref deve ser URL HTTPS válida ({source_ref!r})")

        services = q.get("services")
        if (
            not isinstance(services, list)
            or not services
            or any(not isinstance(s, str) or not s.strip() for s in services)
        ):
            errors.append(f"questão {label}: services deve ser lista não vazia de strings")

        options = q.get("options")
        correct_keys = q.get("correct_keys")
        multi_select = q.get("multi_select")
        why_wrong = q.get("why_wrong")

        if not isinstance(options, dict) or len(options) < 4:
            errors.append(f"questão {label}: options deve ter pelo menos 4 alternativas")
        else:
            seen_opt_texts: set[str] = set()
            for opt_k, opt_v in options.items():
                if not isinstance(opt_v, str) or not opt_v.strip():
                    errors.append(f"questão {label}: alternativa {opt_k!r} com texto vazio")
                    continue
                norm = opt_v.strip().lower()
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


def test_seed_real_valido_e_avisa_abaixo_da_meta_de_130() -> None:
    """Valida o `seed/questions.json` real: passa em todas as regras e avisa abaixo de 130."""
    raw = _load_raw_seed()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_messages = validate_seed_document(raw)

    # No lote 1 (65 questões), todos os 4 domínios estão entre o mínimo (65) e a meta (130)
    assert len(warn_messages) == 4
    assert len(caught) == 4
    for dom in DOMAIN_IDS:
        assert any(dom in msg for msg in warn_messages)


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
    # 1) Remover 1 questão de cloud_concepts -> falha apontando domínio e "faltam 1"
    raw_short = _load_raw_seed()
    idx_cc = next(
        i for i, q in enumerate(raw_short["questions"]) if q["domain"] == "cloud_concepts"
    )
    raw_short["questions"].pop(idx_cc)
    with pytest.raises(
        AssertionError,
        match=r"domínio cloud_concepts abaixo do mínimo do lote 1: 15/16 \(faltam 1 ativas",
    ):
        validate_seed_document(raw_short)

    # 2) Marcar 1 questão de billing_pricing_support como inativa (INV-64):
    # ela continua no seed com o mesmo id, mas NÃO conta nos mínimos por domínio!
    raw_inactive = _load_raw_seed()
    bp_q = next(q for q in raw_inactive["questions"] if q["domain"] == "billing_pricing_support")
    bp_q["is_active"] = False
    with pytest.raises(
        AssertionError,
        match=r"domínio billing_pricing_support abaixo do mínimo do lote 1: 7/8 \(faltam 1 ativas",
    ):
        validate_seed_document(raw_inactive)

    # 3) Se houver 1 questão inativa + 1 ativa substituta com novo id (D-37), passa normalmente!
    replacement = copy.deepcopy(bp_q)
    replacement["id"] = f"{bp_q['id']}-v2"
    replacement["is_active"] = True
    raw_inactive["questions"].append(replacement)
    with warnings.catch_warnings(record=True):
        warnings.simplefilter("always")
        validate_seed_document(raw_inactive)


def test_inv_72_meta_130_atingida_nao_emite_aviso() -> None:
    # Duplica o lote 1 com novos ids -> 130 ativas (32, 38, 44, 16) -> 0 avisos!
    raw = _load_raw_seed()
    clones = []
    for q in raw["questions"]:
        c = copy.deepcopy(q)
        c["id"] = f"{q['id']}-batch2"
        clones.append(c)
    raw["questions"].extend(clones)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warn_messages = validate_seed_document(raw)

    assert warn_messages == []
    assert caught == []
