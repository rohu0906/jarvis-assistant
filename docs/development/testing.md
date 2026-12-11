# Testing

Jarvis uses **pytest** for all tests. The test suite is split into unit and integration tests.

## Running Tests

```bash
# All unit tests
python -m pytest tests/unit/ -q

# Individual test file (no pytest needed, plain unittest-style)
python tests/unit/test_config.py
python tests/unit/test_tts.py
python tests/unit/test_db.py

# With coverage report
python -m pytest tests/unit/ --cov=src/jarvis --cov-report=term-missing
```

## Test Layout

```
tests/
├── __init__.py
├── unit/
│   ├── __init__.py
│   ├── test_config.py    # 15 tests — config load/save/validate/debounce
│   ├── test_db.py        # 5 tests  — schema, repository CRUD, audit log
│   ├── test_tts.py       # 17 tests — TTS engine (mocked Piper)
│   └── test_parser.py    # (planned — Milestone 1)
└── integration/
    └── (planned — end-to-end voice pipeline tests)
```

## Conventions

- **No real models in unit tests.** TTS tests mock the Piper backend; parser tests will mock the LLM fallback. All unit tests must run in under 5 s total with no network access and no model files.
- **In-memory DB.** Database tests use `sqlite3.connect(":memory:")` — no temporary files.
- **Temporary config files.** Config tests write to a `tmp_path` fixture; never to `~/.jarvis/`.
- **Deterministic.** No random seeds, no time-dependent assertions (use `freezegun` or mock `datetime` where needed).
- **Naming.** Test files: `test_<module>.py`. Test classes: `Test<Feature>`. Test methods: `test_<behaviour>`.

## CI

On every push to a branch targeting `main`, GitHub Actions runs:

1. `ruff check src/ tests/`
2. `ruff format --check src/ tests/`
3. `mypy src/`
4. `pytest tests/unit/ -q`
5. `mkdocs build --strict`

All five steps must pass before a PR can be merged.
