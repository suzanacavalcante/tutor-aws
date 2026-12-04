"""Testes unitários sem rede do verificador de fontes e leitor de docs AWS (RF-36, RC-02)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from question_drafts.source_checker import SourceChecker
from question_drafts.source_fetcher import fetch_aws_doc_text, html_to_plain_text


def test_verificador_acusa_200_404_redirecionamento_405_fallback_e_erro_de_rede(
    tmp_path: Path,
) -> None:
    seed_file = tmp_path / "questions.json"
    seed_file.write_text(
        json.dumps(
            {
                "bank_version": "2.0.0",
                "questions": [
                    {
                        "id": "cc-001",
                        "source_ref": "https://docs.aws.amazon.com/ok-page.html",
                        "is_active": True,
                    },
                    {
                        "id": "cc-002",
                        "source_ref": "https://docs.aws.amazon.com/ok-page.html",
                        "is_active": True,
                    },
                    {
                        "id": "sc-001",
                        "source_ref": "https://docs.aws.amazon.com/missing-page.html",
                        "is_active": True,
                    },
                    {
                        "id": "ts-001",
                        "source_ref": "https://docs.aws.amazon.com/moved-page.html",
                        "is_active": True,
                    },
                    {
                        "id": "bp-001",
                        "source_ref": "https://docs.aws.amazon.com/head-not-allowed.html",
                        "is_active": True,
                    },
                    {
                        "id": "bp-002",
                        "source_ref": "https://docs.aws.amazon.com/timeout-page.html",
                        "is_active": True,
                    },
                    {
                        "id": "old-001",
                        "source_ref": "https://docs.aws.amazon.com/inactive-404.html",
                        "is_active": False,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/ok-page.html":
            return httpx.Response(200)
        if path == "/missing-page.html":
            return httpx.Response(404)
        if path == "/moved-page.html":
            return httpx.Response(
                301,
                headers={"Location": "https://docs.aws.amazon.com/new-page.html"},
            )
        if path == "/head-not-allowed.html":
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(200)
        if path == "/timeout-page.html":
            raise httpx.ConnectTimeout("timeout simulado", request=request)
        return httpx.Response(404)

    http_client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    report = SourceChecker(http_client=http_client).check_seed_file(seed_file)

    # URL duplicada (cc-001, cc-002) checada 1 vez; inativa ignorada por padrão -> 5 URLs únicas
    assert report.total_urls == 5
    assert report.has_issues is True
    by_url = {e.url: e for e in report.entries}

    assert by_url["https://docs.aws.amazon.com/ok-page.html"].status == "ok"
    assert by_url["https://docs.aws.amazon.com/ok-page.html"].question_ids == ("cc-001", "cc-002")
    assert by_url["https://docs.aws.amazon.com/head-not-allowed.html"].status == "ok"

    assert by_url["https://docs.aws.amazon.com/missing-page.html"].status == "not_found"
    assert by_url["https://docs.aws.amazon.com/missing-page.html"].http_status == 404

    redir = by_url["https://docs.aws.amazon.com/moved-page.html"]
    assert redir.status == "redirect"
    assert redir.http_status == 301
    assert redir.redirect_location == "https://docs.aws.amazon.com/new-page.html"

    net = by_url["https://docs.aws.amazon.com/timeout-page.html"]
    assert net.status == "network_error"
    assert net.error == "ConnectTimeout"

    text = report.to_text()
    assert "404 NOT FOUND" in text
    assert "REDIRECT 301" in text
    assert "NETWORK ERROR" in text


def test_source_fetcher_remove_scripts_e_bloqueia_redirect_fora_da_aws() -> None:
    html = (
        "<html><head><script>alert(1)</script><style>body{}</style></head>"
        "<body><h1>S3</h1><p>Object storage.</p></body></html>"
    )
    assert html_to_plain_text(html) == "S3\nObject storage."

    def bad_redirect(request: httpx.Request) -> httpx.Response:
        if request.url.host == "docs.aws.amazon.com":
            return httpx.Response(302, headers={"Location": "https://evil.example.com/payload"})
        return httpx.Response(200, text="<html><body>evil</body></html>")

    client = httpx.Client(transport=httpx.MockTransport(bad_redirect), follow_redirects=True)
    with pytest.raises(ValueError, match="fora da AWS"):
        fetch_aws_doc_text("https://docs.aws.amazon.com/s3/", client=client)

    with pytest.raises(ValueError, match="RC-02"):
        fetch_aws_doc_text("http://docs.aws.amazon.com/s3/")
