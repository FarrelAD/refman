"""Parsers for BibTeX files, optional Markdown search catalogs, and reading notes."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from refman.schema import ScopeType

DOI_PATTERN = re.compile(r"10\.\d{4,9}/[^\s,;)\]`\"']+")
URL_PATTERN = re.compile(r"https?://[^\s)`\"']+")
NOTE_FIELD_RE = re.compile(r"^\s*-\s*\*\*([^*]+)\*\*\s*:\s*(.+?)\s*$")
YAML_KV_RE = re.compile(r"^\s*([A-Za-z0-9_-]+)\s*:\s*(.+?)\s*$")


@dataclass
class BibEntry:
    citekey: str
    entry_type: str
    title: str = ""
    author: str = ""
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    issn: str | None = None
    file_hint: str | None = None


@dataclass
class CatalogRecord:
    index: int
    citekey: str
    scope: ScopeType
    filename: str
    tier: str | None = None
    doi: str | None = None
    url: str | None = None
    title_hint: str = ""


@dataclass
class NoteRecord:
    citekey: str
    note_path: Path
    title: str = ""
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    filename: str | None = None


def _clean_bib_value(raw: str) -> str:
    """Normalize whitespace and strip outer BibTeX braces/quotes."""
    value = raw.strip()
    if (value.startswith("{") and value.endswith("}")) or (
        value.startswith('"') and value.endswith('"')
    ):
        value = value[1:-1]
    return re.sub(r"\s+", " ", value).strip()


def _extract_zotero_file_hint(raw_file_field: str | None) -> str | None:
    """Extract a PDF filename from Zotero/JabRef BibTeX `file = {...}` fields.

    Handles formats such as:
      - `Full Text PDF:files/123/paper.pdf:application/pdf`
      - `:references/paper.pdf:PDF`
      - `paper.pdf`
    """
    if not raw_file_field:
        return None
    for part in raw_file_field.split(";"):
        segments = [seg.strip() for seg in part.split(":")]
        for seg in segments:
            if seg.lower().endswith(".pdf"):
                return Path(seg.replace("\\", "/")).name
    candidate = raw_file_field.strip()
    if candidate.lower().endswith(".pdf"):
        return Path(candidate.replace("\\", "/")).name
    return None


def _parse_bib_fields(body: str) -> dict[str, str]:
    """Parse key = {value} pairs with balanced-brace handling."""
    fields: dict[str, str] = {}
    i = 0
    n = len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        key_start = i
        while i < n and body[i] not in "=\r\n}":
            i += 1
        key = body[key_start:i].strip().lower()
        if i >= n or body[i] != "=":
            break
        i += 1  # skip '='
        while i < n and body[i] in " \t\r\n":
            i += 1
        if i >= n:
            break

        if body[i] == "{":
            depth = 0
            val_start = i
            while i < n:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            raw_val = body[val_start:i]
        elif body[i] == '"':
            val_start = i
            i += 1
            while i < n:
                if body[i] == '"' and body[i - 1] != "\\":
                    i += 1
                    break
                i += 1
            raw_val = body[val_start:i]
        else:
            val_start = i
            while i < n and body[i] not in ",\r\n}":
                i += 1
            raw_val = body[val_start:i]

        if key:
            fields[key] = _clean_bib_value(raw_val)
    return fields


def parse_bibtex(path: Path) -> dict[str, BibEntry]:
    """Parse a single BibTeX file into a dict keyed by citekey."""
    if not path.exists():
        return {}

    text = path.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("%")]
    cleaned = "\n".join(lines)

    entries: dict[str, BibEntry] = {}
    i = 0
    n = len(cleaned)
    header_re = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,")

    while i < n:
        match = header_re.search(cleaned, i)
        if not match:
            break
        entry_type = match.group(1).lower()
        citekey = match.group(2).strip()
        brace_pos = cleaned.find("{", match.start())
        depth = 0
        j = brace_pos
        while j < n:
            if cleaned[j] == "{":
                depth += 1
            elif cleaned[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1

        body = cleaned[match.end() : j]
        i = j + 1

        if entry_type in {"comment", "preamble", "string"}:
            continue

        fields = _parse_bib_fields(body)
        year_val: int | None = None
        if "year" in fields:
            m_year = re.search(r"\d{4}", fields["year"])
            if m_year:
                year_val = int(m_year.group(0))

        doi_val = fields.get("doi")
        if doi_val:
            doi_val = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi_val).strip()

        entries[citekey] = BibEntry(
            citekey=citekey,
            entry_type=entry_type,
            title=fields.get("title", ""),
            author=fields.get("author", ""),
            year=year_val,
            doi=doi_val or None,
            url=fields.get("url") or None,
            issn=fields.get("issn") or None,
            file_hint=_extract_zotero_file_hint(fields.get("file")),
        )

    return entries


def parse_bibtex_files(paths: Iterable[Path]) -> dict[str, BibEntry]:
    """Parse and merge one or more BibTeX files."""
    merged: dict[str, BibEntry] = {}
    for bib_path in paths:
        merged.update(parse_bibtex(bib_path))
    return merged


def _strip_code(cell: str) -> str:
    return cell.strip().strip("`").strip()


def _strip_quotes(val: str) -> str:
    v = val.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1].strip()
    return v


def _split_md_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def parse_search_protocol(path: Path | None) -> list[CatalogRecord]:
    """Parse optional Markdown reference catalog tables (verified / excluded / grey)."""
    if not path or not path.exists():
        return []

    records: list[CatalogRecord] = []
    section: str | None = None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if line.startswith("## 3."):
            section = "verified"
            continue
        if line.startswith("### 3B."):
            section = "excluded"
            continue
        if line.startswith("### 3C."):
            section = "grey"
            continue
        if line.startswith("## 4.") or (line.startswith("## ") and not line.startswith("## 3.")):
            section = None
            continue

        if section is None or not line.startswith("|"):
            continue

        cells = _split_md_row(line)
        if not cells or not cells[0].isdigit():
            continue

        idx = int(cells[0])

        if section == "verified" and len(cells) >= 8:
            citekey = _strip_code(cells[1])
            filename = _strip_code(cells[6])
            status_cell = cells[7]
            tier = "tier2" if "tier-2" in status_cell.lower() else "core"
            records.append(
                CatalogRecord(
                    index=idx,
                    citekey=citekey,
                    scope="verified",
                    filename=filename,
                    tier=tier,
                    title_hint=Path(filename).stem,
                )
            )
        elif section == "excluded" and len(cells) >= 5:
            venue_cell = cells[2]
            filename = _strip_code(cells[3])
            doi_match = DOI_PATTERN.search(venue_cell)
            doi = doi_match.group(0).rstrip(".") if doi_match else None
            records.append(
                CatalogRecord(
                    index=idx,
                    citekey=f"excluded-{idx:02d}",
                    scope="excluded",
                    filename=filename,
                    tier="excluded",
                    doi=doi,
                    title_hint=Path(filename).stem,
                )
            )
        elif section == "grey" and len(cells) >= 5:
            source_cell = cells[2]
            filename = _strip_code(cells[3])
            url_match = URL_PATTERN.search(source_cell)
            url = url_match.group(0) if url_match else None
            records.append(
                CatalogRecord(
                    index=idx,
                    citekey=f"grey-{idx:02d}",
                    scope="grey",
                    filename=filename,
                    tier="grey",
                    url=url,
                    title_hint=Path(filename).stem,
                )
            )

    return records


def _extract_yaml_frontmatter(lines: list[str]) -> dict[str, str]:
    """Extract simple key: value pairs from a leading YAML frontmatter block."""
    if not lines or lines[0].strip() != "---":
        return {}
    meta: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = YAML_KV_RE.match(line)
        if match:
            meta[match.group(1).strip().lower()] = _strip_quotes(match.group(2))
    return meta


def parse_note_file(path: Path) -> NoteRecord:
    """Parse bibliographic metadata from YAML frontmatter or `- **Key**: Value` bullets."""
    citekey = path.stem
    title = ""
    year: int | None = None
    doi: str | None = None
    url: str | None = None
    filename: str | None = None

    lines = path.read_text(encoding="utf-8").splitlines()

    # 1. YAML frontmatter (Obsidian / Pandoc style)
    fm = _extract_yaml_frontmatter(lines)
    if fm:
        if fm.get("citekey"):
            citekey = fm["citekey"]
        if fm.get("title"):
            title = fm["title"]
        if fm.get("year"):
            m_year = re.search(r"\b(19|20)\d{2}\b", fm["year"])
            if m_year:
                year = int(m_year.group(0))
        if fm.get("doi"):
            m_doi = DOI_PATTERN.search(fm["doi"])
            if m_doi:
                doi = m_doi.group(0).rstrip(".")
        if fm.get("url"):
            m_url = URL_PATTERN.search(fm["url"])
            if m_url and "doi.org/" not in m_url.group(0).lower():
                url = m_url.group(0).rstrip(".,;)")
        raw_pdf = fm.get("pdf") or fm.get("file") or fm.get("pdf_file")
        if raw_pdf:
            filename = re.sub(r"^(references|papers|pdfs)[/\\]", "", raw_pdf)

    # 2. Markdown bullet metadata (`- **Key**: Value`)
    for line in lines:
        if line.strip().startswith("## 2."):
            break
        match = NOTE_FIELD_RE.match(line)
        if not match:
            continue
        label = match.group(1).strip().lower()
        value = match.group(2).strip()

        if label == "citation key":
            cleaned = _strip_code(value)
            if cleaned and not cleaned.startswith("<"):
                citekey = cleaned
        elif label == "full title" and not title:
            title = value
        elif label == "year" and year is None:
            m_year = re.search(r"\b(19|20)\d{2}\b", value)
            if m_year:
                year = int(m_year.group(0))
        elif label in {"doi", "doi / url", "url"}:
            if not doi:
                m_doi = DOI_PATTERN.search(value)
                if m_doi:
                    doi = m_doi.group(0).rstrip(".")
            if not url:
                m_url = URL_PATTERN.search(value)
                if m_url:
                    candidate = m_url.group(0).rstrip(".,;)")
                    if "doi.org/" not in candidate.lower():
                        url = candidate
        elif label == "pdf file" and not filename:
            raw_pdf = _strip_code(value)
            if raw_pdf and "<filename>" not in raw_pdf:
                filename = re.sub(r"^(references|papers|pdfs)[/\\]", "", raw_pdf)

    return NoteRecord(
        citekey=citekey,
        note_path=path,
        title=title,
        year=year,
        doi=doi,
        url=url,
        filename=filename,
    )


def parse_notes_dir(notes_dir: Path | None) -> dict[str, NoteRecord]:
    """Parse all paper notes in a notes directory (excluding _*.md templates)."""
    if not notes_dir or not notes_dir.exists():
        return {}
    notes: dict[str, NoteRecord] = {}
    for md_file in sorted(notes_dir.glob("*.md")):
        if md_file.name.startswith("_"):
            continue
        rec = parse_note_file(md_file)
        notes[rec.citekey] = rec
    return notes
