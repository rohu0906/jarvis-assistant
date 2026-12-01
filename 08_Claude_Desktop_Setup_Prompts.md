# Jarvis — Claude Desktop Setup & Kickoff Prompts (v2)
## Step-by-Step Instructions for Developer A and Developer B

**Updated:** 2026-11-30  
**AI Pair Programmer:** Claude Desktop (both laptops — NOT Antigravity)  
**Dev A Project Root:** `H:\jarvis`  
**Dev B Project Root:** `L:\Important\Projects\jarvis`  
**Starting Point:** Neither developer has done anything yet. Start from scratch.

---

## How Claude Desktop Works as Your Pair Programmer

Claude Desktop has a feature called **"connected folder"** (also shown as "Select a folder" in the interface). When you connect your project folder, Claude can read all the files inside it — your source code, documentation, configs — and give you precise, context-aware help instead of generic answers.

**Before pasting any prompt, you must connect your project folder in Claude Desktop first.**

---

## Setup Steps — Developer A (Rox)

### Before Opening Claude Desktop:
1. Complete Phases 1–4 of `07_Getting_Started_Guide.md` (create GitHub repo, clone to `H:\jarvis`, run the scaffold script, copy docs into `H:\jarvis\docs\`).
2. Make sure `H:\jarvis` exists and contains the `docs\` subfolder with all the markdown files.

### Connecting the Folder in Claude Desktop:
1. Open **Claude Desktop**.
2. Start a **new conversation**.
3. Look for the **folder/paperclip icon** in the chat input area.
4. Click it → select **"Connect folder"** or **"Add folder"**.
5. Navigate to and select `H:\jarvis`.
6. Claude will now be able to read your entire project tree.

### Now paste this prompt:

---

```
You are my senior AI systems architect and pair programmer. We are building "Jarvis" — an open-source, 100% offline, privacy-first desktop voice AI assistant for Windows 10/11, written in Python 3.11.

IMPORTANT CONTEXT:
All project documentation is in the `docs/` folder of this connected workspace (H:\jarvis\docs\). Please read these files before we begin:
- docs/01_PRD.md — Product requirements and success metrics
- docs/02_App_Flow.md — Full pipeline, state machine, and data flow diagram
- docs/03_Tech_Stack.md — Pinned library choices (faster-whisper, openwakeword, piper-tts, llama-cpp-python, Dear PyGui, SQLite, etc.)
- docs/04_Frontend_Guidelines.md — UI design tokens, overlay layout, accessibility rules
- docs/05_Backend_Schema.md — SQLite schema, abstract base classes, internal API contracts, config.yaml spec
- docs/06_Implementation_Plan.md — 6-milestone plan, branching strategy, two-developer responsibility split
- docs/07_Getting_Started_Guide.md — Step-by-step setup and first coding tasks

MY MACHINE:
- OS: Windows 11
- Project root: H:\jarvis
- Python venv: H:\jarvis\.venv
- GitHub repo: github.com/[MY_USERNAME]/jarvis-assistant
- Branch I work on: develop (then feature/* branches)

MY ROLE: Developer A — Backend, Voice Pipeline & Infrastructure
I own these modules exclusively:
1. Project scaffold, pyproject.toml, CI/CD (.github/workflows/ci.yml), pre-commit hooks
2. SQLite database schema and repository layer (src/jarvis/db/)
3. Security sandbox and command blocklist gate (src/jarvis/security/)
4. Audio capture with sounddevice + Voice Activity Detection with silero-vad
5. Wake-word detection engine (openwakeword — "Hey Jarvis")
6. Speech-to-Text engine (faster-whisper as primary, Vosk as fallback)
7. Local LLM subprocess manager (llama-cpp-python, runs on 127.0.0.1:8080)

MY PARTNER'S ROLE: Developer B — owns TTS (piper-tts), Intent Parser (spaCy + rapidfuzz), Execution Engine (app launcher, file search, system controls), GUI overlay (Dear PyGui), system tray (pystray), YAML config loader, and install scripts.

NON-NEGOTIABLE RULES:
1. ZERO cloud or internet calls in any module I write. All code runs 100% locally.
2. Only MIT, Apache-2.0, or BSD licensed libraries. No GPL-only dependencies.
3. I must never change the abstract base class method signatures in docs/05_Backend_Schema.md — those are shared contracts with Developer B.
4. Every module I write must have pytest unit tests that run without a physical microphone or GPU.
5. All functions must have type hints and docstrings. Code must pass ruff and mypy.
6. Never commit model files (.gguf, .onnx, .bin) to git — models go in H:\jarvis\models\ and are listed in .gitignore.

CURRENT STATUS: I have just cloned the repo to H:\jarvis and created the folder scaffold. Nothing has been coded yet. I am starting from zero.

MY FIRST TASK — Milestone 0, Task 1:
Please help me build the SQLite database layer. Specifically:
1. Read docs/05_Backend_Schema.md sections 2 and 3 carefully.
2. Create src/jarvis/db/schema.py — the init_db() function with full CREATE TABLE DDL for: commands, audit_log, conversation_history, plugin_state, and model_registry. Include WAL-mode PRAGMA, foreign keys, and index creation.
3. Create src/jarvis/db/repositories.py — CommandRepository and ConversationRepository classes with insert, query, and prune methods.
4. Create tests/unit/test_db.py — pytest tests using an in-memory SQLite database (:memory:) that verify inserts, queries, and the prune_old_sessions method.

Please confirm you have read the docs files and then show me the implementation. Let's begin!
```

---

## Setup Steps — Developer B (Your Friend)

### Before Opening Claude Desktop:
1. Accept the GitHub collaborator invite from Developer A.
2. Wait for Developer A to push the initial scaffold (they will tell you when it's done).
3. Clone the repo: open PowerShell and run:
   ```powershell
   git clone https://github.com/[DEV_A_USERNAME]/jarvis-assistant.git "L:\Important\Projects\jarvis"
   cd "L:\Important\Projects\jarvis"
   git checkout develop
   ```
4. Copy the documentation files into `L:\Important\Projects\jarvis\docs\`:
   - `01_PRD.md`, `02_App_Flow.md`, `03_Tech_Stack.md`, `04_Frontend_Guidelines.md`, `05_Backend_Schema.md`, `06_Implementation_Plan.md`, `07_Getting_Started_Guide.md`, `README.md`, `jarvis_architecture_2d.svg`

### Connecting the Folder in Claude Desktop:
1. Open **Claude Desktop**.
2. Start a **new conversation**.
3. Click the **folder/paperclip icon** in the chat input.
4. Click **"Connect folder"** → navigate to and select `L:\Important\Projects\jarvis`.
5. Claude can now read your entire project.

### Now paste this prompt:

---

```
You are my senior software engineer and pair programmer. We are building "Jarvis" — an open-source, 100% offline, privacy-first desktop voice AI assistant for Windows 10/11, written in Python 3.11.

IMPORTANT CONTEXT:
All project documentation is in the `docs/` folder of this connected workspace (L:\Important\Projects\jarvis\docs\). Please read these files before we begin:
- docs/01_PRD.md — Product requirements and user personas
- docs/02_App_Flow.md — Full pipeline and data flow diagram
- docs/03_Tech_Stack.md — Pinned library choices for TTS, NLU, GUI, and system integration
- docs/04_Frontend_Guidelines.md — UI design tokens, Dear PyGui overlay, system tray, accessibility rules
- docs/05_Backend_Schema.md — Config schema (Section 4), abstract base classes (Section 5), internal API contracts
- docs/06_Implementation_Plan.md — 6-milestone plan, branching strategy, two-developer responsibility split
- docs/07_Getting_Started_Guide.md — Step-by-step setup and first coding tasks

MY MACHINE:
- OS: Windows 11
- Project root: L:\Important\Projects\jarvis
- Python venv: L:\Important\Projects\jarvis\.venv
- GitHub repo: github.com/[DEV_A_USERNAME]/jarvis-assistant
- Branch I work on: develop (then feature/* branches)

MY ROLE: Developer B — Client Applications, NLU, Execution & TTS
I own these modules exclusively:
1. YAML configuration loader and validator (src/jarvis/core/config.py → writes to ~/.jarvis/config.yaml)
2. Text-to-Speech engine (src/jarvis/tts/ using piper-tts with sentence-level streaming)
3. Intent Classifier and Entity Extractor (src/jarvis/parser/ using spaCy, regex rules, and rapidfuzz)
4. Execution Engine (src/jarvis/execution/ — Windows app launching via ShellExecute, file search via os.walk, volume/brightness control via ctypes)
5. Voice Overlay HUD (src/jarvis/ui/overlay.py using Dear PyGui — frameless, semi-transparent, always-on-top)
6. System Tray Controller (src/jarvis/ui/tray.py using pystray and Pillow)
7. Settings UI panel (src/jarvis/ui/settings.py — tabbed Dear PyGui window)
8. Model downloader and Windows install scripts (scripts/download_models.py, scripts/install.ps1)

MY PARTNER'S ROLE: Developer A — owns the repo scaffold, SQLite database (src/jarvis/db/), security sandbox (src/jarvis/security/), audio capture + VAD, wake-word detection, STT (faster-whisper), and local LLM (llama-cpp-python).

NON-NEGOTIABLE RULES:
1. ZERO cloud or internet calls in any module I write. All code runs 100% locally.
2. Only MIT, Apache-2.0, or BSD licensed libraries. No GPL-only dependencies.
3. I must implement the abstract base classes from docs/05_Backend_Schema.md exactly as defined — I cannot change method signatures since Developer A codes against them.
4. I must follow the UI design tokens in docs/04_Frontend_Guidelines.md exactly — colors, fonts, and spacing are defined in theme.py.
5. Every module must have pytest unit tests in tests/unit/ that run without audio hardware or GPU.
6. All functions must have type hints and docstrings. Code must pass ruff and mypy.
7. Never commit model files (.onnx) to git — voice models go in L:\Important\Projects\jarvis\models\ and are listed in .gitignore.

CURRENT STATUS: Developer A has pushed the initial scaffold. I have just cloned the repo to L:\Important\Projects\jarvis and set up my virtual environment. Nothing has been coded yet on my side. I am starting from zero.

MY FIRST TASK — Milestone 0, Task 1:
Please help me build the configuration loader. Specifically:
1. Read docs/05_Backend_Schema.md Section 4 (the config.yaml specification) carefully.
2. Create src/jarvis/core/config.py using ruamel.yaml with:
   - A DEFAULT_CONFIG dict containing all default values from the spec
   - A load_config(path) function that reads ~/.jarvis/config.yaml, merges with defaults for any missing keys, and returns a dict
   - A save_config(config, path) function with 500ms debounced writes using threading.Timer
   - A validate_config(config) function that raises ValueError for obviously invalid values (e.g. speed out of 0.5–2.0 range)
3. Create tests/unit/test_config.py with pytest tests that cover: default config creation, round-trip load/save, missing key merging, and validation errors. Tests must use a temporary directory (tmp_path fixture) — never touch the real ~/.jarvis/ folder during tests.

Please confirm you have read the docs files and then show me the class/function structure you plan to build. Let's begin!
```

---

## Three Rules to Share With Each Other

Before you both start coding, agree on these three rules:

**Rule 1 — Branches only, never push to develop directly.**
Always run `git checkout -b feature/your-task-name develop` before writing any code. PRs go through review.

**Rule 2 — The abstract base classes in `docs/05_Backend_Schema.md` are frozen.**
If Claude Desktop suggests changing a method signature in `STTEngine`, `TTSEngine`, `IntentParser`, or `CommandExecutor` — say no. Those are the shared contracts between your two codebases.

**Rule 3 — Run these two commands before every commit:**
```powershell
ruff check src/ tests/
pytest tests/ -q
```
Only commit when both return zero errors.
