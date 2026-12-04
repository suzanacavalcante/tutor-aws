"""Guardas de caminho de saída: rascunhos nunca vão para `seed/` nem sobrescrevem arquivos.

Regra de ouro (ADR-0015, INV-74): rascunhos de LLM não chegam ao banco ativo.
"""

from __future__ import annotations

from pathlib import Path

OUTPUT_DIR_NAME = "question-drafts"


def _reject_seed(resolved: Path) -> None:
    if "seed" in resolved.parts:
        raise ValueError(
            "Proibido gravar dentro de seed/ (ADR-0015, INV-74). Use question-drafts/."
        )


def _require_inside_drafts_dir(resolved: Path, allow_outside: bool) -> None:
    if not allow_outside and OUTPUT_DIR_NAME not in resolved.parts:
        raise ValueError(
            f"Saída fora de {OUTPUT_DIR_NAME}/ recusada; use --allow-outside se for intencional."
        )


def checked_output_dir(output_dir: Path, *, allow_outside: bool = False) -> Path:
    """Resolve o diretório de saída recusando `seed/` e, sem flag, qualquer lugar fora de
    `question-drafts/`."""
    resolved = output_dir.resolve()
    _reject_seed(resolved)
    _require_inside_drafts_dir(resolved, allow_outside)
    return resolved


def checked_output_file(
    output_file: Path,
    *,
    protected: Path | None = None,
    allow_outside: bool = False,
    force: bool = False,
) -> Path:
    """Resolve o arquivo de saída do relatório sem permitir sobrescrever a entrada nem
    qualquer arquivo existente (salvo `force`)."""
    resolved = output_file.resolve()
    _reject_seed(resolved)
    _require_inside_drafts_dir(resolved, allow_outside)
    if protected is not None and (
        resolved == protected.resolve()
        or (resolved.exists() and protected.exists() and resolved.samefile(protected))
    ):
        raise ValueError("A saída não pode ser o próprio arquivo de rascunhos de entrada.")
    if resolved.exists() and not force:
        raise ValueError(f"Arquivo já existe: {resolved.name!r}; use --force para sobrescrever.")
    return resolved
