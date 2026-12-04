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
from question_drafts.json_utils import extract_json_payload
from question_drafts.llm_clients import LLMClient
from question_drafts.paths import checked_output_dir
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
        allow_outside: bool = False,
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
        if output_dir is not None:
            # Falha cedo, antes de gastar uma chamada ao LLM
            checked_output_dir(output_dir, allow_outside=allow_outside)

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
            parsed = extract_json_payload(raw_response)
        except ValueError as exc:  # inclui json.JSONDecodeError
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
        # O teto vale para o `count` pedido (D-62): excedente devolvido pelo LLM é descartado
        for idx in range(count, len(items)):
            discarded.append(
                DiscardedDraft(
                    index=idx,
                    reason=f"excedente descartado: LLM devolveu mais de {count} item(ns) pedido(s)",
                )
            )
        for idx, item in enumerate(items[:count]):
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
        # Sem rascunho válido não se grava arquivo (evita lotes vazios no diretório)
        if output_dir is not None and valid_drafts:
            written_path = self._write_batch(
                output_dir=output_dir,
                allow_outside=allow_outside,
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
        allow_outside: bool,
        domain: str,
        topic: str,
        source_ref: str,
        drafts: list[DraftQuestion],
    ) -> Path:
        resolved = checked_output_dir(output_dir, allow_outside=allow_outside)
        resolved.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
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
        # Modo "x": nunca sobrescreve um lote existente
        with out_path.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        return out_path
