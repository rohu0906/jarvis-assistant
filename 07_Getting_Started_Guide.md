# Jarvis — Getting Started Guide (v2)
## Two-Developer Setup on Windows | Claude Desktop Edition

**Updated:** 2026-11-30  
**Your Role (Rox — Dev A):** Voice pipeline, STT, wake-word, LLM, SQLite DB, security sandbox  
**Friend's Role (Dev B):** TTS, intent parser, execution engine, GUI overlay, settings, install scripts  
**Both Machines:** Windows 10/11  
**AI Pair Programmer:** Claude Desktop (on both laptops)  
**Dev A Project Root:** `H:\jarvis`  
**Dev B Project Root:** `L:\Important\Projects\jarvis`

> **Starting Point:** Neither developer has done anything yet. Follow this guide step by step from scratch.

---

## Phase 1: GitHub Repository Setup
### (Developer A does this — takes ~10 minutes)

### Step 1.1 — Create the GitHub Repository

1. Go to **[github.com/new](https://github.com/new)**
2. Fill in:
   - **Repository name:** `jarvis-assistant`
   - **Description:** `Privacy-first, offline voice AI assistant for desktop`
   - **Visibility:** ✅ Public (free CI minutes, GitHub Pages, free Releases)
   - **Initialize:** ✅ Add a README file
   - **License:** Apache License 2.0
   - **.gitignore template:** Python
3. Click **Create repository**

### Step 1.2 — Protect Your Branches

Go to **Settings → Branches → Add branch protection rule:**

For branch `main`:
- Branch name pattern: `main`
- ✅ Require a pull request before merging
- ✅ Require 1 approval before merging
- ✅ Require status checks to pass before merging
- Click **Create**

Repeat for branch `develop` with the same settings.

### Step 1.3 — Create the `develop` Branch

On the repo page, click the branch dropdown → type `develop` → click **Create branch: develop from main**.

### Step 1.4 — Invite Developer B as Collaborator

Go to **Settings → Collaborators → Add people** → enter Dev B's GitHub username → Send invitation.

---

## Phase 2: Install Prerequisites
### (Both developers do this independently on their own laptop)

Open **PowerShell as Administrator** and run:

```powershell
# 1. Install Python 3.11
# Download installer: https://www.python.org/downloads/release/python-3119/
# During install — CHECK both:
#   ✅ "Add Python to PATH"
#   ✅ "Install for all users"

# 2. Verify Python
python --version
# Expected: Python 3.11.x

# 3. Install Git if not present
# Download: https://git-scm.com/download/win
# Use all default options during install

# 4. Verify Git
git --version

# 5. Install uv (fast Python package manager)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 6. Verify uv
uv --version
```

### Configure Git Identity (both laptops):

```powershell
git config --global user.name "Your Real Name"
git config --global user.email "your-github-email@example.com"
git config --global init.defaultBranch main
git config --global credential.helper manager
```

---

## Phase 3: Create the Project Folder & Clone
### Developer A (Rox)

```powershell
# Make sure your H: drive is accessible
# Create the jarvis root folder
New-Item -ItemType Directory -Path "H:\jarvis" -Force

# Clone the repo directly into H:\jarvis
git clone https://github.com/YOUR_GITHUB_USERNAME/jarvis-assistant.git "H:\jarvis"

# Enter the project
cd H:\jarvis

# Switch to develop branch
git checkout develop
```

### Developer B

```powershell
# Accept the GitHub collaborator invite first (email link)

# Make sure L: drive is accessible
New-Item -ItemType Directory -Path "L:\Important\Projects" -Force

# Clone the repo
git clone https://github.com/YOUR_GITHUB_USERNAME/jarvis-assistant.git "L:\Important\Projects\jarvis"

cd "L:\Important\Projects\jarvis"

git checkout develop
```

> **Note for both:** Replace `YOUR_GITHUB_USERNAME` with the actual GitHub username of Developer A who created the repo.

---

## Phase 4: Scaffold the Project Structure
### (Developer A does this — push once, Dev B pulls)

Run this PowerShell script from `H:\jarvis`:

```powershell
cd H:\jarvis

# Create all source directories and __init__.py files
$pythonDirs = @(
    "src\jarvis\core",
    "src\jarvis\stt",
    "src\jarvis\tts",
    "src\jarvis\wake_word",
    "src\jarvis\parser",
    "src\jarvis\execution",
    "src\jarvis\llm",
    "src\jarvis\security",
    "src\jarvis\db",
    "src\jarvis\ui",
    "src\jarvis\ui\widgets",
    "src\jarvis\plugins",
    "tests\unit",
    "tests\integration",
    "tests\fixtures"
)

$otherDirs = @(
    "assets\fonts",
    "assets\icons",
    "assets\sounds",
    "scripts",
    "docs",
    ".github\workflows",
    ".github\ISSUE_TEMPLATE"
)

foreach ($d in $pythonDirs) {
    New-Item -ItemType Directory -Path $d -Force | Out-Null
    New-Item -ItemType File -Path "$d\__init__.py" -Force | Out-Null
}

foreach ($d in $otherDirs) {
    New-Item -ItemType Directory -Path $d -Force | Out-Null
}

Write-Host "✅ Scaffold created!" -ForegroundColor Green
```

Copy the documentation files into the `docs\` folder:

```powershell
# Copy all the markdown and architecture files into docs\
# Run this if your files are currently on the Desktop:
Copy-Item "$env:USERPROFILE\Desktop\01_PRD.md"               "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\02_App_Flow.md"           "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\03_Tech_Stack.md"         "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\04_Frontend_Guidelines.md" "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\05_Backend_Schema.md"     "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\06_Implementation_Plan.md" "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\README.md"                "H:\jarvis\docs\"
Copy-Item "$env:USERPROFILE\Desktop\jarvis_architecture_2d.svg" "H:\jarvis\docs\"
```

> Adjust the source path above to wherever your files actually are. All docs go into `H:\jarvis\docs\`.

---

## Phase 5: Create Core Config Files
### (Developer A creates and pushes all of these)

### `H:\jarvis\pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=70.0", "wheel"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "jarvis-assistant"
version = "0.1.0"
description = "Privacy-first, offline voice AI assistant for desktop"
readme = "README.md"
license = { text = "Apache-2.0" }
requires-python = ">=3.11"
authors = [
    { name = "Developer A Name", email = "deva@example.com" },
    { name = "Developer B Name", email = "devb@example.com" },
]

dependencies = [
    "faster-whisper>=1.0.0",
    "openwakeword>=0.6.0",
    "piper-tts>=1.2.0",
    "sounddevice>=0.4.7",
    "silero-vad>=5.1.0",
    "spacy>=3.7.0",
    "sentence-transformers>=3.0.0",
    "rapidfuzz>=3.9.0",
    "lark>=1.1.9",
    "llama-cpp-python>=0.2.80",
    "dearpygui>=1.11.0",
    "pystray>=0.19.0",
    "Pillow>=10.4.0",
    "ruamel.yaml>=0.18.0",
    "requests>=2.31.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.2.0",
    "pytest-cov>=5.0.0",
    "ruff>=0.5.0",
    "mypy>=1.10.0",
    "pre-commit>=3.7.0",
]

[project.scripts]
jarvis = "jarvis.main:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
target-version = "py311"
line-length = 100
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP", "B", "SIM"]

[tool.mypy]
python_version = "3.11"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q --tb=short"
```

### `H:\jarvis\src\jarvis\main.py`

```python
"""Jarvis — Privacy-first local voice AI assistant."""


def main() -> None:
    """Entry point for the Jarvis assistant."""
    print("Jarvis v0.1.0 — initializing...")
    print("All processing is fully local. No cloud dependencies.")


if __name__ == "__main__":
    main()
```

### `H:\jarvis\.pre-commit-config.yaml`

```yaml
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
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-merge-conflict
      - id: detect-private-key
```

### `H:\jarvis\.github\workflows\ci.yml`

```yaml
name: CI

on:
  pull_request:
    branches: [develop, main]
  push:
    branches: [develop]

jobs:
  lint:
    name: Lint & Type Check
    runs-on: windows-latest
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

### `H:\jarvis\.github\pull_request_template.md`

```markdown
## Summary
<!-- What does this PR do? 1–3 sentences -->

## Type
- [ ] feat: New feature
- [ ] fix: Bug fix
- [ ] chore: Config / dependency update
- [ ] docs: Documentation only
- [ ] test: Tests only

## Checklist
- [ ] `ruff check src/ tests/` passes (0 errors)
- [ ] All tests pass (`pytest tests/ -q`)
- [ ] Docstrings added for new public functions
- [ ] No credentials, API keys, or model files committed
- [ ] PR is under 400 lines (split if larger)

## Related Issue
<!-- Closes #<number> -->
```

---

## Phase 6: Push the Scaffold
### (Developer A)

```powershell
cd H:\jarvis

# Stage everything
git add -A

# Initial commit
git commit -m "chore: initial project scaffold with CI, structure, and config files"

# Push to develop
git push origin develop
```

---

## Phase 7: Set Up Virtual Environments
### Both developers do this on their own machine AFTER scaffold is pushed

**Developer A:**
```powershell
cd H:\jarvis

# Create virtual environment inside the project
python -m venv .venv

# Activate it
H:\jarvis\.venv\Scripts\activate

# Install project + dev tools
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install

# Verify everything works
pytest tests/ -q
ruff check src/ tests/
# Both should show 0 errors
```

**Developer B** (after cloning):
```powershell
cd "L:\Important\Projects\jarvis"

# Pull latest scaffold from Dev A
git pull origin develop

# Create virtual environment
python -m venv .venv

# Activate it
"L:\Important\Projects\jarvis\.venv\Scripts\activate"

# Install project + dev tools
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install

# Verify
pytest tests/ -q
ruff check src/ tests/
```

---

## Phase 8: First Coding Tasks (Milestone 0)

Both environments are now ready. Each developer creates their first feature branch.

### Developer A — First Branch: `feature/sqlite-schema`

```powershell
cd H:\jarvis
H:\jarvis\.venv\Scripts\activate
git checkout -b feature/sqlite-schema develop
```

**Build:** `src\jarvis\db\schema.py` and `src\jarvis\db\repositories.py` per the spec in `docs\05_Backend_Schema.md` Section 2 and 3. Add unit tests in `tests\unit\test_db.py`.

### Developer B — First Branch: `feature/config-loader`

```powershell
cd "L:\Important\Projects\jarvis"
"L:\Important\Projects\jarvis\.venv\Scripts\activate"
git checkout -b feature/config-loader develop
```

**Build:** `src\jarvis\core\config.py` per the YAML config spec in `docs\05_Backend_Schema.md` Section 4. Add unit tests in `tests\unit\test_config.py`.

---

## Daily Workflow — Both Developers

```powershell
# DEVELOPER A daily start:
cd H:\jarvis
H:\jarvis\.venv\Scripts\activate
git checkout develop && git pull origin develop
git checkout feature/your-branch  # or create a new one

# DEVELOPER B daily start:
cd "L:\Important\Projects\jarvis"
"L:\Important\Projects\jarvis\.venv\Scripts\activate"
git checkout develop && git pull origin develop
git checkout feature/your-branch

# Before every commit (both):
ruff check src/ tests/
pytest tests/ -q
git add -A
git commit -m "feat: describe what you did"
git push origin feature/your-branch
# Then open a PR on GitHub against develop
```

---

## Storage Requirement Summary

| Component | Developer A (`H:\jarvis`) | Developer B (`L:\Important\Projects\jarvis`) |
|---|---|---|
| `.venv` + all dependencies | ~4 GB | ~2.5 GB |
| Whisper STT model (`small.en`) | 244 MB | — |
| Phi-3-mini LLM (GGUF Q4) | ~2.2 GB | — |
| Wake-word model | ~50 MB | — |
| Piper TTS voice model | — | ~67 MB |
| spaCy model | — | ~15 MB |
| Source code + git | ~500 MB | ~500 MB |
| **Total minimum** | **~7.5 GB** | **~3.1 GB** |
| **Total recommended** | **~12 GB** | **~4 GB** |
| **Space available** | 400 GB ✅ | 400 GB ✅ |

Both 400 GB drives are well above the maximum needed.

---

## Quick Reference Card

| Item | Developer A | Developer B |
|---|---|---|
| Project root | `H:\jarvis` | `L:\Important\Projects\jarvis` |
| Activate venv | `H:\jarvis\.venv\Scripts\activate` | `L:\Important\Projects\jarvis\.venv\Scripts\activate` |
| Run tests | `pytest tests/ -q` | `pytest tests/ -q` |
| Run linter | `ruff check src/ tests/` | `ruff check src/ tests/` |
| First branch | `feature/sqlite-schema` | `feature/config-loader` |
| PR target | `develop` | `develop` |
| AI assistant | Claude Desktop | Claude Desktop |
