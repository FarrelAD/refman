"""Self-contained tests for BibTeX, Zotero file hints, catalog, and YAML/Markdown notes."""

from pathlib import Path

from refman.parsers import (
    parse_bibtex,
    parse_bibtex_files,
    parse_notes_dir,
    parse_search_protocol,
)


def test_parse_bibtex_with_accents_and_zotero_file(tmp_path: Path) -> None:
    bib = tmp_path / "references.bib"
    bib.write_text(
        r"""
% Comment line
@article{aranguri2025literacy,
    author = {Arangur{\'i}, Mar{\'i}a and Mera, Huilder},
    title  = {Digital Literacy and Technology Adoption},
    year   = {2025},
    doi    = {https://doi.org/10.3390/agriengineering7090296},
    file   = {Full Text PDF:files/42/Aranguri2025.pdf:application/pdf}
}

@article{local2024nodoi,
    author = {Suwarni, Evi},
    title  = {Local Case Study},
    year   = {2024},
    issn   = {2407-4357}
}
""",
        encoding="utf-8",
    )

    entries = parse_bibtex(bib)
    assert len(entries) == 2
    assert entries["aranguri2025literacy"].doi == "10.3390/agriengineering7090296"
    assert entries["aranguri2025literacy"].file_hint == "Aranguri2025.pdf"
    assert entries["local2024nodoi"].doi is None
    assert entries["local2024nodoi"].issn == "2407-4357"


def test_parse_multiple_bibtex_files(tmp_path: Path) -> None:
    b1 = tmp_path / "a.bib"
    b2 = tmp_path / "b.bib"
    b1.write_text("@article{k1, title={One}, year={2024}}\n", encoding="utf-8")
    b2.write_text("@article{k2, title={Two}, year={2025}}\n", encoding="utf-8")
    merged = parse_bibtex_files([b1, b2])
    assert set(merged.keys()) == {"k1", "k2"}


def test_parse_search_protocol_sections(tmp_path: Path) -> None:
    proto = tmp_path / "01-search-protocol.md"
    proto.write_text(
        """# Protocol

## 3. Master Reference Catalog
| # | CiteKey | Year | Authors | Type | Context | PDF Filename | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `core2025a` | 2025 | Doe | SLR | Global | `Core A.pdf` | [x] Note & BibTeX (Core) |
| 2 | `tier2024b` | 2024 | Roe | PKM | Local | `Tier B.pdf` | [x] Note & BibTeX (Tier-2) |

### 3B. Screened-Out
| # | Authors | Venue | PDF Filename | Reason |
| --- | --- | --- | --- | --- |
| 3 | Smith (2025) | *Journal*, DOI `10.1000/excl.1` | `Excluded.pdf` | Out of scope |

### 3C. Grey Literature
| # | Author | Source / URL | Local Filename | Role |
| --- | --- | --- | --- | --- |
| 4 | Blog (2024) | Site (`https://example.org/post`) | `post.md` | Background |
""",
        encoding="utf-8",
    )

    recs = parse_search_protocol(proto)
    assert len(recs) == 4
    assert [r.scope for r in recs] == ["verified", "verified", "excluded", "grey"]
    assert recs[0].tier == "core"
    assert recs[1].tier == "tier2"
    assert recs[2].doi == "10.1000/excl.1"
    assert recs[3].url == "https://example.org/post"


def test_parse_notes_both_yaml_and_markdown_bullets(tmp_path: Path) -> None:
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir()
    (notes_dir / "_template.md").write_text("# Template\n", encoding="utf-8")

    (notes_dir / "yaml2026note.md").write_text(
        """---
citekey: yaml2026note
title: "Obsidian Style Note"
year: 2026
doi: "10.1234/yaml.2026"
pdf: "references/Yaml Paper.pdf"
---
# Body
""",
        encoding="utf-8",
    )

    (notes_dir / "bullet2025note.md").write_text(
        """# Paper Note: `bullet2025note`

## 1. Bibliographic Metadata
- **Citation Key**: `bullet2025note`
- **Full Title**: Markdown Bullet Note
- **Year**: 2025 *(March)*
- **DOI**: `https://doi.org/10.5678/bullet.2025`
- **PDF File**: `references/Bullet Paper.pdf`
""",
        encoding="utf-8",
    )

    notes = parse_notes_dir(notes_dir)
    assert set(notes.keys()) == {"yaml2026note", "bullet2025note"}
    assert notes["yaml2026note"].filename == "Yaml Paper.pdf"
    assert notes["yaml2026note"].doi == "10.1234/yaml.2026"
    assert notes["bullet2025note"].filename == "Bullet Paper.pdf"
    assert notes["bullet2025note"].year == 2025
