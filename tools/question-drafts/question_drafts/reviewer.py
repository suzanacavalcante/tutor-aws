"""LLM revisor de rascunhos (ADR-0015, D-64, AM-33, AM-34, AM-36).

O revisor:
- lê cada rascunho em modo somente leitura (NUNCA altera o arquivo de rascunhos);
- aponta apenas suspeitas (ambiguidade, gabarito sem sustentação na fonte, distrator plausível,
  preço/limite volátil RN-08, semelhança com dump/prova RC-02);
- NUNCA aprova nem reprova;
- gera relatório Markdown para acompanhar o PR humano do lote (incluindo espaço para registrar a
  proporção aprovados/gerados pedida na consequência negativa do ADR-0015).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from question_drafts.generator import _extract_json_payload
from question_drafts.llm_clients import LLMClient
from question_drafts.prompts import build_reviewer_messages
from question_drafts.schemas import DraftReviewItem, ReviewSuspicion


@dataclass(frozen=True)
class ReviewReport:
    """Relatório de suspeitas produzido pelo LLM revisor (nunca é aprovação)."""

    reviewed_at: str
    reviewer_provider: str
    reviewer_model: str
    drafts_file: Path | None
    items: tuple[DraftReviewItem, ...]

    @property
    def total_drafts(self) -> int:
        return len(self.items)

    @property
    def drafts_with_suspicions(self) -> int:
        return sum(1 for item in self.items if item.suspicions)

    @property
    def total_suspicions(self) -> int:
        return sum(len(item.suspicions) for item in self.items)

    def to_markdown(self) -> str:
        lines = [
            "# Relatório do LLM Revisor — Lote de Rascunhos (ADR-0015)",
            "",
            "> **Aviso (ADR-0015 / AM-34):** este relatório lista **apenas suspeitas** para apoio "
            "à revisão humana. O LLM revisor **não aprova nem reprova** questões. "
            "Cada questão precisa ser conferida contra o `source_ref` e o checklist **RN-11** "
            "por quem responde pelo projeto antes de entrar em `study-api/seed/questions.json`.",
            "",
            f"- **Data (UTC):** {self.reviewed_at}",
            f"- **Revisor:** `{self.reviewer_provider}` / `{self.reviewer_model}`",
            f"- **Rascunhos analisados:** {self.total_drafts}",
            f"- **Rascunhos com suspeitas:** {self.drafts_with_suspicions}",
            f"- **Total de suspeitas apontadas:** {self.total_suspicions}",
            "",
            "## Suspeitas por rascunho",
            "",
        ]
        for item in self.items:
            lines.append(f"### `{item.question_id}`")
            if item.reviewer_error:
                lines.append(f"- **[erro do revisor — revisar manualmente]** {item.reviewer_error}")
            elif not item.suspicions:
                lines.append(
                    "- Nenhuma suspeita apontada automaticamente (ainda exige conferência humana "
                    "integral contra a fonte e RN-11)."
                )
            else:
                for suspicion in item.suspicions:
                    lines.append(
                        f"- **[{suspicion.severity.upper()} | `{suspicion.category}`]** "
                        f"{suspicion.detail}"
                    )
            lines.append("")

        lines.extend(
            [
                "## Métrica de aproveitamento do lote (ADR-0015 — preencher no PR)",
                "",
                f"- Rascunhos gerados no lote: **{self.total_drafts}**",
                "- Rascunhos aprovados e promovidos ao seed: **_<preencher>_**",
                "- Proporção aprovados / gerados: **_<preencher %>_** "
                "(use `question-drafts promote-stats --generated N --approved M`)",
                "",
            ]
        )
        return "\n".join(lines)


def format_approval_stats(generated: int, approved: int) -> str:
    """Calcula a proporção de rascunhos aprovados por lote para registro no PR (ADR-0015)."""
    if generated <= 0:
        raise ValueError("generated deve ser maior que zero.")
    if approved < 0 or approved > generated:
        raise ValueError("approved deve estar entre 0 e generated.")
    pct = (approved / generated) * 100.0
    return (
        f"Aproveitamento do lote (ADR-0015): {approved}/{generated} ({pct:.1f}%) "
        "rascunhos aprovados após revisão humana."
    )


class DraftReviewer:
    """Executa revisão de suspeitas sem jamais modificar os rascunhos nem aprová-los."""

    def __init__(self, llm_client: LLMClient) -> None:
        self._llm = llm_client

    def review_drafts(
        self,
        *,
        drafts: list[dict[str, Any]],
        source_text: str,
        drafts_file: Path | None = None,
        report_output_path: Path | None = None,
    ) -> ReviewReport:
        items: list[DraftReviewItem] = []
        for idx, draft in enumerate(drafts):
            qid = str(draft.get("id") or f"<draft-{idx}>")
            source_ref = str(draft.get("source_ref") or "")
            system_prompt, user_prompt = build_reviewer_messages(
                draft=draft,
                source_ref=source_ref,
                source_text=source_text,
            )
            try:
                raw_response = self._llm.complete_json(system_prompt, user_prompt)
                parsed = _extract_json_payload(raw_response)
                suspicions = self._parse_suspicions(parsed)
            except (json.JSONDecodeError, ValueError, ValidationError) as exc:
                items.append(
                    DraftReviewItem(
                        question_id=qid,
                        suspicions=[],
                        reviewer_error=f"Saída inválida do revisor descartada: {exc}",
                    )
                )
            else:
                items.append(DraftReviewItem(question_id=qid, suspicions=suspicions))

        report = ReviewReport(
            reviewed_at=datetime.now(UTC).isoformat(),
            reviewer_provider=self._llm.provider_name,
            reviewer_model=self._llm.model_name,
            drafts_file=drafts_file,
            items=tuple(items),
        )
        if report_output_path is not None:
            report_output_path.parent.mkdir(parents=True, exist_ok=True)
            report_output_path.write_text(report.to_markdown(), encoding="utf-8")
        return report

    def review_file(
        self,
        *,
        drafts_file: Path,
        source_text: str,
        report_output_path: Path | None = None,
    ) -> ReviewReport:
        """Lê um arquivo de rascunhos sem modificá-lo e produz o relatório de suspeitas."""
        raw = json.loads(drafts_file.read_text(encoding="utf-8"))
        drafts = raw.get("questions") if isinstance(raw, dict) else raw
        if not isinstance(drafts, list):
            raise ValueError("Arquivo de rascunhos deve conter uma lista 'questions'.")
        return self.review_drafts(
            drafts=drafts,
            source_text=source_text,
            drafts_file=drafts_file,
            report_output_path=report_output_path,
        )

    @staticmethod
    def _parse_suspicions(parsed: Any) -> list[ReviewSuspicion]:
        if not isinstance(parsed, dict) or not isinstance(parsed.get("suspicions"), list):
            raise ValueError("Esperado objeto JSON com chave 'suspicions' (lista).")
        return [ReviewSuspicion.model_validate(item) for item in parsed["suspicions"]]
