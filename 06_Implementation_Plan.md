# Implementation & Milestone Plan
## Jarvis — Two-Developer Collaborative Workflow

**Version:** 1.1.0  
**Date:** 2026-11-30  
**Dev A Path:** `H:\jarvis`  
**Dev B Path:** `L:\Important\Projects\jarvis`

---

## 1. Repository Setup

### 1.1 Initial Structure

```
jarvis-assistant/
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                  # lint, type-check, test on every PR
│   │   ├── release.yml             # build cross-platform binaries on tag push
│   │   └── docs.yml                # deploy MkDocs to GitHub Pages on main push
│   ├── ISSUE_TEMPLATE/
│   │   ├── bug_report.md
│   │   └── feature_request.md
│   └── pull_request_template.md
├── docs/                           # Project documentation (numbered specs + MkDocs source)
│   ├── 01_PRD.md
│   ├── 02_App_Flow.md
│   ├── 03_Tech_Stack.md
│   ├── 04_Frontend_Guidelines.md
│   ├── 05_Backend_Schema.md
│   ├── 06_Implementation_Plan.md
│   ├── 07_Getting_Started_Guide.md
│   ├── 08_Claude_Desktop_Setup_Prompts.md
│   └── plugin-guide.md
├── src/
│   ├── jarvis/
│   │   ├── __init__.py
│   │   ├── main.py                 # entry point
│   │   ├── core/
│   │   │   ├── engine.py           # orchestrates all modules
│   │   │   ├── config.py           # YAML config loader (Dev B)
│   │   │   └── session.py          # session lifecycle management
│   │   ├── stt/
│   │   ├── tts/
│   │   ├── wake_word/
│   │   ├── parser/
│   │   ├── execution/
│   │   ├── llm/
│   │   ├── security/
│   │   ├── db/
│   │   ├── ui/
│   │   └── plugins/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── assets/
│   ├── fonts/
│   ├── icons/
│   └── sounds/
├── models/                         # Local model files (gitignored) — .gguf, .onnx
├── scripts/
│   ├── install.ps1                 # Windows setup (primary)
│   ├── install.sh                  # macOS / Linux setup
│   └── download_models.py          # one-time model downloader
├── .pre-commit-config.yaml
├── pyproject.toml                  # includes [tool.ruff] and [tool.mypy] config inline
├── README.md
├── CONTRIBUTING.md
├── CHANGELOG.md
└── LICENSE                         # Apache-2.0
```

### 1.2 Initialize Repository

```bash
# Developer A runs this once:
git init jarvis-assistant
cd jarvis-assistant
git checkout -b main

# Create .gitignore
cat > .gitignore << 'EOF'
__pycache__/
*.py[cod]
*.egg-info/
dist/
build/
.venv/
*.gguf           # LLM model files — too large for git; use Git LFS or external download
*.onnx           # TTS/STT models
~/.jarvis/       # user data dir never belongs in the repo
.env
*.log
EOF

# Initial commit
git add .
git commit -m "chore: initial repository scaffold"
git remote add origin git@github.com:<org>/jarvis-assistant.git
git push -u origin main
```

---

## 2. Branching Strategy

```
main                  ← stable, protected; only PR merges; tagged releases go here
  └── develop         ← integration branch; PRs merge here first
        ├── feature/wake-word-detection
        ├── feature/stt-faster-whisper
        ├── feature/tts-piper
        ├── feature/intent-parser
        ├── feature/execution-engine
        ├── feature/llm-integration
        ├── feature/gui-overlay
        ├── feature/settings-panel
        ├── feature/plugin-system
        └── bugfix/audio-capture-latency
```

### Rules

| Rule | Detail |
|---|---|
| Branch naming | `feature/<short-description>`, `bugfix/<short-description>`, `chore/<short-description>`, `docs/<short-description>` |
| PR target | Always open PRs against `develop`, never `main` |
| `main` merges | Only from `develop` via a release PR, tagged `v1.x.x` |
| Force-push | Never allowed on `main` or `develop` |
| Stale branches | Delete after merge; no branch older than 14 days without activity |
| Commit messages | Follow Conventional Commits: `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:` |

