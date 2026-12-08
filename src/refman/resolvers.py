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
        "User-Agent": f"refman/{__version__} (+https://github.com/FarrelAD/refman; mailto:{email})",
        "Accept": "application/pdf,application/json,text/html;q=0.9,*/*;q=0.8",
    }
    return httpx.Client(headers=headers, follow_redirects=True, timeout=timeout)


def resolve_unpaywall(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    url = f"https://api.unpaywall.org/v2/{quote(doi, safe='/')}?email={quote(email)}"
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return ResolveResult(None, "unpaywall", f"HTTP {resp.status_code}")
        data = resp.json()
    except Exception as exc:
        return ResolveResult(None, "unpaywall", str(exc))

    best = data.get("best_oa_location") or {}
    if best.get("url_for_pdf"):
        return ResolveResult(best["url_for_pdf"], "unpaywall")

    for loc in data.get("oa_locations") or []:
        if loc.get("url_for_pdf"):
            return ResolveResult(loc["url_for_pdf"], "unpaywall")

    return ResolveResult(None, "unpaywall", "no OA PDF found")


def resolve_openalex(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    url = (
        f"https://api.openalex.org/works/https://doi.org/{quote(doi, safe='/')}"
        f"?mailto={quote(email)}"
    )
    try:
        resp = client.get(url)
        if resp.status_code != 200:
            return ResolveResult(None, "openalex", f"HTTP {resp.status_code}")
        data = resp.json()
    except Exception as exc:
        return ResolveResult(None, "openalex", str(exc))

    for key in ("best_oa_location", "primary_location"):
        loc = data.get(key) or {}
        if loc.get("pdf_url"):
            return ResolveResult(loc["pdf_url"], "openalex")

    for loc in data.get("locations") or []:
        if loc.get("pdf_url"):
            return ResolveResult(loc["pdf_url"], "openalex")

    oa = data.get("open_access") or {}
    oa_url = oa.get("oa_url")
    if oa_url and oa_url.lower().endswith(".pdf"):
        return ResolveResult(oa_url, "openalex")

    return ResolveResult(None, "openalex", "no OA PDF found")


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
        resp = client.get(landing)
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


def resolve_oa_pdf_url(client: httpx.Client, doi: str, email: str) -> ResolveResult:
    """Try legal Open Access providers in order to locate a direct PDF URL."""
    for res in (
        resolve_unpaywall(client, doi, email),
        resolve_openalex(client, doi, email),
        resolve_europepmc(client, doi),
        resolve_ojs_meta(client, doi),
    ):
        if res.url:
            return res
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
        with client.stream("GET", url) as resp:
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
