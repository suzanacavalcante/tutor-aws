"""Testes anti-vazamento em JSON bruto e contratos de schemas públicos (issue #24).

Cobre INV-10, INV-62, INV-69, RNF-01, RF-04 e RF-09:
- Varredura recursiva do JSON bruto de `questions/next`, `review-queue`, `POST /mock-exams`
  (completo e de domínio) e `progress`.
- Verifica ausência de chaves proibidas (`correct_keys`, `explanation`, `why_wrong`),
  marcador de questão não pontuada (`scored`, `unscored`, `unscored_question_ids`, `is_scored`),
  textos de explicação / `why_wrong` e, na prévia da fila do `progress`, texto de questão.
- Verifica nos schemas Pydantic públicos (`model_fields` e `model_json_schema()`) que nenhum
  campo proibido é declarado.
- Autotestes provam que introduzir um vazamento proposital faz a varredura falhar.

Limitações conhecidas: `GET /mock-exams/{id}` em andamento e `/topics` não entram na varredura
de JSON bruto (só o contrato dos schemas); a checagem de listas iguais a `correct_keys` só vê
listas inteiras de letras, não respostas codificadas ou reordenadas em texto.
A varredura de letras marcaria como vazamento um campo legítimo como `selected: ["A"]` ou
`scored` de simulado finalizado; por isso `POST /mock-exams/{id}/submit` e
`GET /mock-exams/{id}` finalizado não entram na varredura e, se entrarem, exigirão uma lista
de campos permitidos.
"""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.schemas import (
    FORBIDDEN_PUBLIC_FIELDS,
    FORBIDDEN_UNSCORED_FIELDS,
    ActiveMockExamOut,
    DomainTopicsOut,
    MockExamPublic,
    ProgressOut,
    QuestionPublic,
    QuestionReportOut,
    ReviewQueueItem,
    ReviewQueueOut,
    ReviewQueuePreviewItem,
    TopicOut,
    TopicsOut,
)
from app.domain.entities import ReviewState
from app.infrastructure.db import create_db_engine
from app.infrastructure.seed import DEFAULT_SEED_PATH
from app.main import create_app

# Literais próprios do teste: se a constante de produção encolher, o teste acusa.
EXPECTED_PUBLIC_FIELDS: frozenset[str] = frozenset({"correct_keys", "explanation", "why_wrong"})
EXPECTED_UNSCORED_FIELDS: frozenset[str] = frozenset(
    {"scored", "unscored", "unscored_question_ids", "is_scored"}
)
EXPECTED_FORBIDDEN: frozenset[str] = EXPECTED_PUBLIC_FIELDS | EXPECTED_UNSCORED_FIELDS

PUBLIC_SCHEMAS: tuple[type[BaseModel], ...] = (
    QuestionPublic,
    ReviewQueueItem,
    ReviewQueueOut,
    MockExamPublic,
    ActiveMockExamOut,
    ReviewQueuePreviewItem,
    ProgressOut,
    TopicOut,
    DomainTopicsOut,
    TopicsOut,
    QuestionReportOut,
)


class _FixedClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


def _normalize_key(key: object) -> str:
    """`correctKeys`, `correct-keys` e `Correct_Keys` viram `correctkeys`."""
    return re.sub(r"[_\-\s]", "", str(key).lower())


def find_leaks_in_payload(
    payload: Any,
    *,
    forbidden_keys: frozenset[str],
    forbidden_substrings: tuple[str, ...] = (),
    forbidden_lists: frozenset[tuple[str, ...]] = frozenset(),
    path: str = "$",
) -> list[str]:
    """Varre recursivamente um JSON bruto procurando chaves proibidas (normalizadas), textos
    vazados e listas de letras iguais ao `correct_keys` de uma questão (sob qualquer chave).

    A mensagem nunca inclui o texto vazado: só índice e comprimento."""
    leaks: list[str] = []
    normalized_forbidden = {_normalize_key(k) for k in forbidden_keys}
    if isinstance(payload, dict):
        for key, value in payload.items():
            current_path = f"{path}.{key}"
            if _normalize_key(key) in normalized_forbidden:
                leaks.append(f"chave proibida {key!r} em {current_path}")
            leaks.extend(
                find_leaks_in_payload(
                    value,
                    forbidden_keys=forbidden_keys,
                    forbidden_substrings=forbidden_substrings,
                    forbidden_lists=forbidden_lists,
                    path=current_path,
                )
            )
    elif isinstance(payload, list):
        if forbidden_lists and payload and all(isinstance(i, str) for i in payload):
            if tuple(sorted(payload)) in forbidden_lists:
                leaks.append(f"lista igual a correct_keys de uma questão em {path}")
        for idx, item in enumerate(payload):
            leaks.extend(
                find_leaks_in_payload(
                    item,
                    forbidden_keys=forbidden_keys,
                    forbidden_substrings=forbidden_substrings,
                    forbidden_lists=forbidden_lists,
                    path=f"{path}[{idx}]",
                )
            )
    elif isinstance(payload, str) and forbidden_substrings:
        for idx, secret in enumerate(forbidden_substrings):
            if secret and secret in payload:
                leaks.append(f"texto proibido #{idx} (comprimento {len(secret)}) vazado em {path}")
    return leaks


