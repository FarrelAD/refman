# Contributing to `refman`

Contributions, bug reports, and feature ideas are welcome!

## Development Setup

1. Install [`uv`](https://docs.astral.sh/uv/) (the repo pins Python `3.14` via `.python-version` and supports `>=3.12`).
2. Clone the repository and sync dev dependencies:
   ```bash
   git clone https://github.com/reftools/refman
   cd refman
   uv sync --dev
   ```
3. (Optional) Install `pre-commit` hooks to run checks automatically before each commit:
   ```bash
   uv run pre-commit install
   ```
4. Run linting, formatting, type checks, tests (with coverage), and security audit before opening a pull request:
   ```bash
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src tests scripts
   uv run pytest -v
   uv run pip-audit
   ```

## Guidelines

- Keep all automated tests offline and deterministic (mock HTTP calls with `respx`).
- Never add paywall-bypassing, authentication-circumvention, or anti-bot-evasion logic.
- Follow standard Python typing and `ruff` formatting rules.
