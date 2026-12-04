"""Leitor seguro de páginas da documentação oficial da AWS (RC-02, AM-33).

Rejeita qualquer URL fora de `https://aws.amazon.com` / `https://*.aws.amazon.com`.
Redirecionamentos são seguidos à mão (até `MAX_REDIRECTS`) e cada destino é validado ANTES da
requisição seguinte, para que nenhuma requisição saia para host externo (SSRF, ex.:
169.254.169.254). A leitura é por stream com teto de bytes e só aceita Content-Type textual.
"""

from __future__ import annotations

from html.parser import HTMLParser

import httpx

from question_drafts.schemas import is_official_aws_https_url

_SKIP_TAGS = frozenset({"script", "style", "noscript", "svg"})

#: Máximo de redirecionamentos seguidos à mão.
MAX_REDIRECTS = 3
#: Teto de bytes lidos (já descomprimidos) de uma página da fonte.
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_ALLOWED_CONTENT_TYPES = frozenset({"text/html", "text/plain", "application/xhtml+xml"})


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


def _read_capped(response: httpx.Response, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(f"Fonte excede o teto de {max_bytes} bytes; leitura abortada.")
        chunks.append(chunk)
    return b"".join(chunks)


def fetch_aws_doc_text(
    url: str,
    *,
    timeout_seconds: float = 15.0,
    max_chars: int = 24_000,
    max_bytes: int = MAX_RESPONSE_BYTES,
    client: httpx.Client | None = None,
) -> str:
    """Baixa uma página oficial da AWS em HTTPS e devolve texto plano seguro para o prompt."""
    if not is_official_aws_https_url(url):
        raise ValueError("URL fora da documentação oficial da AWS em HTTPS (RC-02).")

    owns_client = client is None
    http = client or httpx.Client(timeout=timeout_seconds, follow_redirects=False)
    try:
        current = url.strip()
        for _ in range(MAX_REDIRECTS + 1):
            if not is_official_aws_https_url(current):
                raise ValueError("Redirecionamento para host fora da AWS bloqueado (RC-02).")
            with http.stream(
                "GET",
                current,
                headers={"User-Agent": "tutor-aws-question-drafts/0.1"},
                follow_redirects=False,
            ) as response:
                location = response.headers.get("location")
                if response.status_code in (301, 302, 303, 307, 308) and location:
                    current = str(httpx.URL(current).join(location))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                media_type = content_type.split(";", 1)[0].strip().lower()
                if media_type not in _ALLOWED_CONTENT_TYPES:
                    raise ValueError(f"Content-Type não textual recusado: {media_type!r}.")
                body = _read_capped(response, max_bytes)
                text = body.decode(response.encoding or "utf-8", errors="replace")
                return html_to_plain_text(text, max_chars=max_chars)
        raise ValueError(f"Redirecionamentos demais (máximo {MAX_REDIRECTS}).")
    finally:
        if owns_client:
            http.close()