def _collect_schema_properties(json_schema: dict[str, Any]) -> set[str]:
    """Coleta todos os nomes de propriedades declarados no JSON Schema (incluindo `$defs`)."""
    props: set[str] = set()
    if "properties" in json_schema and isinstance(json_schema["properties"], dict):
        props.update(json_schema["properties"].keys())
    defs = json_schema.get("$defs", {})
    if isinstance(defs, dict):
        for definition in defs.values():
            if isinstance(definition, dict):
                props.update(_collect_schema_properties(definition))
    return props


# --- Contrato dos schemas públicos (INV-10, INV-62, INV-69) ---------------------------


@pytest.mark.parametrize("schema_cls", PUBLIC_SCHEMAS)
def test_schemas_publicos_nao_declaram_campos_proibidos_nem_marcador_nao_pontuada(
    schema_cls: type[BaseModel],
) -> None:
    all_forbidden = EXPECTED_FORBIDDEN
    direct_fields = set(schema_cls.model_fields.keys())
    assert direct_fields.isdisjoint(all_forbidden), (
        f"{schema_cls.__name__} declarou campos proibidos: {direct_fields & all_forbidden}"
    )

    schema_props = _collect_schema_properties(schema_cls.model_json_schema())
    assert schema_props.isdisjoint(all_forbidden), (
        f"JSON Schema de {schema_cls.__name__} expôs campos proibidos: "
        f"{schema_props & all_forbidden}"
    )


def test_constantes_de_producao_cobrem_os_literais_do_teste() -> None:
    assert EXPECTED_PUBLIC_FIELDS <= FORBIDDEN_PUBLIC_FIELDS
    assert EXPECTED_UNSCORED_FIELDS <= FORBIDDEN_UNSCORED_FIELDS


def test_review_queue_preview_nao_declara_texto_nem_alternativas_inv_62() -> None:
    fields = set(ReviewQueuePreviewItem.model_fields.keys())
    assert fields == {"question_id", "domain", "topic", "due_at"}
    assert "text" not in fields
    assert "options" not in fields


# --- Varredura recursiva do JSON bruto nos endpoints reais ----------------------------


