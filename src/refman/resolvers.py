"""Legal Open Access PDF URL resolution and validated downloading."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urljoin

import httpx

from refman import __version__

PDF_MAGIC = b"%PDF-"
META_TAG_RE = re.compile(r"<meta\s+[^>]*>", re.IGNORECASE)
ATTR_RE = re.compile(r'([a-zA-Z0-9_:-]+)\s*=\s*["\']([^"\']*)["\']')
BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/pdf,text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class ResolveResult:
    url: str | None
    provider: str | None = None
    error: str | None = None


@dataclass
class DownloadResult:
    ok: bool
    bytes_written: int = 0
    error: str | None = None


def build_http_client(email: str, timeout: float = 25.0) -> httpx.Client:
    """Create a polite httpx client with redirects enabled."""
    headers = {
        "User-Agent": (
            f"refman/{__version__} (+https://github.com/LostDocument/refman; mailto:{email})"
        ),
        "Accept": "application/pdf,application/json,text/html;q=0.9,*/*;q=0.8",
    }
    return httpx.Client(headers=headers, follow_redirects=True, timeout=timeout)


def _unpaywall_pdf_urls(client: httpx.Client, doi: str, email: str) -> tuple[list[str], str | None]:
    url = f"https://api.unpaywall.org/v2/{quote(doi, safe='/')}?email={quote(email)}"
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return [], f"HTTP {resp.status_code}"
        data = resp.json()
    except Exception as exc:
        return [], str(exc)

    urls: list[str] = []
    best = data.get("best_oa_location") or {}
    if best.get("url_for_pdf"):
        urls.append(best["url_for_pdf"])

    for loc in data.get("oa_locations") or []:
        pdf_url = loc.get("url_for_pdf")
        if pdf_url and pdf_url not in urls:
            urls.append(pdf_url)

    if not urls:
        return [], "no OA PDF found"
    return urls, None


def resolve_unpaywall(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    urls, err = _unpaywall_pdf_urls(client, doi, email)
    if urls:
        return ResolveResult(urls[0], "unpaywall")
    return ResolveResult(None, "unpaywall", err)


def _openalex_pdf_urls(client: httpx.Client, doi: str, email: str) -> tuple[list[str], str | None]:
    url = (
        f"https://api.openalex.org/works/https://doi.org/{quote(doi, safe='/')}"
        f"?mailto={quote(email)}"
    )
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return [], f"HTTP {resp.status_code}"
        data = resp.json()
    except Exception as exc:
        return [], str(exc)

    urls: list[str] = []
    for key in ("best_oa_location", "primary_location"):
        loc = data.get(key) or {}
        pdf_url = loc.get("pdf_url")
        if pdf_url and pdf_url not in urls:
            urls.append(pdf_url)

    for loc in data.get("locations") or []:
        pdf_url = loc.get("pdf_url")
        if pdf_url and pdf_url not in urls:
            urls.append(pdf_url)

    oa = data.get("open_access") or {}
    oa_url = oa.get("oa_url")
    if oa_url and oa_url.lower().endswith(".pdf") and oa_url not in urls:
        urls.append(oa_url)

    if not urls:
        return [], "no OA PDF found"
    return urls, None


def resolve_openalex(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    urls, err = _openalex_pdf_urls(client, doi, email)
    if urls:
        return ResolveResult(urls[0], "openalex")
    return ResolveResult(None, "openalex", err)


def resolve_europepmc(client: httpx.Client, doi: str) -> ResolveResult:
    url = (
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
        f"?query=DOI:%22{quote(doi)}%22&format=json"
    )
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return ResolveResult(None, "europepmc", f"HTTP {resp.status_code}")
        data = resp.json()
    except Exception as exc:
        return ResolveResult(None, "europepmc", str(exc))

    results = (data.get("resultList") or {}).get("result") or []
    for item in results:
        pmcid = item.get("pmcid")
        if pmcid and item.get("isOpenAccess") == "Y":
            pdf_url = f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmcid}&blobtype=pdf"
            return ResolveResult(pdf_url, "europepmc")

    return ResolveResult(None, "europepmc", "no OA PMCID found")


def extract_citation_pdf_url(html_text: str, base_url: str) -> str | None:
    """Extract <meta name="citation_pdf_url" content="..."> from an academic landing page."""
    for tag in META_TAG_RE.findall(html_text):
        attrs = {k.lower(): html.unescape(v.strip()) for k, v in ATTR_RE.findall(tag)}
        if attrs.get("name", "").lower() == "citation_pdf_url" and attrs.get("content"):
            return urljoin(base_url, attrs["content"])
    return None


def resolve_ojs_meta(client: httpx.Client, doi: str) -> ResolveResult:
    """Resolve direct PDF URL from <meta name="citation_pdf_url"> on the DOI landing page."""
    landing = f"https://doi.org/{doi}"
    try:
        resp = client.get(landing, headers=BROWSER_HEADERS)
        if resp.status_code != 200:
            return ResolveResult(None, "ojs_meta", f"HTTP {resp.status_code}")
        content_type = resp.headers.get("content-type", "").lower()
        if "pdf" in content_type:
            return ResolveResult(str(resp.url), "ojs_meta")
        if "html" not in content_type:
            return ResolveResult(None, "ojs_meta", f"unexpected content-type: {content_type}")
        pdf_url = extract_citation_pdf_url(resp.text, str(resp.url))
        if pdf_url:
            return ResolveResult(pdf_url, "ojs_meta")
        return ResolveResult(None, "ojs_meta", "citation_pdf_url meta not found")
    except Exception as exc:
        return ResolveResult(None, "ojs_meta", str(exc))


def resolve_oa_pdf_candidates(client: httpx.Client, doi: str, email: str) -> list[ResolveResult]:
    """Collect deduplicated legal OA PDF URL candidates across providers in priority order."""
    candidates: list[ResolveResult] = []
    seen_urls: set[str] = set()

    def _add(url: str, provider: str) -> None:
        if url not in seen_urls:
            seen_urls.add(url)
            candidates.append(ResolveResult(url, provider))

    unpaywall_urls, _ = _unpaywall_pdf_urls(client, doi, email)
    for u in unpaywall_urls:
        _add(u, "unpaywall")

    openalex_urls, _ = _openalex_pdf_urls(client, doi, email)
    for u in openalex_urls:
        _add(u, "openalex")

    epmc_res = resolve_europepmc(client, doi)
    if epmc_res.url:
        _add(epmc_res.url, "europepmc")

    ojs_res = resolve_ojs_meta(client, doi)
    if ojs_res.url:
        _add(ojs_res.url, "ojs_meta")

    return candidates


def resolve_oa_pdf_url(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    """Try legal Open Access providers in order to locate a direct PDF URL."""
    candidates = resolve_oa_pdf_candidates(client, doi, email)
    if candidates:
        return candidates[0]
    return ResolveResult(None, None, "no legal OA PDF URL found")


def download_file(
    client: httpx.Client,
    url: str,
    dest_path: Path,
    expect_pdf: bool = True,
) -> DownloadResult:
    """Stream-download a URL to dest_path atomically, validating %PDF- magic bytes for PDFs."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_name(dest_path.name + ".part")

    try:
        with client.stream("GET", url, headers=BROWSER_HEADERS) as resp:
            if resp.status_code != 200:
                return DownloadResult(False, 0, f"HTTP {resp.status_code}")

            total = 0
            header_buf = bytearray()
            with part_path.open("wb") as handle:
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if not chunk:
                        continue
                    if len(header_buf) < len(PDF_MAGIC):
                        header_buf.extend(chunk[: len(PDF_MAGIC) - len(header_buf)])
                    handle.write(chunk)
                    total += len(chunk)

        if total == 0:
            part_path.unlink(missing_ok=True)
            return DownloadResult(False, 0, "empty response")

        if expect_pdf and not bytes(header_buf).startswith(PDF_MAGIC):
            part_path.unlink(missing_ok=True)
            return DownloadResult(
                False,
                0,
                "downloaded content is not a valid PDF "
                "(likely HTML landing/paywall/challenge page)",
            )

        part_path.replace(dest_path)
        return DownloadResult(True, total)
    except Exception as exc:
        part_path.unlink(missing_ok=True)
        return DownloadResult(False, 0, str(exc))