---

## 3. Pull Request Template

Save to `.github/pull_request_template.md`:

```markdown
## Summary
<!-- What does this PR do? (1–3 sentences) -->

## Type of Change
- [ ] feat: New feature
- [ ] fix: Bug fix
- [ ] chore: Dependency / config update
- [ ] docs: Documentation only
- [ ] refactor: Code restructure (no behaviour change)
- [ ] test: Tests only

## Testing
- [ ] Unit tests added / updated
- [ ] Integration tests pass locally (`pytest tests/`)
- [ ] Manual smoke test completed (describe below)

**Manual test description:**
<!-- e.g. "Ran on macOS 14, said 'Hey Jarvis open Finder', confirmed it opened" -->

## Checklist
- [ ] `ruff check src/ tests/` passes (0 errors)
- [ ] `mypy src/` passes (0 errors)
- [ ] All existing tests pass (`pytest --cov=src`)
- [ ] CHANGELOG.md updated (if user-facing change)
- [ ] Docstrings added for public functions/classes
- [ ] No credentials, API keys, or model files committed
- [ ] PR is < 400 lines changed (split larger work into smaller PRs)

## Screenshots / Recordings
<!-- For UI changes: attach a screen recording or screenshots -->

## Related Issues
<!-- Closes #<issue number> -->
```

---

## 4. CI/CD with GitHub Actions

### 4.1 Continuous Integration (`ci.yml`)

```yaml
# .github/workflows/ci.yml
name: CI

on:
  pull_request:
    branches: [develop, main]
  push:
    branches: [develop]

jobs:
  lint:
    name: Lint & Type Check
    runs-on: windows-latest   # Dev A and Dev B both work on Windows
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install ruff mypy
      - run: ruff check src/ tests/
      - run: ruff format --check src/ tests/

  test:
    name: Unit Tests
    runs-on: windows-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install -e ".[dev]"
      - run: pytest tests/ -q
```

### 4.2 Release Build (`release.yml`)

```yaml
# .github/workflows/release.yml
name: Release

on:
  push:
    tags:
      - "v*.*.*"

jobs:
  build:
    name: Build ${{ matrix.os }}
    runs-on: ${{ matrix.os }}
    strategy:
      matrix:
        include:
          - os: windows-latest
            artifact: jarvis-windows-x64.exe
          - os: macos-latest
            artifact: jarvis-macos-arm64
          - os: ubuntu-latest
            artifact: jarvis-linux-x64
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install pyinstaller==6.9.0 -e .
      - run: pyinstaller --onefile --name jarvis src/jarvis/main.py
      - name: Rename artifact
        run: mv dist/jarvis* dist/${{ matrix.artifact }}
      - uses: actions/upload-artifact@v4
        with:
          name: ${{ matrix.artifact }}
          path: dist/${{ matrix.artifact }}

  release:
    name: Create GitHub Release
    needs: build
    runs-on: ubuntu-latest
    permissions:
      contents: write
    steps:
      - uses: actions/checkout@v4
      - uses: actions/download-artifact@v4
        with:
          path: dist/
      - uses: softprops/action-gh-release@v2
        with:
          files: dist/**/*
          generate_release_notes: true
```

### 4.3 Documentation Deploy (`docs.yml`)

```yaml
# .github/workflows/docs.yml
name: Deploy Docs

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install mkdocs-material==9.5.31
      - run: mkdocs gh-deploy --force
```

---

## 5. Pre-Commit Hooks

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.5.4
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: check-yaml
      - id: check-json
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-merge-conflict
      - id: detect-private-key       # prevent accidental credential commits

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.11.0
    hooks:
      - id: mypy
        args: [--ignore-missing-imports]
