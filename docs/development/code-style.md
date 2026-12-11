# Code Style

Jarvis follows PEP 8 with a few project-specific rules enforced by ruff and mypy.

## Ruff

Ruff is the single linter and formatter. Configuration lives in `pyproject.toml` under `[tool.ruff]`.

```bash
# Lint
python -m ruff check src/ tests/

# Format
python -m ruff format src/ tests/

# Both in one step
python -m ruff check --fix src/ tests/
python -m ruff format src/ tests/
```

Key settings:

| Rule | Value |
|---|---|
| Line length | 100 |
| Target version | Python 3.11 |
| Quote style | double |
| Indent | 4 spaces |
| Enabled rule sets | E, W, F, I, N, UP, B, SIM, RUF |
| Ignored | E501 (line length handled by formatter) |

## Mypy

Mypy runs in semi-strict mode on `src/`:

```bash
python -m mypy src/
```

- `disallow_untyped_defs = true` — every public function must have full type annotations.
- `ignore_missing_imports = true` — third-party packages without type stubs are allowed.
- `warn_return_any = false` — relaxed for stdlib calls that return `Any`.

## Naming Conventions

- Modules: `snake_case` (e.g. `intent_parser.py`)
- Classes: `PascalCase` (e.g. `PiperTTSEngine`)
- Functions / variables: `snake_case`
- Constants: `SCREAMING_SNAKE_CASE`
- Abstract base classes: suffix with `ABC` or `Base` is not required; use the `abc.ABC` metaclass instead.

## Import Order

Enforced by ruff's `I` rule (isort):

1. Standard library
2. Third-party packages
3. First-party (`jarvis.*`)

Separate groups with a single blank line. No wildcard imports.

## Docstrings

All public classes and functions must have a one-line docstring. Use the reST format:

```python
class PiperTTSEngine(TTSEngine):
    """Piper-backed TTS engine with sentence-level streaming."""

    def synthesize(self, text: str) -> bytes:
        """Synthesize `text` and return the full PCM byte stream.

        Args:
            text: Plain-text input to speak.

        Returns:
            PCM audio bytes at the engine's output sample rate.
        """
```

## Comments

- Explain *why*, not *what*.
- Use `# noqa: <CODE>` only when a specific ruff rule produces a false positive; add a brief justification on the line.
- Use `# FIXME: <issue-url>` for known TODOs that are tracked in the issue tracker.

## No New Dependencies

Adding a runtime dependency requires:

1. Confirming the license is MIT, Apache-2.0, BSD, or MPL-2.0.
2. Updating `pyproject.toml` with the exact pinned version.
3. Noting the addition in the PR description.
