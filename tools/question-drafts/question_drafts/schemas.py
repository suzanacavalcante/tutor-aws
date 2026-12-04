"""Esquema e validação estrita de rascunhos no formato do seed (ADR-0015, RN-08, RN-11, INV-74).

Toda saída do LLM passa por validação de estrutura, higiene de texto, ausência de preços
(RN-08), `source_ref` oficial da AWS e invariantes do seed; qualquer item inválido é descartado.
Todo rascunho validado sai obrigatoriamente com `"draft": True` (INV-74).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from question_drafts.exam_spec import DOMAINS_BY_ID, TOPICS_BY_ID

AWS_ROOT_HOST = "aws.amazon.com"
VALID_OPTION_KEYS = frozenset({"A", "B", "C", "D", "E"})
VALID_DIFFICULTIES = frozenset({"easy", "medium", "hard"})

QUESTION_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PRICE_PATTERN = re.compile(
    r"(\$|USD\b|US\$|R\$|EUR\b|€|£|\b\d+(?:[.,]\d+)?\s*(?:dollars?|cents?|reais|euros?)\b)",
    re.IGNORECASE,
)
ANSWER_LEAK_PATTERN = re.compile(
    r"(\b(?:the\s+)?(?:correct\s+)?answer\s+is\s+[A-E]\b"
    r"|\b(?:a\s+)?resposta\s+correta\s+[eé]\s+[A-E]\b"
    r"|\b(?:gabarito|resposta|answer)\s*:\s*[A-E]\b)",
    re.IGNORECASE,
)
MOJIBAKE_PATTERN = re.compile(r"(?:Ã[\x80-\xbf]|Â[\x80-\xbf]|â€[™“”–—])")
FORBIDDEN_CHARS = frozenset({"\ufeff", "\u200b", "\u200c", "\u200d", "\u2060", "\ufffd"})

MAX_LEN_TEXT = 2_000
MAX_LEN_OPTION = 500
MAX_LEN_EXPLANATION = 3_000
MAX_LEN_WHY_WRONG = 1_500
MAX_LEN_SOURCE_REF = 500
MAX_LEN_SERVICE = 80


def is_official_aws_https_url(value: str) -> bool:
    """Retorna True somente para URL HTTPS em `aws.amazon.com` ou subdomínio, sem credenciais."""
    if not isinstance(value, str) or not value.strip():
        return False
    candidate = value.strip()
    # Espaços, quebras de linha e caracteres de controle no meio da URL nunca são legítimos
    if any(c.isspace() or unicodedata.category(c) == "Cc" for c in candidate):
        return False
    try:
        parsed = urlparse(candidate)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return False
    if parsed.scheme != "https" or not host:
        return False
    if parsed.username is not None or parsed.password is not None or port not in (None, 443):
        return False
    return host == AWS_ROOT_HOST or host.endswith("." + AWS_ROOT_HOST)


def _check_hygiene(field_name: str, value: str, *, allow_price: bool = False) -> None:
    if any(unicodedata.category(c) == "Cc" and c not in "\n\t" for c in value):
        raise ValueError(f"{field_name}: contém caractere de controle proibido")
    if any(c in FORBIDDEN_CHARS for c in value):
        raise ValueError(f"{field_name}: contém caractere invisível/BOM/substituto proibido")
    if MOJIBAKE_PATTERN.search(value):
        raise ValueError(f"{field_name}: possível mojibake detectado")
    if not allow_price and PRICE_PATTERN.search(value):
        raise ValueError(f"{field_name}: possível padrão de preço detectado (RN-08, INV-08)")


def _normalize(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", value.lower()).split())


class DraftQuestion(BaseModel):
    """Rascunho validado no formato do `seed/questions.json`, sempre com `draft=True` (INV-74)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=3, max_length=64)
    domain: str
    topic: str
    difficulty: Literal["easy", "medium", "hard"]
    text: str = Field(min_length=10, max_length=MAX_LEN_TEXT)
    options: dict[str, str]
    correct_keys: list[str]
    multi_select: bool
    explanation: str = Field(min_length=10, max_length=MAX_LEN_EXPLANATION)
    why_wrong: dict[str, str]
    services: list[str] = Field(min_length=1)
    source_ref: str = Field(max_length=MAX_LEN_SOURCE_REF)
    is_active: bool = True
    draft: Literal[True] = True

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str) -> str:
        if not QUESTION_ID_PATTERN.match(value):
            raise ValueError("id deve conter apenas minúsculas, dígitos e hífens")
        return value

    @field_validator("domain")
    @classmethod
    def _validate_domain(cls, value: str) -> str:
        if value not in DOMAINS_BY_ID:
            raise ValueError(f"domain fora do exam_spec: {value!r}")
        return value

    @field_validator("topic")
    @classmethod
    def _validate_topic(cls, value: str) -> str:
        if value not in TOPICS_BY_ID:
            raise ValueError(f"topic fora da lista fechada: {value!r} (D-12)")
        return value

    @field_validator("source_ref")
    @classmethod
    def _validate_source_ref(cls, value: str) -> str:
        _check_hygiene("source_ref", value, allow_price=True)
        if not is_official_aws_https_url(value):
            raise ValueError(
                f"source_ref deve ser URL HTTPS oficial em aws.amazon.com (RC-02): {value!r}"
            )
        return value

    @field_validator("services")
    @classmethod
    def _validate_services(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for service in values:
            item = service.strip()
            if not item:
                raise ValueError("services não pode conter string vazia")
            if len(item) > MAX_LEN_SERVICE:
                raise ValueError(f"service excede {MAX_LEN_SERVICE} caracteres")
            _check_hygiene("services", item)
            cleaned.append(item)
        return cleaned

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> DraftQuestion:
        # INV-07: tópico pertence ao domínio
        expected_domain = TOPICS_BY_ID[self.topic].domain_id
        if expected_domain != self.domain:
            raise ValueError(
                f"topic {self.topic!r} não pertence ao domain {self.domain!r} (INV-07)"
            )

        # Higiene e ausência de preços / vazamento de gabarito
        _check_hygiene("text", self.text)
        if ANSWER_LEAK_PATTERN.search(self.text):
            raise ValueError("text contém possível vazamento de gabarito (RN-11)")
        _check_hygiene("explanation", self.explanation)

        # Opções: mínimo 4, chaves A-E, sem texto vazio nem duplicado
        if len(self.options) < 4:
            raise ValueError("options deve ter pelo menos 4 alternativas")
        invalid_keys = sorted(set(self.options) - VALID_OPTION_KEYS)
        if invalid_keys:
            raise ValueError(f"chaves de options fora de A-E: {invalid_keys}")
        seen_opts: set[str] = set()
        for key, opt_text in self.options.items():
            if not opt_text.strip():
                raise ValueError(f"alternativa {key!r} vazia")
            if len(opt_text) > MAX_LEN_OPTION:
                raise ValueError(f"alternativa {key!r} excede {MAX_LEN_OPTION} caracteres")
            _check_hygiene(f"options[{key!r}]", opt_text)
            norm = _normalize(opt_text)
            if norm in seen_opts:
                raise ValueError(f"alternativa {key!r} duplicada")
            seen_opts.add(norm)

        # INV-05: correct_keys e multi_select coerentes
        if not self.correct_keys:
            raise ValueError("correct_keys obrigatório e não vazio (INV-05)")
        if len(set(self.correct_keys)) != len(self.correct_keys):
            raise ValueError("correct_keys contém duplicatas (INV-05)")
        if not set(self.correct_keys).issubset(self.options.keys()):
            raise ValueError("correct_keys contém chave fora de options (INV-05)")
        if self.multi_select != (len(self.correct_keys) > 1):
            raise ValueError("multi_select incoerente com quantidade de correct_keys (INV-05)")

        # INV-06: why_wrong cobre exatamente todas as erradas
        expected_wrong = set(self.options.keys()) - set(self.correct_keys)
        if set(self.why_wrong.keys()) != expected_wrong:
            raise ValueError(f"why_wrong deve cobrir exatamente {sorted(expected_wrong)} (INV-06)")
        for key, reason in self.why_wrong.items():
            if not reason.strip():
                raise ValueError(f"why_wrong[{key!r}] vazio (INV-06)")
            if len(reason) > MAX_LEN_WHY_WRONG:
                raise ValueError(f"why_wrong[{key!r}] excede {MAX_LEN_WHY_WRONG} caracteres")
            _check_hygiene(f"why_wrong[{key!r}]", reason)

        return self


SuspicionCategory = Literal[
    "ambiguity",
    "unsupported_answer",
    "plausible_distractor",
    "volatile_price_or_limit",
    "exam_dump_similarity",
    "other",
]

SuspicionSeverity = Literal["low", "medium", "high"]


class ReviewSuspicion(BaseModel):
    """Suspeita apontada pelo LLM revisor (nunca é aprovação nem reprovação, ADR-0015)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    category: SuspicionCategory
    severity: SuspicionSeverity = "medium"
    detail: str = Field(min_length=5, max_length=1_500)


class DraftReviewItem(BaseModel):
    """Resultado da revisão de um único rascunho: apenas suspeitas para conferência humana."""

    model_config = ConfigDict(extra="forbid")

    question_id: str
    suspicions: list[ReviewSuspicion] = Field(default_factory=list)
    reviewer_error: str | None = None


def coerce_draft_payload(
    raw: dict[str, Any],
    *,
    expected_domain: str,
    expected_topic: str,
    expected_source_ref: str,
) -> DraftQuestion:
    """Valida um dicionário bruto do LLM, travando `draft=True`, domínio, tópico e `source_ref`."""
    if not isinstance(raw, dict):
        raise ValueError("item do LLM não é um objeto JSON")
    payload = dict(raw)
    # Garantia estrutural: o LLM não pode burlar draft=True nem alterar source_ref/domínio/tópico
    payload["draft"] = True
    payload["is_active"] = True
    payload.setdefault("domain", expected_domain)
    payload.setdefault("topic", expected_topic)
    payload["source_ref"] = expected_source_ref
    if payload["domain"] != expected_domain or payload["topic"] != expected_topic:
        raise ValueError(
            f"rascunho fora do escopo pedido: ({payload['domain']}, {payload['topic']}) "
            f"!= ({expected_domain}, {expected_topic})"
        )
    return DraftQuestion.model_validate(payload)
