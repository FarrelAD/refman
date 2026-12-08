# Contributing to `refman`

Contributions, bug reports, and feature ideas are welcome!

## Development Setup

1. Install [`uv`](https://docs.astral.sh/uv/).
2. Clone the repository and sync dev dependencies:
   ```bash
   git clone https://github.com/FarrelAD/refman
   cd refman
   uv sync --dev
   ```
3. Run linting and tests before opening a pull request:
   ```bash
   uv run ruff check .
   uv run pytest -v
   ```

## Guidelines

- Keep all automated tests offline and deterministic (mock HTTP calls with `respx`).
- Never add paywall-bypassing, authentication-circumvention, or anti-bot-evasion logic.
- Follow standard Python typing and `ruff` formatting rules.
