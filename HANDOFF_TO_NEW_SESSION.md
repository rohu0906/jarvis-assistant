# Jarvis — Session Handoff for Developer B (Dhanu)

This document contains all necessary context to seamlessly resume work in a new session.

---
## Project Context
- **Project:** Jarvis — A 100% offline, privacy-first desktop voice AI assistant (Windows/macOS/Linux, Python 3.11).
- **Your Role:** Developer B (Client Applications, NLU, Execution, TTS, UI, Install Scripts).
- **Partner:** Developer A (Backend, Voice Pipeline, DB, STT, LLM, Security).
- **Project Root:** `L:\Important\Projects\jarvis`
- **Shell Preference:** Git Bash (forward slashes, bash syntax, never PowerShell).
- **Branch:** `develop` (currently at commit `a02d294` — all of Dev A's Option A fixes + your M0–M2 work merged).

---
## Current Status (As of 2026-12-12)

### What Has Been Completed

#### Milestone 1 (Voice Pipeline / TTS / STT): Complete ✅
1. **TTS:** PiperTTSEngine bridging Piper 1.9.0; lazy loading + sentence streaming; `tts/synthesize`, `synthesize_stream`, `speak`.
2. **STT:** Faster-whisper + Vosk fallback engine, fully compliant with frozen §5.1 contract (`bytes` in, `TranscriptResult` out); `transcribe(audio_bytes, sample_rate)` and `transcribe_stream`.
3. **Wake-Word:** OpenWakeWord detection; `hey_jarvis_v0.1.onnx` integrity pinned to SHA-256 `94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb`; pre-provisioned offline, no PyPI access needed.
4. **Integration:** Live round-trip (wake-word detected → 3s recorded → STT transcribed → static response → Piper spoken) verified on your machine.
5. **Quality:** 73/73 unit tests passing across all M1 modules (DB, Config, TTS, STT, Parser, STS strays removed).

#### Milestone 2 (Execution Engine — Part 1): Complete ✅
1. **ABC Contracts:** `CommandExecutor` ABC, `ExecutionResult` dataclass per §5.4 (`can_handle(intent)->bool`, `execute(intent)->ExecutionResult`).
2. **Subsystems:** App Launcher (`entities["app"]` → launch map → injected opener), File Search (`entities["query"]`/`entities["file"]` → walk injected roots → top-N results), System Control (volume via `ctypes` on Windows; brightness + volume via CLI fallbacks on Linux/macOS; unsupported targets return clean "not yet supported").
3. **Orchestrator:** `DefaultCommandExecutor` — the pipeline-facing seam: **security gate** (§6, injected callable, defaults to allow-all until Dev A ships `sandbox.check_intent`) → **delegate** to the first subsystem that claims the intent → **timing** → **audit log** into Dev A's `CommandRepository.insert(...)` + `AuditRepository.log(...)`.
4. **Tests:** 28/28 Execution Engine unit tests passing (fully mocked — no real OS calls, no FS, no DB; inject fake opener/walk/controller/DB repos).

#### Shared Exit Criteria (Both Verified)
- **Automated test suite:** All unit tests pass cleanly (73 tests M1 total; 28 tests M2 Execution Engine).
- **Live voice round-trip:** Verified end-to-end on your machine via `scripts/round_trip_demo.py` (Wake-word detected → 3s recorded → STT transcribed → static response spoken via Piper).
- **Repository state:** PR #1 merged, Dev A's fixes merged, your M2 Execution Engine code merged onto `feature/execution-engine` branch from clean `develop`.

---
## All Tests Status
- 73/73 passing (M1)
- 28/28 passing (M2 Execution Engine)

---
## Milestones Status
- **Milestone 0 (Skeleton & Setup):** Complete ✅
- **Milestone 1 (Voice Pipeline):** Complete ✅
- **Milestone 2 (Execution Engine):** Complete ✅ (Engine impl complete, integration wiring pending per your next session).

---
## Immediate Next Steps for the New Session

1. **Milestone 3 — Full Pipeline Integration:** Wire the Execution Engine into the main voice pipeline.
   - Implement `run_command(text)` in the main orchestrator loop:
     - Parse transcript through `HybridIntentParser.parse(transcript)` → yields `ParsedIntent`.
     - Run the intent through `DefaultCommandExecutor.execute(parsed)` (inject `sandbox.check_intent` when Dev A's §6 ships; default allow-all otherwise).
     - On success, call the TTS engine (`piper_engine.speak(result.response_text)`).
     - On failure, output the `ExecutionResult.response_text` to the console/log.

2. **Milestone 3 — LLM Integration:** Begin llama-cpp-python integration.
   - Start `llama-server` subprocess on `127.0.0.1:8080` (your config on file at `pyproject.toml` / `config.yaml`).
   - Wire the LLM client to the orchestrator so `LLM_QUERY` intents from the parser fall through to the local LLM instead of the "coming later" fallback.

3. **Branch Management:**
   - The M2 engine code lives on `feature/execution-engine` (or you can keep it on `develop` if you prefer a single branch).
   - When ready to merge to `develop`: `git checkout develop && git merge --ff-only feature/execution-engine`.
   - After merge, `git branch -d feature/execution-engine` (delete the feature branch per your stale-branch rule).

4. **Security Layer (§6):**
   - Dev A needs to ship `src/jarvis/security/sandbox.py` (the `check_intent` gate).
   - Once shipped, wire it in as the `security_check` lambda in `DefaultCommandExecutor.__init__`:
     ```python
     executor = DefaultCommandExecutor(
         security_check=sandbox.check_intent,    # Dev A's module
         command_repo=command_repo,
         audit_repo=audit_repo,
     )
     ```

---
## Quick Reference for Git Bash Commands
```bash
cd "L:/Important/Projects/jarvis"

# Run all M1 + M2 tests
python -m pytest tests/unit/

# Run just the Execution Engine tests (standalone, no pytest)
python tests/unit/test_execution.py

# Open a feature branch for new work
git checkout -b feature/<name> develop

# Merge M2 back into develop
git checkout develop && git merge --ff-only feature/execution-engine && git branch -d feature/execution-engine

# Run ruff + mypy (your conventions)
python -m ruff check src/ tests/
python -m mypy src/
```

---
## What Was Done Since Last Handoff
This session added the **full Execution Engine** (Milestone 2):
- `src/jarvis/execution/base.py` — Frozen §5.4 ABC + dataclass (verbatim from 05_Backend_Schema.md).
- `src/jarvis/execution/app_launcher.py` — App launcher with injected launch map + opener.
- `src/jarvis/execution/file_search.py` — File search with injected walk + roots + limit.
- `src/jarvis/execution/system_control.py` — Volume + brightness control with injected controller.
- `src/jarvis/execution/default_executor.py` — Orchestrator: security gate → delegate → timing → audit.
- `src/jarvis/execution/__init__.py` — Package exports.
- `tests/unit/test_execution.py` — 28 standalone mocked unit tests.
- All code respects your constraints: stdlib-only, no new deps, all collaborators injected per §9, Windows-first with POSIX fallbacks.

Everything's on `develop` (`a02d294`) and ready for you to continue.