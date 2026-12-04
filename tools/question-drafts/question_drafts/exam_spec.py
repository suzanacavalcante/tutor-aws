"""Carrega a lista fechada de domínios e tópicos direto de `study-api/app/domain/exam_spec.py`.

Evita duplicar a especificação do exame (RN-01, RNF-21, D-12): a `study-api` é a fonte única.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[3]
STUDY_API_EXAM_SPEC_PATH = REPO_ROOT / "study-api" / "app" / "domain" / "exam_spec.py"


def _load_study_api_exam_spec() -> ModuleType:
    if not STUDY_API_EXAM_SPEC_PATH.is_file():
        raise FileNotFoundError(
            f"exam_spec.py não encontrado em {STUDY_API_EXAM_SPEC_PATH} (RNF-21)."
        )
    module_name = "_tutor_aws_study_api_exam_spec"
    cached = sys.modules.get(module_name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(module_name, STUDY_API_EXAM_SPEC_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Não foi possível carregar {STUDY_API_EXAM_SPEC_PATH}.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_spec = _load_study_api_exam_spec()

EXAM_CODE: str = _spec.EXAM_CODE
EXAM_NAME: str = _spec.EXAM_NAME
DOMAIN_IDS: tuple[str, ...] = tuple(_spec.DOMAIN_IDS)
TOPIC_IDS: tuple[str, ...] = tuple(_spec.TOPIC_IDS)
DOMAINS_BY_ID = _spec.DOMAINS_BY_ID
TOPICS_BY_ID = _spec.TOPICS_BY_ID


def validate_domain_and_topic(domain: str, topic: str) -> None:
    """Valida se `domain` e `topic` pertencem à lista fechada e são compatíveis (D-12, INV-07)."""
    if domain not in DOMAINS_BY_ID:
        raise ValueError(f"Domínio inválido: {domain!r}. Valores aceitos: {list(DOMAIN_IDS)}")
    if topic not in TOPICS_BY_ID:
        raise ValueError(f"Tópico inválido: {topic!r}. Valores aceitos: {list(TOPIC_IDS)}")
    expected_domain = TOPICS_BY_ID[topic].domain_id
    if expected_domain != domain:
        raise ValueError(
            f"Tópico {topic!r} pertence ao domínio {expected_domain!r}, não a {domain!r} (INV-07)."
        )