```

```bash
# Each developer runs once after cloning:
pre-commit install
```

---

## 6. Developer Responsibility Split

| Module | Developer A | Developer B |
|---|---|---|
| Project scaffold, CI/CD, repo setup | ✅ Primary | 🔍 Review |
| STT integration (faster-whisper/Vosk) | ✅ Primary | 🔍 Review |
| Wake-word detection (OpenWakeWord) | ✅ Primary | 🔍 Review |
| Audio capture + VAD pipeline | ✅ Primary | 🔍 Review |
| TTS integration (Piper) | 🔍 Review | ✅ Primary |
| Intent parser + entity extraction | 🔍 Review | ✅ Primary |
| Execution engine (app launch, file search, system ctrl) | 🔍 Review | ✅ Primary |
| Security sandbox | ✅ Primary | 🔍 Review |
| Local LLM integration (llama-cpp-python) | ✅ Primary | 🔍 Review |
| GUI overlay (Dear PyGui) | 🔍 Review | ✅ Primary |
| Settings panel | 🔍 Review | ✅ Primary |
| System tray (pystray) | 🔍 Review | ✅ Primary |
| SQLite data layer | ✅ Primary | 🔍 Review |
| Plugin system + base class | ✅ Primary | 🔍 Review |
| Install scripts (Windows/macOS/Linux) | 🔍 Review | ✅ Primary |
| Tests (unit + integration) | Shared 50/50 | Shared 50/50 |
| Documentation (MkDocs) | Shared 50/50 | Shared 50/50 |

> **Convention:** "Primary" writes the code; "Review" must approve the PR before merge. For shared tasks, rotate PR authorship weekly.

---

## 7. Milestone Timeline

Assumes two part-time developers, ~20 hours/week combined. Timeline is relative to project start (Week 0).

### Milestone 0 — Foundation (Weeks 1–2)

| Task | Owner | Deliverable |
|---|---|---|
| Repository init, CI/CD scaffold, branch protection | Dev A | CI green on empty repo |
| `pyproject.toml`, `pre-commit`, `ruff`/`mypy` config | Dev A | Lint passes |
| SQLite schema + repository pattern | Dev A | Unit tests for DB layer |
| Config YAML schema + loader | Dev B | `config.yaml` round-trip tests |
| Install scripts (stub versions) | Dev B | `install.sh` and `install.ps1` exist |
| MkDocs site skeleton | Dev B | Deployed to GitHub Pages |

**Exit criteria:** CI pipeline is green; both devs can clone and run `pytest` with no errors.

---

### Milestone 1 — Voice Pipeline (Weeks 3–5)

| Task | Owner | Deliverable |
|---|---|---|
| Audio capture module (`sounddevice` + `silero-vad`) | Dev A | Records audio, detects silence correctly |
| Wake-word detection (`openwakeword`) | Dev A | "Hey Jarvis" triggers with <500 ms |
| STT integration (`faster-whisper`) | Dev A | Transcribes 5 s audio in <3 s |
| Vosk fallback STT | Dev A | Works on 2 GB RAM test machine |
| TTS integration (`piper-tts`) | Dev B | Speaks a sentence; WAV output clean |
| Model downloader script | Dev B | Downloads + verifies SHA-256 checksums |
| Unit tests for STT + TTS engines | Both | ≥80% coverage on voice modules |

**Exit criteria:** Full voice round-trip works: wake-word → STT → static response text → TTS → audio output.

---

### Milestone 2 — Command Brain (Weeks 6–8)

| Task | Owner | Deliverable |
|---|---|---|
| Intent classifier (rule-based + sentence-transformers) | Dev B | Classifies 20 sample commands correctly |
| Entity extractor (spaCy) | Dev B | Extracts app names, file queries, system targets |
| Execution engine — app launch (all 3 platforms) | Dev B | Opens apps by name on Windows + macOS + Linux |
| Execution engine — file search | Dev B | Returns results for a query |
| Execution engine — system control (volume, brightness) | Dev B | Volume up/down works on all platforms |
| Security sandbox + blocklist | Dev A | Blocked commands return safe refusal |
| Audit log writes to SQLite | Dev A | Every command logged with intent + result |
| Integration test: voice → execution | Both | End-to-end test with mock audio input |

**Exit criteria:** "Hey Jarvis, open the terminal" and "Hey Jarvis, turn the volume up" execute correctly on all three platforms.

---

### Milestone 3 — LLM Integration (Weeks 9–10)

| Task | Owner | Deliverable |
|---|---|---|
| llama-cpp-python subprocess manager | Dev A | Server starts, health check passes |
| Chat completions client (streaming) | Dev A | Streams tokens, returns full response |
| Conversation history (SQLite + context window) | Dev A | Last 10 turns included in LLM prompt |
| Sentence-streaming from LLM to TTS | Dev A | First sentence spoken while LLM generates rest |
| Model registry + active model switching | Dev B | Swapping models via config works |
| Unit tests for LLM manager | Both | Mock server tests pass |

**Exit criteria:** "Hey Jarvis, explain how recursion works" returns a coherent spoken answer in under 10 seconds on 8 GB RAM.

---

### Milestone 4 — GUI (Weeks 11–13)

| Task | Owner | Deliverable |
|---|---|---|
| System tray icon + state transitions | Dev B | All 5 states render; right-click menu works |
| Voice overlay panel | Dev B | Transcript + response displayed; auto-sizes |
| Settings panel — General + Voice tabs | Dev B | Changes persist to config.yaml |
| Settings panel — LLM + Security tabs | Dev B | Model path picker; blocklist editor works |
| HiDPI / scale-factor detection | Dev B | Crisp rendering on 4K display |
| Headless mode (`--no-gui` flag) | Dev A | TTS-only mode runs; no GUI crash |
| Accessibility review (contrast, keyboard nav) | Both | Passes wcag-contrast-checker; tab order correct |

**Exit criteria:** Full application runs with GUI on all three platforms; settings changes are reflected immediately; contrast check passes.

---

### Milestone 5 — Plugin System & Polish (Weeks 14–15)

| Task | Owner | Deliverable |
|---|---|---|
| `PluginBase` abstract class | Dev A | Interface defined, documented |
| Plugin loader (scans `~/.jarvis/plugins/`) | Dev A | Loads sample plugin at startup |
| Sample plugin: note-taking | Dev A | "Hey Jarvis, make a note: …" saves to SQLite |
| Install scripts — finalized (model download, deps) | Dev B | One-command setup on all 3 platforms |
| CONTRIBUTING.md + plugin guide | Dev B | Clear plugin authoring docs |
| Performance profiling (memory, latency) | Both | Idle RAM < 300 MB; STT < 3 s |

**Exit criteria:** A third developer can author and load a new plugin following only the docs.

---

### Milestone 6 — Release Candidate (Weeks 16–17)

| Task | Owner | Deliverable |
|---|---|---|
| Full regression test suite | Both | ≥85% code coverage |
| Cross-platform build (PyInstaller via GitHub Actions) | Dev A | Binaries available on GitHub Releases |
| Security audit — blocklist completeness | Both | Reviewed against OWASP command injection patterns |
| CHANGELOG v1.0.0 | Dev B | All user-facing changes documented |
| README with badges, install GIF | Dev B | README ready for public discovery |
| GitHub Release v1.0.0 tagged | Dev A | Binaries + model download instructions published |

**Exit criteria:** A fresh machine can install Jarvis from the GitHub Release in under 10 minutes following the README.

---

## 8. Timeline Summary Table

| Milestone | Weeks | Key Deliverable |
|---|---|---|
| 0 — Foundation | 1–2 | CI green, DB + config layer tested |
| 1 — Voice Pipeline | 3–5 | Wake → STT → TTS round-trip works |
| 2 — Command Brain | 6–8 | App launch, file search, system control on all platforms |
| 3 — LLM Integration | 9–10 | Streaming LLM responses spoken aloud |
| 4 — GUI | 11–13 | Full GUI on all platforms; accessible |
| 5 — Plugin System | 14–15 | Plugin loader + sample plugin; install scripts final |
| 6 — Release Candidate | 16–17 | v1.0.0 binaries on GitHub Releases |

**Total estimated duration:** 17 weeks (~4 months) at 20 combined hours/week.

---

## 9. Conflict Avoidance Guidelines

| Practice | Detail |
|---|---|
| Module ownership | Each module has a clear primary owner (see §6). The owner merges their own PRs after review approval. |
| Interface-first development | Define abstract base classes and data contracts before implementation. Both devs code against the interface, not each other's implementation. |
| Short-lived branches | Branches older than 5 days without a PR should be either PR'd or deleted. |
| Daily async standup | Post a 2-line update in the GitHub Discussion (`#standup`) each workday: "Done: X. Doing: Y. Blocked: Z." |
| No cross-module imports during dev | Use dependency injection to pass objects at startup; avoid importing sibling modules directly to prevent circular imports. |
| Shared fixtures | Test audio samples, config stubs, and DB fixtures live in `tests/fixtures/` — both developers share them; no duplicate fixtures. |

