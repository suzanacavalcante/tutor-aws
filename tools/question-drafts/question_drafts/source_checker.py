"""Verificador de fontes (`source_ref`) do banco de questões (RF-36, D-63, RNF-17).

Precisa de rede quando executado contra a documentação real da AWS, por isso vive fora
dos testes unitários do seed (RNF-17). Deve ser rodado a cada lote e antes de cada
demonstração (D-63).
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx

from question_drafts.schemas import is_official_aws_https_url

SourceStatus = Literal["ok", "redirect", "not_found", "http_error", "network_error", "invalid_host"]


@dataclass(frozen=True)
class SourceCheckEntry:
    """Resultado da verificação HTTP de uma URL `source_ref` única."""

    url: str
    question_ids: tuple[str, ...]
    status: SourceStatus
    http_status: int | None = None
    redirect_location: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class SourceCheckReport:
    """Relatório consolidado do verificador de fontes."""

    seed_path: Path
    entries: tuple[SourceCheckEntry, ...]

    @property
    def total_urls(self) -> int:
        return len(self.entries)

    @property
    def ok_entries(self) -> tuple[SourceCheckEntry, ...]:
        return tuple(e for e in self.entries if e.status == "ok")

    @property
    def problem_entries(self) -> tuple[SourceCheckEntry, ...]:
        return tuple(e for e in self.entries if e.status != "ok")

    @property
    def has_issues(self) -> bool:
        return bool(self.problem_entries)

    def to_dict(self) -> dict[str, object]:
        return {
            "seed_path": str(self.seed_path),
            "total_urls": self.total_urls,
            "ok_count": len(self.ok_entries),
            "issues_count": len(self.problem_entries),
            "issues": [
                {
                    "url": e.url,
                    "status": e.status,
                    "http_status": e.http_status,
                    "redirect_location": e.redirect_location,
                    "error": e.error,
                    "question_ids": list(e.question_ids),
                }
                for e in self.problem_entries
            ],
        }

    def to_text(self) -> str:
        lines = [
            f"Verificador de fontes (RF-36) — {self.seed_path}",
            f"URLs únicas verificadas: {self.total_urls} | "
            f"OK (200): {len(self.ok_entries)} | "
            f"Com problema: {len(self.problem_entries)}",
        ]
        if not self.problem_entries:
            lines.append("Todas as URLs de source_ref responderam 200 OK sem redirecionamento.")
            return "\n".join(lines)

        lines.append("")
        lines.append("Fontes com problema:")
        for entry in self.problem_entries:
            qids = ", ".join(entry.question_ids)
            if entry.status == "redirect":
                lines.append(
                    f"- [REDIRECT {entry.http_status}] {entry.url} -> {entry.redirect_location} "
                    f"(questões: {qids})"
                )
            elif entry.status == "not_found":
                lines.append(f"- [404 NOT FOUND] {entry.url} (questões: {qids})")
            elif entry.status == "http_error":
                lines.append(f"- [HTTP {entry.http_status}] {entry.url} (questões: {qids})")
            elif entry.status == "invalid_host":
                lines.append(
                    f"- [HOST INVÁLIDO] {_printable(entry.url)} "
                    f"(fora de https://*.aws.amazon.com; sem requisição) (questões: {qids})"
                )
            else:
                lines.append(f"- [NETWORK ERROR] {entry.url} ({entry.error}) (questões: {qids})")
        return "\n".join(lines)


def _printable(url: str) -> str:
    """Escapa quebras de linha e controles para a URL não forjar linhas no relatório."""
    return url.encode("unicode_escape").decode("ascii")


class SourceChecker:
    """Verifica se cada `source_ref` do seed responde 200 sem redirecionar."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 15.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._http_client = http_client

    def check_seed_file(
        self,
        seed_path: Path,
        *,
        include_inactive: bool = False,
    ) -> SourceCheckReport:
        raw = json.loads(seed_path.read_text(encoding="utf-8"))
        questions = raw.get("questions", [])
        if not isinstance(questions, list):
            raise ValueError("Campo 'questions' ausente ou inválido no seed.")

        url_to_qids: dict[str, list[str]] = defaultdict(list)
        for q in questions:
            if not isinstance(q, dict):
                continue
            if not include_inactive and not q.get("is_active", True):
                continue
            url = q.get("source_ref")
            qid = str(q.get("id") or "<sem-id>")
            if isinstance(url, str) and url.strip():
                url_to_qids[url.strip()].append(qid)

        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(
            timeout=self._timeout,
            follow_redirects=False,
        )
        entries: list[SourceCheckEntry] = []
        try:
            for url in sorted(url_to_qids):
                qids = tuple(url_to_qids[url])
                if not is_official_aws_https_url(url):
                    # Sem requisição: evita SSRF/exfiltração a partir de um seed adulterado
                    entries.append(
                        SourceCheckEntry(url=url, question_ids=qids, status="invalid_host")
                    )
                    continue
                entries.append(self._check_one(client, url, qids))
        finally:
            if owns_client:
                client.close()

        return SourceCheckReport(seed_path=seed_path, entries=tuple(entries))

    @staticmethod
    def _check_one(
        client: httpx.Client,
        url: str,
        question_ids: tuple[str, ...],
    ) -> SourceCheckEntry:
        headers = {"User-Agent": "tutor-aws-source-checker/0.1"}
        try:
            response = client.head(url, headers=headers, follow_redirects=False)
            if response.status_code in (405, 501):
                response = client.get(url, headers=headers, follow_redirects=False)
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            return SourceCheckEntry(
                url=url,
                question_ids=question_ids,
                status="network_error",
                error=type(exc).__name__,
            )

        code = response.status_code
        if code == 200:
            return SourceCheckEntry(
                url=url, question_ids=question_ids, status="ok", http_status=200
            )
        if 300 <= code < 400:
            return SourceCheckEntry(
                url=url,
                question_ids=question_ids,
                status="redirect",
                http_status=code,
                redirect_location=response.headers.get("location"),
            )
        if code == 404:
            return SourceCheckEntry(
                url=url,
                question_ids=question_ids,
                status="not_found",
                http_status=404,
            )
        return SourceCheckEntry(
            url=url,
            question_ids=question_ids,
            status="http_error",
            http_status=code,
        )
