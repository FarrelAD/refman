# `refman` Demo Workspace

A small, public-safe example repository (*Local-First Collaborative Apps*, matching [`refgraph`'s demo](https://github.com/FarrelAD/refgraph/tree/main/examples/demo)) showing how `refman` keeps raw PDFs out of Git while pinning metadata and download sources in `references.lock.json`.

> No PDFs are committed in this folder (`examples/demo/references/*.pdf` is git-ignored).

## What This Demo Shows

- **`refman.toml`** — declares `references.bib`, `research/notes/`, and `references.lock.json`.
- **Both reading-note formats**:
  - Obsidian YAML frontmatter (`kleppmann2019localfirst.md`, `kim2025edgecache.md`)
  - Markdown bullet metadata (`shapiro2011crdt.md`, `litt2020cambria.md`)
- **Multiple source types** (`direct`, `doi`, `manual`).
- **Drift detection**: `bhat2024conflictui` is intentionally in `references.bib` without a reading note yet, so `refman status` flags it.

## Try It

From the root of this repository:

```bash
# 1. Inspect workspace status and BibTeX/notes drift
refman status --root examples/demo

# 2. Preview what `refman install` would fetch (no downloads)
refman install --root examples/demo --dry-run

# 3. Re-generate references.lock.json after editing references.bib or notes
refman lock --root examples/demo
```
