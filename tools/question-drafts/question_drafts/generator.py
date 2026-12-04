"""Gerador de rascunhos de questões CLF-C02 (ADR-0015, D-12, D-62, INV-74, AM-33).

- Valida domínio e tópico na lista fechada do `exam_spec` (D-12).
- Recusa lotes acima de 20 rascunhos por execução (D-62).
- Trata saída do LLM como texto não confiável: apenas `json.loads` + validação Pydantic estrita
  (nada é executado, AM-33). Itens inválidos são descartados com motivo registrado.
- Todo rascunho gravado sai com `"draft": true` em `question-drafts/`, nunca em `seed/` (INV-74).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from question_drafts.config import MAX_DRAFTS_PER_BATCH
from question_drafts.exam_spec import validate_domain_and_topic
from question_drafts.llm_clients import LLMClient
from question_drafts.prompts import build_generator_messages
from question_drafts.schemas import DraftQuestion, coerce_draft_payload, is_official_aws_https_url


@dataclass(frozen=True)
class DiscardedDraft:
    """Item retornado pelo LLM que falhou na validação e foi descartado."""

    index: int
    reason: str


@dataclass(frozen=True)
class GenerationResult:
    """Resultado consolidado de uma execução do gerador."""

    domain: str
    topic: str
    source_ref: str
    provider: str
    model: str
    requested_count: int
    drafts: tuple[DraftQuestion, ...]
    discarded: tuple[DiscardedDraft, ...]
    output_path: Path | None = None


def _extract_json_payload(raw_text: str) -> Any:
    """Faz parse estrito de JSON, tolerando apenas cercas ```json ... ``` se o modelo emitir."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


class DraftGenerator:
    """Orquestra a geração, validação e gravação de rascunhos em `question-drafts/`."""

    def __init__(
        self,
        llm_client: LLMClient,
        *,
        max_batch_size: int = MAX_DRAFTS_PER_BATCH,
    ) -> None:
        if max_batch_size < 1 or max_batch_size > MAX_DRAFTS_PER_BATCH:
            raise ValueError(f"max_batch_size deve estar entre 1 e {MAX_DRAFTS_PER_BATCH} (D-62).")
        self._llm = llm_client
        self._max_batch_size = max_batch_size

    def generate(
        self,
        *,
        domain: str,
        topic: str,
        source_ref: str,
        source_text: str,
        count: int,
        output_dir: Path | None = None,
    ) -> GenerationResult:
        validate_domain_and_topic(domain, topic)
        if not is_official_aws_https_url(source_ref):
            raise ValueError(
                f"source_ref deve ser URL HTTPS oficial da AWS (RC-02): {source_ref!r}"
            )
        if count < 1 or count > self._max_batch_size:
            raise ValueError(
                f"Quantidade de rascunhos ({count}) fora do limite permitido: "
                f"1 a {self._max_batch_size} por lote/PR (D-62)."
            )
        if not source_text.strip():
            raise ValueError("Conteúdo da fonte não pode ser vazio.")

        system_prompt, user_prompt = build_generator_messages(
            domain=domain,
            topic=topic,
            source_ref=source_ref,
            source_text=source_text,
            count=count,
        )
        raw_response = self._llm.complete_json(system_prompt, user_prompt)

        valid_drafts: list[DraftQuestion] = []
        discarded: list[DiscardedDraft] = []

        try:
            parsed = _extract_json_payload(raw_response)
        except json.JSONDecodeError as exc:
            discarded.append(
                DiscardedDraft(index=-1, reason=f"JSON inválido retornado pelo LLM: {exc}")
            )
            items: list[Any] = []
        else:
            if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
                items = parsed["questions"]
            elif isinstance(parsed, list):
                items = parsed
            else:
                discarded.append(
                    DiscardedDraft(
                        index=-1,
                        reason="Estrutura JSON inesperada: esperado objeto com lista 'questions'.",
                    )
                )
                items = []

        seen_ids: set[str] = set()
        for idx, item in enumerate(items[: self._max_batch_size]):
            try:
                draft = coerce_draft_payload(
                    item,
                    expected_domain=domain,
                    expected_topic=topic,
                    expected_source_ref=source_ref,
                )
            except (ValueError, ValidationError) as exc:
                discarded.append(DiscardedDraft(index=idx, reason=str(exc)))
                continue

            if draft.id in seen_ids:
                discarded.append(
                    DiscardedDraft(index=idx, reason=f"id duplicado no lote: {draft.id!r}")
                )
                continue
            seen_ids.add(draft.id)
            valid_drafts.append(draft)

        written_path: Path | None = None
        if output_dir is not None:
            written_path = self._write_batch(
                output_dir=output_dir,
                domain=domain,
                topic=topic,
                source_ref=source_ref,
                drafts=valid_drafts,
            )

        return GenerationResult(
            domain=domain,
            topic=topic,
            source_ref=source_ref,
            provider=self._llm.provider_name,
            model=self._llm.model_name,
            requested_count=count,
            drafts=tuple(valid_drafts),
            discarded=tuple(discarded),
            output_path=written_path,
        )

    def _write_batch(
        self,
        *,
        output_dir: Path,
        domain: str,
        topic: str,
        source_ref: str,
        drafts: list[DraftQuestion],
    ) -> Path:
        resolved = output_dir.resolve()
        if resolved.name == "seed":
            raise ValueError(
                "Proibido gravar rascunhos dentro de seed/ (ADR-0015, INV-74). "
                "Use question-drafts/."
            )
        resolved.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        out_path = resolved / f"drafts_{stamp}_{topic}.json"
        document = {
            "generated_at": datetime.now(UTC).isoformat(),
            "generator_provider": self._llm.provider_name,
            "generator_model": self._llm.model_name,
            "domain": domain,
            "topic": topic,
            "source_ref": source_ref,
            "questions": [d.model_dump(mode="json") for d in drafts],
        }
        out_path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return out_path