---

## 10. Free Hosting Platform Recommendation

**Primary: GitHub**

| Need | Solution | Cost |
|---|---|---|
| Source code + Issues + Discussions | GitHub (public repo) | Free |
| CI/CD | GitHub Actions (2,000 min/month free for public repos — effectively unlimited) | Free |
| Documentation | GitHub Pages + MkDocs Material | Free |
| Binary releases | GitHub Releases (unlimited storage for public repos) | Free |
| Container image (optional) | GitHub Container Registry (`ghcr.io`) | Free (public) |
| Model pointers / large files | Git LFS (1 GB free) + Hugging Face Hub for actual model files | Free |
| Code coverage | Codecov.io (free for open-source) | Free |

**Alternative: Codeberg (codeberg.org)**  
Forgejo-based, EU-hosted, strong privacy stance. Solid for code hosting and issue tracking. Choose this if the team prioritises EU data jurisdiction. Downside: smaller community discovery, fewer third-party CI integrations.

**Verdict:** Start on GitHub. It maximises community reach, has the most mature Actions ecosystem, and every free tier needed is available. If privacy jurisdiction becomes a concern later, the git repo can be mirrored to Codeberg with a single `git remote add` without changing the workflow.

---

## 11. CONTRIBUTING.md Template

```markdown
# Contributing to Jarvis

Thanks for helping build a privacy-first AI assistant!

## Quick Start

```bash
git clone https://github.com/<org>/jarvis-assistant.git
cd jarvis-assistant
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install
python scripts/download_models.py --preset minimal
pytest tests/ -q
```

## Branch Workflow

1. Branch from `develop`: `git checkout -b feature/my-feature develop`
2. Write code + tests; ensure `ruff check` and `mypy` pass.
3. Open a PR against `develop`; fill in the PR template.
4. Request review from the other developer.
5. Merge after approval + CI green.

## Commit Style

We follow [Conventional Commits](https://www.conventionalcommits.org/):

- `feat: add Spanish STT support`
- `fix: resolve audio buffer overflow on macOS`
- `chore: bump faster-whisper to 1.1.0`

## Writing Tests

- Unit tests go in `tests/unit/` and must not require a microphone or GPU.
- Use `tests/fixtures/` for shared audio samples and config stubs.
- Target ≥80% coverage per module.

## Plugin Development

See [docs/plugin-guide.md](docs/plugin-guide.md) for a step-by-step plugin authoring guide.

## License

By contributing you agree your code will be released under the Apache-2.0 license.
```

---

## Key Takeaways

- A clear branching model (`main` ← `develop` ← feature branches) prevents conflicts between two developers working simultaneously.
- Abstract base classes defined before implementation let both developers work in parallel without blocking on each other.
- GitHub Actions provides free, cross-platform CI (Linux, Windows, macOS) and automatic release builds at zero cost.
- The 17-week timeline is broken into six focused milestones, each with concrete exit criteria — a feature is not "done" until its exit criteria are met.
- GitHub is the optimal hosting platform: free Actions, Pages, Releases, and Container Registry all in one place.
- Pre-commit hooks and the PR checklist enforce quality at the source, before CI even runs.
