"""Tests for Open Access resolution and PDF download validation."""

from pathlib import Path

import httpx
import respx

from refman.resolvers import (
    download_file,
    extract_citation_pdf_url,
    resolve_oa_pdf_url,
)


def test_extract_citation_pdf_url() -> None:
    html = (
        "<html><head>"
        '<meta content="https://journal.example.org/article/download/123/456" '
        'name="citation_pdf_url" />'
        "</head></html>"
    )
    assert (
        extract_citation_pdf_url(html, "https://journal.example.org/article/view/123")
        == "https://journal.example.org/article/download/123/456"
    )


@respx.mock
def test_resolve_unpaywall_hit() -> None:
    doi = "10.3390/agriculture12060866"
    respx.get(f"https://api.unpaywall.org/v2/{doi}").mock(
        return_value=httpx.Response(
            200,
            json={
                "best_oa_location": {"url_for_pdf": "https://www.mdpi.com/2077-0472/12/6/866/pdf"}
            },
        )
    )
    with httpx.Client() as client:
        res = resolve_oa_pdf_url(client, doi, "test@example.org")
    assert res.provider == "unpaywall"
    assert res.url == "https://www.mdpi.com/2077-0472/12/6/866/pdf"


@respx.mock
def test_resolve_falls_back_to_ojs_meta() -> None:
    doi = "10.24843/SOCA.2024.v18.i03.p01"
    respx.get(f"https://api.unpaywall.org/v2/{doi}").mock(return_value=httpx.Response(404))
    respx.get(f"https://api.openalex.org/works/https://doi.org/{doi}").mock(
        return_value=httpx.Response(200, json={"best_oa_location": None})
    )
    respx.get("https://www.ebi.ac.uk/europepmc/webservices/rest/search").mock(
        return_value=httpx.Response(200, json={"resultList": {"result": []}})
    )
    respx.get(f"https://doi.org/{doi}").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text='<meta name="citation_pdf_url" content="https://ojs.example.org/article/download/1/2">',
        )
    )
    with httpx.Client() as client:
        res = resolve_oa_pdf_url(client, doi, "test@example.org")
    assert res.provider == "ojs_meta"
    assert res.url == "https://ojs.example.org/article/download/1/2"


@respx.mock
def test_download_validates_pdf_magic(tmp_path: Path) -> None:
    pdf_url = "https://example.org/paper.pdf"
    html_url = "https://example.org/paywall.pdf"
    respx.get(pdf_url).mock(return_value=httpx.Response(200, content=b"%PDF-1.7\nfake pdf body"))
    respx.get(html_url).mock(
        return_value=httpx.Response(200, content=b"<html><body>Login required</body></html>")
    )

    with httpx.Client() as client:
        ok_path = tmp_path / "good.pdf"
        ok_res = download_file(client, pdf_url, ok_path, expect_pdf=True)
        assert ok_res.ok
        assert ok_path.exists()

        bad_path = tmp_path / "bad.pdf"
        bad_res = download_file(client, html_url, bad_path, expect_pdf=True)
        assert not bad_res.ok
        assert not bad_path.exists()
