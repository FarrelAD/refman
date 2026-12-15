# `refman` Demo Workspace

A small, public-safe example repository (*Local-First Software & CRDTs*, matching [`refgraph`'s demo](https://github.com/LostDocument/refgraph/tree/main/examples/demo)) using **100% real, Crossref-verified Open Access papers**.

> No PDFs are committed in this folder (`examples/demo/references/*.pdf` is git-ignored). Run `refman install --root examples/demo` to download them legally from Open Access repositories (Unpaywall / arXiv / HAL / INESC TEC / Ink & Switch).

## What This Demo Shows

- **`refman.toml`** — declares `references.bib`, `research/notes/`, and `references.lock.json`.
- **Both reading-note formats**:
  - Obsidian YAML frontmatter (`kleppmann2019localfirst.md`, `almeida2024approaches.md`)
  - Markdown bullet metadata (`shapiro2011crdt.md`, `almeida2015delta.md`)
- **Real Open Access URLs** resolved into `references.lock.json` (`oa` via Unpaywall and `direct` URL).
- **Drift detection**: `gentle2025egwalker` is intentionally in `references.bib` without a reading note yet, so `refman status` flags it.

## Try It

From the root of this repository:

```bash
# 1. Inspect workspace status and BibTeX/notes drift
refman status --root examples/demo

# 2. Preview what `refman install` would fetch (no downloads)
refman install --root examples/demo --dry-run

# 3. Restore all 5 real Open Access PDFs locally
refman install --root examples/demo
```
