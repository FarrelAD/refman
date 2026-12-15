# `refman`

<img src="assets/refman-mascot.png" alt="Refman mascot: a friendly snake holding a research paper" width="220">

[![CI](https://github.com/LostDocument/refman/actions/workflows/ci.yml/badge.svg)](https://github.com/LostDocument/refman/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LostDocument/refman)](https://github.com/LostDocument/refman/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **`npm install` / `uv sync` for academic PDFs** — keep your thesis or research Git repository lightweight while making your offline reference library 100% reproducible across machines.

Academic repositories often accumulate hundreds of megabytes of PDF papers. Tracking raw PDFs in Git bloats clones and risks copyright issues, while git-ignoring them means losing your offline library whenever you switch computers.

**`refman`** solves this using a software package-manager workflow:
- **`refman.toml`** declares where your BibTeX file(s), optional reading notes, and PDF folder live.
- **`references.lock.json`** (tracked in Git) pins each paper's `citekey`, `filename`, `sha256` hash, `doi`, and resolved download URLs.
- **`refman install`** restores missing PDFs on any new machine via legal Open Access APIs (**Unpaywall**, **OpenAlex**, **Europe PMC**, and OJS `citation_pdf_url` metadata), an optional **private mirror** (`rclone` or a local synced OneDrive/Google Drive folder) for paywalled articles, or a clean manual download checklist.

---

## How It Works & Preview

```mermaid
flowchart LR
    A["references.bib + notes/*.md"] --> B["refman lock --resolve"]
    B --> C["references.lock.json (Git)"]
    C --> D["refman install (New Machine)"]
    D --> E["Legal OA APIs / Private Mirror"]
    E --> F["references/*.pdf (git-ignored)"]
```

Generated from the included generic demo workspace ([`examples/demo/`](examples/demo/)):

![refman status and install --dry-run terminal output on examples/demo](assets/screenshots/refman-status.png)

<details>
<summary>Copy-pasteable terminal output (<code>examples/demo</code>)</summary>

```text
$ refman status --root examples/demo
                   Reference Workspace Status
┌─────────────────────────┬──────────┬────────┬─────────┬──────┐
│ CiteKey                 │ Scope    │ Source │ Status  │ Size │
├─────────────────────────┼──────────┼────────┼─────────┼──────┤
│ almeida2015delta        │ verified │ oa     │ MISSING │    - │
│ almeida2024approaches   │ verified │ oa     │ MISSING │    - │
│ kleppmann2019localfirst │ verified │ direct │ MISSING │    - │
│ shapiro2011crdt         │ verified │ oa     │ MISSING │    - │
│ gentle2025egwalker      │ verified │ oa     │ MISSING │    - │
└─────────────────────────┴──────────┴────────┴─────────┴──────┘
Summary: 0 installed, 0 modified, 5 missing.
BibTeX entries missing a reading note (1): gentle2025egwalker

$ refman install --root examples/demo --dry-run
WOULD FETCH almeida2015delta <- https://repositorio.inesctec.pt/server/api/core/bitstreams/7e87bf63-1250-409c-a416-7a29f70718ea/content
WOULD FETCH almeida2024approaches <- https://arxiv.org/pdf/2310.18220
WOULD FETCH kleppmann2019localfirst <- https://www.inkandswitch.com/local-first/static/local-first.pdf
WOULD FETCH shapiro2011crdt <- https://hal.inria.fr/hal-00932836/file/CRDTs_SSS-2011.pdf
WOULD FETCH gentle2025egwalker <- https://dl.acm.org/doi/pdf/10.1145/3689031.3696076?download=true
```

</details>

---

## Features

- **BibTeX-First, Zero-Boilerplate**: Works out of the box with a single `references.bib` (supports multiple `.bib` files, Zotero/JabRef `file = {...}` fields, and configurable filename templates).
- **Optional Notes & Catalog Integration**: Automatically discovers papers and detects bibliography drift across Markdown reading notes (both Obsidian YAML frontmatter and `- **Key**: Value` metadata) and Markdown reference catalogs.
- **Legal Open Access Resolution**: Queries Unpaywall, OpenAlex, Europe PMC, and OJS HTML `citation_pdf_url` metadata, validating `%PDF-` magic bytes so HTML paywall or challenge pages are never saved as corrupted PDFs.
- **Optional Private Mirror (`push` / `install`)**: Content-addressed (`blobs/<sha256>.pdf`) backup and restore via any local synced cloud folder (OneDrive, Google Drive Desktop, NAS) or any [`rclone`](https://rclone.org/) remote (Google Drive, OneDrive, Cloudflare R2, S3, WebDAV).
- **Workspace Health (`refman status`)**: Detects missing PDFs, hash mismatches, untracked local files, and drift between BibTeX entries and reading notes.

---

## Installation

### Standalone Binary (No Python, `uv`, or `git` required)

Prebuilt standalone executables are published on [GitHub Releases](https://github.com/LostDocument/refman/releases) for Windows (`x86_64`), macOS (`arm64` & `x86_64`), and Linux (`x86_64`), verified against `SHA256SUMS.txt`.

**Windows (PowerShell):**

```powershell
irm https://github.com/LostDocument/refman/releases/latest/download/install.ps1 | iex
```

**macOS & Linux:**

```bash
curl -LsSf https://github.com/LostDocument/refman/releases/latest/download/install.sh | sh
```

You can also download the `.zip` / `.tar.gz` archive directly from [GitHub Releases](https://github.com/LostDocument/refman/releases) and place `refman` (`refman.exe`) on your `PATH`.

> **Note:** Standalone binaries are currently unsigned. On Windows SmartScreen, choose *More info -> Run anyway*; on macOS Gatekeeper, run `xattr -d com.apple.quarantine "$(which refman)"` if prompted.

### Python / Developer Install (`uv` or `pip`)

```bash
# Install globally with uv (latest release tag or main branch)
uv tool install git+https://github.com/LostDocument/refman@v0.2.0
uv tool install git+https://github.com/LostDocument/refman

# Or run without installing (uvx)
uvx --from git+https://github.com/LostDocument/refman refman --help

# Or install with pip
pip install git+https://github.com/LostDocument/refman
```

---

## Quickstart

```bash
# 1. Initialize refman.toml in your thesis or research repository
refman init

# 2. Generate references.lock.json and resolve legal Open Access PDF URLs
refman lock --resolve

# 3. Check workspace status (installed / modified / missing / drift warnings)
refman status

# 4. On a fresh clone on another computer, restore all verified PDFs
refman install

# Or try it immediately on the bundled demo workspace (no downloads)
refman status --root examples/demo
refman install --root examples/demo --dry-run
```

---

## Configuration (`refman.toml`)

`refman init` scaffolds a `refman.toml` tailored to your repository (or you can create it manually):

```toml
[project]
references_dir = "references"
lockfile = "references.lock.json"
filename_template = "{citekey}.pdf"

[sources]
bibtex = ["references.bib"]
# Optional: Markdown search protocol / reference catalog table
# catalog = "research/01-search-protocol.md"
# Optional: Reading notes directory (supports YAML frontmatter or `- **Key**: Value`)
# notes_dir = "research/notes"
```

If `refman.toml` is omitted, `refman` automatically detects common layouts (`references.bib`, `document/references.bib`, `bibliography.bib`, `references/`, `papers/`).

---

## Optional Private Mirror (Paywalled & Non-DOI PDFs)

For paywalled papers (e.g., Elsevier, Springer, IEEE, Wiley) or local non-DOI PDFs, create a **git-ignored** `.refman.local.toml` at your repository root (or set `REFMAN_MIRROR` / `REFMAN_EMAIL` environment variables):

```toml
email = "you@example.com"

# Option A: Local synced cloud folder (OneDrive / Google Drive Desktop / NAS)
mirror = "C:/Users/You/OneDrive/Thesis-References"

# Option B: Any rclone remote (Google Drive, OneDrive, S3, Cloudflare R2, WebDAV)
# mirror = "gdrive:Thesis-References"
```

Back up your local PDFs to your private mirror:

```bash
# Upload only papers that have no OA/direct URL (saves cloud storage)
refman push --only-paywalled

# Or upload all verified papers for exact SHA-256 restoration
refman push
```

Then on any new machine with `.refman.local.toml` or `REFMAN_MIRROR` configured:

```bash
refman install
```

---

## Manual Direct URL Override

For papers without a DOI (e.g., local proceedings or open web PDFs):

```bash
refman set-url mycitekey2026 "https://example.org/path/to/paper.pdf"
```

---

## Commands Reference

| Command | Description |
| --- | --- |
| `refman init [--force]` | Detect workspace layout and generate `refman.toml` |
| `refman lock [--resolve] [--all]` | Hash local PDFs, resolve optional OA URLs, and write `references.lock.json` |
| `refman install [--all] [--only KEY] [--mirror TARGET] [--dry-run]` | Restore missing files into `references_dir` |
| `refman status [--all]` | Show install status, hash verification, untracked files, and BibTeX/notes drift |
| `refman push [--only-paywalled] [--all] [--mirror TARGET]` | Back up local PDFs to your private mirror |
| `refman set-url <citekey> <url>` | Pin a manual `direct_url` in `references.lock.json` |

---

## Academic Integrity & Compliance

`refman` **only** downloads from legal Open Access endpoints (Unpaywall, OpenAlex, Europe PMC, and publisher-provided `citation_pdf_url` metadata) or your own private mirror. It never bypasses paywalls, authentication walls, or anti-bot/CAPTCHA challenges.

---

## Companion Tool

Looking to visualize how your collected papers connect to research gaps, questions, and objectives? Check out **[`refgraph`](https://github.com/LostDocument/refgraph)** — it automatically inherits `refman.toml`, `references.lock.json`, and your reading notes to generate an interactive offline alignment graph, paper similarity network, and orphan-reference dashboard.

---

## Development

```bash
git clone https://github.com/LostDocument/refman
cd refman
uv sync --dev
uv run ruff check .
uv run pytest -v
```

---

## License

MIT License — see [LICENSE](LICENSE).
