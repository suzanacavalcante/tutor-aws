"""Leitor seguro de páginas da documentação oficial da AWS (RC-02, AM-33).

Rejeita qualquer URL fora de `https://aws.amazon.com` / `https://*.aws.amazon.com`,
inclusive após redirecionamento, e converte HTML em texto simples truncado.
"""

from __future__ import annotations

from html.parser import HTMLParser

import httpx

from question_drafts.schemas import is_official_aws_https_url

_SKIP_TAGS = frozenset({"script", "style", "noscript", "svg"})


class _HTMLTextExtractor(HTMLParser):
    """Extrai texto visível de HTML descartando scripts e estilos."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in _SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in _SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            cleaned = " ".join(data.split())
            if cleaned:
                self._parts.append(cleaned)

    def text(self) -> str:
        return "\n".join(self._parts)


def html_to_plain_text(raw_html: str, *, max_chars: int = 24_000) -> str:
    """Converte HTML em texto plano e trunca em `max_chars`."""
    parser = _HTMLTextExtractor()
    parser.feed(raw_html)
    parser.close()
    text = parser.text()
    if len(text) > max_chars:
        return text[:max_chars]
    return text


def fetch_aws_doc_text(
    url: str,
    *,
    timeout_seconds: float = 15.0,
    max_chars: int = 24_000,
    client: httpx.Client | None = None,
) -> str:
    """Baixa uma página oficial da AWS em HTTPS e devolve texto plano seguro para o prompt."""
    if not is_official_aws_https_url(url):
        raise ValueError(f"URL fora da documentação oficial da AWS em HTTPS (RC-02): {url!r}")

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_seconds, follow_redirects=True)
    try:
        response = http.get(url, headers={"User-Agent": "tutor-aws-question-drafts/0.1"})
        response.raise_for_status()
        final_url = str(response.url)
        if not is_official_aws_https_url(final_url):
            raise ValueError(
                f"Redirecionamento para host fora da AWS bloqueado (RC-02): {final_url!r}"
            )
        return html_to_plain_text(response.text, max_chars=max_chars)
    finally:
        if owns_client:
            http.close()