def test_varredura_json_bruto_endpoints_publicos_sem_vazamento(tmp_path: Path) -> None:
    clock = _FixedClock(datetime(2026, 12, 2, 15, 0, tzinfo=UTC))
    engine = create_db_engine(f"sqlite:///{tmp_path / 'anti_leak.db'}")
    app = create_app(
        engine=engine,
        clock=clock,
        seed_path=DEFAULT_SEED_PATH,
        load_seed_on_startup=True,
    )

    all_forbidden_keys = EXPECTED_FORBIDDEN

    with TestClient(app) as client:
        # Coleta textos secretos reais (explicações, why_wrong e enunciados) do banco
        with app.state.uow_factory() as uow:
            all_questions = uow.questions.list_active()
            explanations = tuple(q.explanation for q in all_questions)
            why_wrongs = tuple(v for q in all_questions for v in q.why_wrong.values())
            question_texts = tuple(q.text for q in all_questions)
            correct_map = {q.id: list(q.correct_keys) for q in all_questions}
            correct_lists = frozenset(tuple(sorted(v)) for v in correct_map.values())

        secret_texts = explanations + why_wrongs

        user_id = client.post(
            "/users",
            json={"name": "Aluno Anti Vazamento", "level": "iniciante"},
        ).json()["id"]

        # Prepara 6 revisões vencidas (para testar review-queue e prévia no progress)
        with app.state.uow_factory() as uow:
            for idx, q in enumerate(all_questions[:6]):
                uow.review_states.upsert(
                    ReviewState(
                        user_id=user_id,
                        question_id=q.id,
                        box=1,
                        due_at=clock.now() - timedelta(hours=idx + 1),
                    )
                )
            uow.commit()

        # 1) POST /users/{id}/questions/next
        resp_next = client.post(f"/users/{user_id}/questions/next", json={"n": 5})
        assert resp_next.status_code == 200
        leaks_next = find_leaks_in_payload(
            resp_next.json(),
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_next, leaks_next

        # 2) GET /users/{id}/review-queue
        resp_queue = client.get(f"/users/{user_id}/review-queue")
        assert resp_queue.status_code == 200
        assert resp_queue.json()["total_due"] == 6
        leaks_queue = find_leaks_in_payload(
            resp_queue.json(),
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_queue, leaks_queue

        # 3) POST /users/{id}/mock-exams (domínio -> cria e finaliza para entrar no mock_history)
        resp_dom_mock = client.post(
            f"/users/{user_id}/mock-exams",
            json={"kind": "domain", "domain": "cloud_concepts"},
        )
        assert resp_dom_mock.status_code == 201
        leaks_dom_mock = find_leaks_in_payload(
            resp_dom_mock.json(),
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_dom_mock, leaks_dom_mock

        dom_mock = resp_dom_mock.json()
        assert (
            client.post(
                f"/users/{user_id}/mock-exams/{dom_mock['id']}/submit",
                json={
                    "answers": {q["id"]: correct_map[q["id"]] for q in dom_mock["questions"]},
                    "finish_mode": "manual",
                },
            ).status_code
            == 200
        )

        # 4) POST /users/{id}/mock-exams (completo em andamento -> INV-69 sem marcador `scored`)
        resp_full_mock = client.post(f"/users/{user_id}/mock-exams", json={"kind": "full"})
        assert resp_full_mock.status_code == 201
        assert len(resp_full_mock.json()["questions"]) == 65
        leaks_full_mock = find_leaks_in_payload(
            resp_full_mock.json(),
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_full_mock, leaks_full_mock

        # 5) GET /users/{id}/progress (com simulado completo em andamento, histórico e prévia)
        resp_progress = client.get(f"/users/{user_id}/progress")
        assert resp_progress.status_code == 200
        progress_json = resp_progress.json()
        assert progress_json["active_mock_exam"] is not None
        assert len(progress_json["mock_history"]) == 1
        assert len(progress_json["due_reviews_preview"]) == 5

        leaks_progress = find_leaks_in_payload(
            progress_json,
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_progress, leaks_progress

        # INV-62: prévia da fila no progress não contém texto de questão
        leaks_preview = find_leaks_in_payload(
            progress_json["due_reviews_preview"],
            forbidden_keys=all_forbidden_keys | frozenset({"text", "options"}),
            forbidden_substrings=question_texts,
        )
        assert not leaks_preview, leaks_preview

        # 6) POST /users/{id}/question-reports (RF-35, INV-75: confirmação sem gabarito)
        full_mock_ids = {q["id"] for q in resp_full_mock.json()["questions"]}
        reportable_qid = next(
            q["id"] for q in dom_mock["questions"] if q["id"] not in full_mock_ids
        )
        resp_report = client.post(
            f"/users/{user_id}/question-reports",
            json={"question_id": reportable_qid, "category": "ambiguous"},
        )
        assert resp_report.status_code == 201
        leaks_report = find_leaks_in_payload(
            resp_report.json(),
            forbidden_keys=all_forbidden_keys,
            forbidden_substrings=secret_texts,
            forbidden_lists=correct_lists,
        )
        assert not leaks_report, leaks_report


# --- Autotestes: provam que introduzir um vazamento proposital faz falhar -------------


@pytest.mark.parametrize(
    "leaky_payload",
    [
        {"questions": [{"id": "q1", "correct_keys": ["A"]}]},
        {"questions": [{"id": "q1", "explanation": "Explicação secreta"}]},
        {"questions": [{"id": "q1", "why_wrong": {"B": "Motivo"}}]},
        {"id": "m1", "questions": [{"id": "q1", "scored": False}]},
        {"id": "m1", "unscored_question_ids": ["q1"]},
        {"questions": [{"id": "q1", "correctKeys": ["A"]}]},
        {"questions": [{"id": "q1", "correct-keys": ["A"]}]},
        {"questions": [{"id": "q1", "Why_Wrong": {"B": "Motivo"}}]},
    ],
)
def test_autoteste_varredura_falha_com_chave_proibida(leaky_payload: dict[str, Any]) -> None:
    leaks = find_leaks_in_payload(
        leaky_payload,
        forbidden_keys=EXPECTED_FORBIDDEN,
    )
    assert leaks


def test_autoteste_varredura_falha_com_texto_de_explicacao_ou_questao_na_previa() -> None:
    leaks_exp = find_leaks_in_payload(
        {"questions": [{"id": "q1", "note": "Veja: A AWS oferece pagamento conforme uso."}]},
        forbidden_keys=FORBIDDEN_PUBLIC_FIELDS,
        forbidden_substrings=("A AWS oferece pagamento conforme uso.",),
    )
    assert leaks_exp

    leaks_preview = find_leaks_in_payload(
        [{"question_id": "cc-001", "hint": "Which benefit of the AWS Cloud allows..."}],
        forbidden_keys=frozenset({"text"}),
        forbidden_substrings=("Which benefit of the AWS Cloud allows...",),
    )
    assert leaks_preview


def test_autoteste_varredura_falha_com_lista_igual_a_correct_keys_sob_chave_inocente() -> None:
    leaks = find_leaks_in_payload(
        {"questions": [{"id": "q1", "dica": ["C", "A"]}]},
        forbidden_keys=EXPECTED_FORBIDDEN,
        forbidden_lists=frozenset({("A", "C")}),
    )
    assert leaks == ["lista igual a correct_keys de uma questão em $.questions[0].dica"]


def test_autoteste_mensagem_de_falha_nao_imprime_texto_vazado() -> None:
    segredo = "Explicação confidencial da questão"
    leaks = find_leaks_in_payload(
        {"nota": f"x {segredo} y"},
        forbidden_keys=EXPECTED_FORBIDDEN,
        forbidden_substrings=(segredo,),
    )
    assert leaks == [f"texto proibido #0 (comprimento {len(segredo)}) vazado em $.nota"]
    assert "confidencial" not in leaks[0]
