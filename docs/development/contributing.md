# Contribution Guide

Thank you for considering a contribution to Jarvis!

## Development Environment

```bash
# Clone
git clone https://github.com/your-org/jarvis.git
cd jarvis

# Virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
.venv/Scripts/activate           # Windows (Git Bash)

# Install dev extras
pip install -e ".[voice,llm,dev]"

# Download models (one-time)
python scripts/download_models.py --preset standard
```

## Pre-commit Hooks

The repo ships a `.pre-commit-config.yaml`. Install the hooks once:

```bash
pre-commit install
```

On every `git commit` the hooks run ruff (lint + format), mypy, and the unit test suite. Fix any failures before the commit completes.

## Branching Model

```
main          ← release branch, protected
  ├── feature/<milestone>-<module>   ← feature branches (e.g. feature/m1-parser)
  └── fix/<issue-number>-<slug>     ← hotfix branches
```

Open a pull request against `main`. CI must be green before merge.

## CI Pipeline

GitHub Actions (`.github/workflows/ci.yml`):

1. **Lint** — `ruff check src/ tests/`
2. **Format check** — `ruff format --check src/ tests/`
3. **Type check** — `mypy src/`
4. **Unit tests** — `pytest tests/unit/ -q`
5. **Docs build** — `mkdocs build --strict`

All five must pass on every PR.

## Code Style

- Python 3.11+, PEP 8 via ruff (line length 100, double quotes).
- Type hints on all public functions (`disallow_untyped_defs = true` in mypy).
- No new dependencies without updating `pyproject.toml` and confirming the license is MIT / Apache-2.0 / BSD / MPL-2.0.

## Running the Test Suite Locally

```bash
# All unit tests
python -m pytest tests/unit/ -q

# Individual module
python tests/unit/test_config.py
python tests/unit/test_tts.py
python tests/unit/test_db.py

# With coverage
python -m pytest tests/unit/ --cov=src/jarvis --cov-report=term-missing
```

## Reporting Bugs

Open an issue on GitHub with:

- OS and Python version
- `pip list` output
- Minimal reproduction steps
- Full traceback (if any)

## Security

If you discover a security vulnerability, **do not** open a public issue. Email the maintainers directly or use the repository's private security advisory.
