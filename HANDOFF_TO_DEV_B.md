# Jarvis — Handoff to Developer B (Milestone 1: Voice Pipeline)

Prepared by Developer A (Claude desktop agent). Database layer is complete and CI is green.

---

## Project Status (as of 2026-12-03)

**Branch:** `develop`  
**CI Status:** ✅ Green — both jobs pass:
- **Lint & Type Check** — `ruff check src/ tests/` passes; `ruff format --check src/ tests/` passes
- **Unit Tests** — `python tests/unit/test_db.py` passes all 5 tests

**Last commit:** `fix: ruff autofix import order and formatting`

---

## What Dev A Built (Database Layer — Complete)

### Files delivered
| File | Purpose |
|------|---------|
| `src/jarvis/db/schema.py` | SQLite schema with 6 tables, WAL mode, foreign keys, indexes |
| `src/jarvis/db/repositories.py` | 4 frozen-dataclass repositories with full CRUD |
| `src/jarvis/db/__init__.py` | Module exports (`DB_PATH`, `init_db`, all repositories) |
| `tests/unit/test_db.py` | In-memory unit test runner (no pytest required) |
| `.github/workflows/ci.yml` | GitHub Actions: lint (ruff) + unit tests on Windows, Python 3.11 |
| `LICENSE` | Apache-2.0 |

### Database schema (6 tables)
1. `schema_version` — version tracking
2. `commands` — commands executed by Jarvis (session, transcript, intent, entities, handler, result, success, duration)
3. `audit_log` — security audit (command ref, action, detail, risk level, blocked)
4. `conversation_history` — session context (session_id, role, content, token count)
5. `plugin_state` — per-plugin key-value store (plugin_name, key, value)
6. `model_registry` — model metadata (type, name, path, sha256, size, active flag)

### Repository pattern
- **CommandRepository** — insert, get_by_id, recent, all_by_intent
- **ConversationRepository** — append, get_context, get_turn_count
- **PluginRepository** — set, get, list_state
- **AuditRepository** — log, get_by_command

All repositories use frozen dataclasses for typed records. All data stays local (SQLite file at `~/.jarvis/jarvis.db`); **no network calls**.

### Key constraints
- Python 3.11+
- Cross-platform: Windows/macOS/Linux
- SQLite with WAL journaling
- Zero network calls (strict requirement)
- PEP8 + ruff linting (import sorting via isort, trailing newlines)
- Apache-2.0 license

---

## Developer B — Milestone 1: Voice Pipeline

**Your assigned modules (per implementation plan):**
1. TTS integration (Piper)
2. Intent parser + entity extraction
3. Execution engine (app launch, file search, system control)
4. GUI overlay + settings panel
5. System tray (pystray)
6. Install scripts (Windows/macOS/Linux)
7. Model registry + active model switching
8. CHANGELOG, README, CONTRIBUTING.md

**Database layer is ready for you.** The repositories expose typed CRUD methods — use them to persist commands, audit logs, conversation context, plugin state, and model registry entries.

---

## How to Work with This Codebase

### Local development
```bash
cd /path/to/jarvis

# Run lint
python -m ruff check src/ tests/

# Run format check
python -m ruff format --check src/ tests/

# Run unit tests
python tests/unit/test_db.py
```

### Committing
- Run `ruff check --fix src/ tests/` before committing
- Run `ruff format src/ tests/` before committing
- Both must pass clean before pushing to `develop`

### CI/CD
GitHub Actions runs on every push to `develop`:
- **Lint & Type Check** — ruff check + ruff format --check
- **Unit Tests** — `python tests/unit/test_db.py`

If CI fails, fix locally first, then push again.

---

## Folder Structure
```
jarvis/
├── .github/workflows/ci.yml
├── LICENSE
├── docs/                 # Documentation suite (PRD, schema, plan, etc.)
├── src/jarvis/
│   ├── __init__.py
│   ├── db/
│   │   ├── __init__.py
│   │   ├── schema.py
│   │   └── repositories.py
│   └── ...
└── tests/unit/test_db.py
```

---

## Documents Dev B Should Read

| # | Document | Relevance to Voice Pipeline |
|---|----------|----------------------------|
| 01 | Product Requirements Document (PRD) | Core goals, personas, functional/non-functional requirements |
| 02 | Application Flow Diagram & Description | Architecture, voice command lifecycle, state machine |
| 03 | Technology Stack Recommendation | TTS/TTS/LLM/GUI/DB library choices |
| 04 | Frontend Development Guidelines | Design tokens, components, WCAG 2.1 AA |
| 05 | Backend Database & API Schema | SQLite schema, repository pattern (already implemented) |
| 06 | Implementation & Milestone Plan | 17-week plan, dev split, CI/CD, branching strategy |
| 07 | Getting Started Guide | Setup instructions for new contributors |
| 08 | Claude Desktop Setup Prompts | Prompts for working with Claude on this project |

---

## Immediate Next Steps for Dev B

1. Pull the latest `develop` branch: `git pull origin develop`
2. Review `docs/02_Application_Flow_Diagram_&_Description.md` for the voice command lifecycle
3. Review `docs/03_Technology_Stack_Recommendation.md` for TTS/intent-parser library choices
4. Start implementing TTS integration (Piper) — the database layer is ready to persist command results
5. When adding new code, run `ruff check --fix` and `ruff format` before committing

---

## Contact

Developer A has completed the database layer. All questions about the schema, repositories, or CI/CD can be directed to Dev A. The `develop` branch is stable and ready for Milestone 1 work.

---

*Prepared by Developer A via Claude Desktop. Info received and confirmed.*