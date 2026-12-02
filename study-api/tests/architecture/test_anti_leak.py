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
"""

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
)


class _FixedClock:
    def __init__(self, current: datetime) -> None:
        self.current = current

    def now(self) -> datetime:
        return self.current


def find_leaks_in_payload(
    payload: Any,
    *,
    forbidden_keys: frozenset[str],
    forbidden_substrings: tuple[str, ...] = (),
    path: str = "$",
) -> list[str]:
    """Varre recursivamente um JSON bruto procurando chaves proibidas ou textos vazados."""
    leaks: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            current_path = f"{path}.{key}"
            if key in forbidden_keys:
                leaks.append(f"chave proibida {key!r} em {current_path}")
            leaks.extend(
                find_leaks_in_payload(
                    value,
                    forbidden_keys=forbidden_keys,
                    forbidden_substrings=forbidden_substrings,
                    path=current_path,
                )
            )
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            leaks.extend(
                find_leaks_in_payload(
                    item,
                    forbidden_keys=forbidden_keys,
                    forbidden_substrings=forbidden_substrings,
                    path=f"{path}[{idx}]",
                )
            )
    elif isinstance(payload, str) and forbidden_substrings:
        for secret in forbidden_substrings:
            if secret and secret in payload:
                leaks.append(f"texto proibido vazado em {path}: {secret[:40]!r}")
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
    all_forbidden = FORBIDDEN_PUBLIC_FIELDS | FORBIDDEN_UNSCORED_FIELDS
    direct_fields = set(schema_cls.model_fields.keys())
    assert direct_fields.isdisjoint(all_forbidden), (
        f"{schema_cls.__name__} declarou campos proibidos: {direct_fields & all_forbidden}"
    )

    schema_props = _collect_schema_properties(schema_cls.model_json_schema())
    assert schema_props.isdisjoint(all_forbidden), (
        f"JSON Schema de {schema_cls.__name__} expôs campos proibidos: "
        f"{schema_props & all_forbidden}"
    )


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

    all_forbidden_keys = FORBIDDEN_PUBLIC_FIELDS | FORBIDDEN_UNSCORED_FIELDS

    with TestClient(app) as client:
        # Coleta textos secretos reais (explicações, why_wrong e enunciados) do banco
        with app.state.uow_factory() as uow:
            all_questions = uow.questions.list_active()
            explanations = tuple(q.explanation for q in all_questions)
            why_wrongs = tuple(v for q in all_questions for v in q.why_wrong.values())
            question_texts = tuple(q.text for q in all_questions)
            correct_map = {q.id: list(q.correct_keys) for q in all_questions}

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
        )
        assert not leaks_progress, leaks_progress

        # INV-62: prévia da fila no progress não contém texto de questão
        leaks_preview = find_leaks_in_payload(
            progress_json["due_reviews_preview"],
            forbidden_keys=all_forbidden_keys | frozenset({"text", "options"}),
            forbidden_substrings=question_texts,
        )
        assert not leaks_preview, leaks_preview


# --- Autotestes: provam que introduzir um vazamento proposital faz falhar -------------


@pytest.mark.parametrize(
    "leaky_payload",
    [
        {"questions": [{"id": "q1", "correct_keys": ["A"]}]},
        {"questions": [{"id": "q1", "explanation": "Explicação secreta"}]},
        {"questions": [{"id": "q1", "why_wrong": {"B": "Motivo"}}]},
        {"id": "m1", "questions": [{"id": "q1", "scored": False}]},
        {"id": "m1", "unscored_question_ids": ["q1"]},
    ],
)
def test_autoteste_varredura_falha_com_chave_proibida(leaky_payload: dict[str, Any]) -> None:
    leaks = find_leaks_in_payload(
        leaky_payload,
        forbidden_keys=FORBIDDEN_PUBLIC_FIELDS | FORBIDDEN_UNSCORED_FIELDS,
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
