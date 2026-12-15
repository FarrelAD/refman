# Changelog

All notable changes to `refman` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-12-15

### Fixed
- **Publisher WAF `HTTP 403` on OA PDFs**: Send standard browser headers (`BROWSER_HEADERS`) for publisher landing pages (`resolve_ojs_meta`) and PDF downloads (`download_file`), while preserving the polite `refman/<version> (mailto:...)` `User-Agent` for scholarly metadata APIs (Unpaywall, OpenAlex, Europe PMC).
- **Multi-Candidate OA Fallback**: Added `resolve_oa_pdf_candidates` and updated `refman install` to try all deduplicated OA URLs across `unpaywall`, `openalex`, `europepmc`, and `ojs_meta` when an upstream URL fails.

## [0.2.0] - 2026-12-08

### Added
- **Standalone Python-Free Binaries**: Automated PyInstaller `--onefile` release builds for Windows (`x86_64`), Linux (`x86_64`), macOS Apple Silicon (`arm64`), and macOS Intel (`x86_64`), with end-to-end binary smoke testing and `SHA256SUMS.txt` verification.
- **One-Line Installers**: Added `scripts/install.ps1` (Windows PowerShell) and `scripts/install.sh` (macOS & Linux) attached to GitHub Releases for zero-prerequisite installation.
- **Module Entrypoint & PEP 561 Marker**: Added `src/refman/__main__.py` (`python -m refman`) and `src/refman/py.typed`.
- **Code Quality Toolchain**: Added strict `mypy` type checking, expanded `ruff` lint rules (`SIM`, `PT`, `RUF`, `S`) and format enforcement, `pytest-cov` branch/statement coverage reporting (70% minimum), `pip-audit` dependency vulnerability scanning in CI, and `.pre-commit-config.yaml` hooks.

## [0.1.0] - 2026-12-08

### Added
- **CLI Commands**: `refman init`, `refman lock`, `refman install`, `refman status`, `refman push`, and `refman set-url`.
- **Workspace Configuration**: `refman.toml` manifest with zero-config auto-detection for common thesis/research repository layouts (`references.bib`, `document/references.bib`, `references/`, `papers/`).
- **BibTeX-First Locking**: Multi-BibTeX support, Zotero/JabRef `file = {...}` filename extraction, and configurable `filename_template` (`{citekey}.pdf`).
- **Optional Reading Notes & Catalog Integration**: Parses both Obsidian-style YAML frontmatter (`---`) and Markdown bullet metadata (`- **Key**: Value`), with bidirectional BibTeX/notes drift warnings in `refman status`.
- **Legal Open Access Resolution**: Queries Unpaywall, OpenAlex, Europe PMC, and OJS `<meta name="citation_pdf_url">` with atomic downloads and `%PDF-` magic-byte validation.
- **Optional Private Mirror**: Content-addressed (`blobs/<sha256>.pdf`) backup and restore via local synced folders (OneDrive / Google Drive Desktop / NAS) or any `rclone` remote.
- **CI & Automated Releases**: GitHub Actions workflows for `ruff` + `pytest` across Ubuntu/Windows (Python 3.11–3.13) and automated tag-triggered wheel/sdist releases.
