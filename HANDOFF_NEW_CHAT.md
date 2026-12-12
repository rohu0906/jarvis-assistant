# HANDOFF — Jarvis Project (Continue Here)

> **How to use this file:** Start a new Claude chat, give it access to `H:\jarvis`, and say:
> "Read `H:\jarvis\HANDOFF_NEW_CHAT.md` and continue from the Next Step section. Make file changes directly, do not just tell me to edit files."
> Do not paste this whole file inline — just point the new chat to it.

**Project:** Jarvis — fully-local voice assistant. Python, GitHub: `rohu0906/jarvis-assistant`
**User:** Rox, Developer A. Dev B is a separate person with a separate Claude instance on his own machine (`L:\Important\Projects\jarvis`).
**Folders:** Dev A (Rox) = `H:\jarvis`. PowerShell: `H:\jarvis`. Git Bash: `/h/jarvis`, prompt shows `Rox@ROX UCRT64 /h/jarvis (develop)`.
**Branch:** `develop` (integration). `main` is protected. Work pushes go to `origin develop`. GitHub username `rohu0906`, password for HTTPS push = classic PAT with `repo` scope (NOT the GitHub password).

---

## 1. Project rules (do not violate)

- Fully local, zero network calls at runtime. All data in `~/.jarvis/jarvis.db`, models in `~/.jarvis/models/`.
- Python **3.11** is now the venv interpreter (see §4 — this matters, see below).
- `PYTHONPATH` must include `H:\jarvis\src` (project uses src-layout, not pip-installed):
  ```powershell
  $env:PYTHONPATH = "H:\jarvis\src"
  ```
- CI (`.github/workflows/ci.yml`, windows-latest, py3.11): `ruff check src/ tests/`, `ruff format --check src/ tests/`, unit tests. Ruff (`pyproject.toml`): line-length 100, target py311, rules E/W/F/I/N/UP/B/SIM/RUF, E501 ignored.
- **Lesson learned the hard way:** never hand-guess import ordering/`__all__` sorting in `__init__.py` files. Run `python -m ruff check --fix src/ tests/` and `python -m ruff format src/ tests/` LOCALLY, then commit exactly what ruff produced. Do not let an assistant Write-overwrite the ruff-fixed file afterwards. This cost >24h of failed CI earlier.
- User wants: detailed guidance (NOT one-line answers), files actually created/edited for him, tested changes not assumptions. He is not strong with git — give exact copy-paste commands, Git Bash syntax (`source .venv/Scripts/activate`) unless PowerShell is specified.

## 2. What's DONE and committed

### Milestone 0 — complete, CI green
- SQLite DB layer: `src/jarvis/db/schema.py` (WAL, 6 tables: schema_version, commands, audit_log, conversation_history, plugin_state, model_registry; indexes; `DB_PATH = ~/.jarvis/jarvis.db`), `src/jarvis/db/repositories.py` (frozen-dataclass repos: Command, Conversation, Plugin, Audit; note: `list_state` returns tuples → test uses `records[0][0]`; Audit `get_by_command` returns raw `sqlite3.Row` → test uses `entries[0]["action"]`), `tests/unit/test_db.py` (in-memory runner, no pytest needed).
- Apache-2.0 `LICENSE`, `.github/workflows/ci.yml`, `pyproject.toml` (hatchling, pinned deps).
- CI went green at commit `55bfbd4` ("fix: ruff autofix import order and formatting") after running ruff --fix + format locally.
- `HANDOFF_TO_DEV_B.md` exists at repo root (for Dev B).
- Docs live at **repo ROOT** (not `docs/`): `01_PRD.md` … `08_Claude_Desktop_Setup_Prompts.md`, `README.md`. Read `06_Implementation_Plan.md` for milestones, `07_Getting_Started_Guide.md` for roles.

### Milestone 1 (Voice Pipeline) — Dev A tasks, status
| Task | Status |
|---|---|
| Audio capture (`src/jarvis/stt/audio_capture.py`, Silero VAD via torch.hub, sounddevice) | ✅ Working |
| Wake-word detection (`src/jarvis/wake_word/wake_word.py`, OpenWakeWord ONNX) | ✅ Working — see §3 |
| STT faster-whisper (`src/jarvis/stt/stt_engine.py`) | ✅ Working — `python tests/test_stt.py` prints `Transcription: ''` on silent audio |
| Vosk fallback STT (`src/jarvis/stt/vosk_engine.py`, integrated into `STTEngine(use_fallback=...)`) | ✅ Code written, `pip install vosk` done (vosk 0.3.45). Vosk MODEL not yet downloaded/tested |
| TTS Piper | Dev B's task — do NOT do it |
| Model downloader script | Dev B's task (see §5 for the coordination answer already sent) |
| Unit tests STT+TTS (Both) | STT part written (`tests/unit/test_stt.py`), NOT yet run — see §6. TTS part is Dev B's |

## 3. Wake-word: how it finally works (don't re-break this)

Current design in `src/jarvis/wake_word/wake_word.py`:
- Loads `hey_jarvis` model from **`~/.jarvis/models/hey_jarvis_v0.1.onnx`** (absolute resolved path via `os.fspath`). If missing, calls `openwakeword.utils.download_models()` and copies the stock `.onnx` from site-packages into `~/.jarvis/models/`.
- Rolling buffer + exact 1280-sample (80ms @16kHz) frames; float32→int16 conversion; per-chunk **peak normalization** (boost to 0.8, gain capped 10x) — this was essential because Rox's mics are quiet (max vol ~0.02–0.15).
- Default `threshold=0.35`. `predict()` returns max scores per chunk; `is_detected()` uses it; `reset()` clears buffer+model. (A typo `CHUNK_Size` was fixed to `CHUNK_SIZE`.)
- **Winning test config** (`tests/test_pipeline.py`): continuous `sd.InputStream` (zero-gap streaming, NOT `sd.rec` 0.5s blocks — the gaps made it miss "Hey…Jarvis"), callback averages stereo→mono, tries `device=4, channels=2` (fails with PaError -9998 on his machine) then falls back to `device=None, channels=1` which works.
- **Proven result:** `SUCCESS: Detected 'Hey Jarvis' wake word with score 0.5784!` on laptop built-in mic. Earlier USB headset also succeeded (0.7891). Scores of 0.0000–0.0037 with old block-recording code = stream gaps + wrong device, NOT a threshold problem. Do NOT lower threshold below ~0.35 to compensate; fix the stream/device instead.
- `AudioCapture` default was changed to `device_index=None` (system default) with fallback logic — but see ruff issue §6, the on-disk signature may still show the old form.

Mic facts (Rox's laptop): default MME device can be silent; Device 4 `Primary Sound Capture Driver` had highest volume (0.1471) but rejects mono; WDM-KS device indices (18/19/20) are unstable/garbage — avoid pinning them. USB headset mic works with default device.

## 4. Environment gotcha — Python version (already fixed, don't redo)

- Rox originally had Python **3.14.3**. `av` (PyAV) has no 3.14 wheels → source build failed (`Microsoft Visual C++ 14.0 or greater is required`). 
- **Fix already applied:** venv was deleted and recreated with **Python 3.11** (`py -3.11 -m venv .venv`, `.\.venv\Scripts\activate`). Current venv is 3.11 (pip 23.2.1). All packages reinstalled there: numpy, sounddevice, torch, silero-vad, faster-whisper, soundfile, openwakeword, piper-tts, vosk.
- Do NOT pin `av==12.3.0`: faster-whisper 1.0.x requires `av==11.*` (1.0.0/1.0.1), older requires `av==10.*`. Just `pip install faster-whisper` and let pip choose. The earlier `TypeError: open() got an unexpected keyword argument 'metadata_errors'` is gone on 3.11.
- `pip install -e .` fails on his network (hatchling/trove-classifiers download timeouts, proxy blocks). Use `PYTHONPATH=H:\jarvis\src` instead — that's the established workaround.
- His home network proxy blocks GitHub/pypi intermittently; mobile hotspot / friend's ethernet worked for pushes. If push fails with proxy 403, switch network, don't debug git config endlessly.
- `pytest` is NOT installed in the new venv (`python -m pytest` → "No module named pytest"). Install it if needed: `pip install pytest`.

## 5. Dev B coordination — ALREADY ANSWERED (nothing pending)

Dev B asked which wake-word model we use because a `hey_jarvis` URL in a planned `scripts/download_models.py` 404s (that file does not exist in Rox's repo yet — it is Dev B's Milestone 1 task).

Answer already drafted/sent to Dev B: stock OpenWakeWord pre-trained **`hey_jarvis_v0.1.onnx`** (not custom-trained, not from openwakeword.com). Recommended **Option B**: downloader explicitly fetches it into `~/.jarvis/models/`, and our `WakeWordDetector` now defaults to looking there (done, see §3). Raw upstream reference: `https://github.com/dscripka/openwakeword/raw/main/openwakeword/resources/models/hey_jarvis_v0.1.onnx`. No further action unless Dev B replies.

Dev B's remaining Milestone 1: Piper TTS, model downloader. Dev B's skipped Milestone 0 leftovers (not blocking): config loader (`src/jarvis/core/config.py`, `tests/unit/test_config.py`), install scripts, MkDocs skeleton.

## 6. IMMEDIATE NEXT STEP — fix 3 ruff errors, then commit/push (NOT done yet)

`python -m ruff check --fix src/ tests/` currently reports **3 remaining errors** (13 auto-fixed already). The new chat must fix these, re-run ruff clean, then commit. Exact fixes:

1. **`RUF013` — `src/jarvis/stt/audio_capture.py:12`** (unsafe fix, ruff won't auto-apply without `--unsafe-fixes`):
   ```python
   # change:  device_index: int = None
   # to:      device_index: int | None = None
   ```
   Line: `def __init__(self, sample_rate: int = 16000, channels: int = 1, device_index: int | None = None):`
   (An earlier edit wrote this but the file on disk still showed the old signature — verify the actual file content before assuming.)

2. **`B904` — `src/jarvis/stt/stt_engine.py:48`**: inside `except Exception as e:` the `raise RuntimeError("All STT engines failed.")` must chain:
   ```python
   raise RuntimeError("All STT engines failed.") from e
   ```

3. **`SIM115` — `src/jarvis/stt/vosk_engine.py:27`**: `wf = wave.open(audio_path, "rb")` must use a context manager — wrap the rest of `transcribe()` in `with wave.open(audio_path, "rb") as wf:` and indent accordingly.

Then, in **Git Bash** (`/h/jarvis`, venv not required for ruff if using `python -m ruff` from the venv python):
```bash
python -m ruff check --fix src/ tests/
python -m ruff format src/ tests/
python -m ruff check src/ tests/        # must say "All checks passed!"
python -m ruff format --check src/ tests/
```
Then run the STT unit test (install pytest first if missing):
```bash
pip install pytest
python -m pytest tests/unit/test_stt.py
python tests/unit/test_db.py            # existing DB tests must still pass
```
Then commit/push:
```bash
git add src/jarvis/stt/ src/jarvis/wake_word/ tests/unit/test_stt.py tests/test_pipeline.py tests/test_stt.py
git commit -m "feat: add wake-word detection, STT engine with Vosk fallback"
git push origin develop
```
Check CI at https://github.com/rohu0906/jarvis-assistant/actions — expect Lint + Unit Tests green (Node 20 deprecation warnings on actions/checkout@v4 are harmless).

**Before committing, also:**
- Delete or gitignore scratch debug scripts at repo root if present: `debug_system.py`, `test_all_mics.py` (they were diagnostics, not project code). Do not commit them.
- Consider adding `vosk` and `soundfile` to `pyproject.toml` dependencies (installed locally via pip but not yet declared — Dev B / fresh clones will need them). If edited, re-run ruff format after.
- `tests/unit/test_stt.py` creates `STTEngine(model_size="tiny")` twice (downloads/loads Whisper tiny from HF cache) — acceptable, but slow; keep `use_fallback=False`. It uses stdlib `wave` for a silent 1s WAV and asserts transcription is a `str`. No mic/GPU needed, per project rules.

## 7. After that commit — what's next overall

1. **Verify Vosk fallback actually transcribes:** download small en model (vosk-model-small-en-us-0.15, ~40MB) into `~/.jarvis/models/` (note current `VoskEngine` joins `Path.home()/".jarvis"/model_path` with default `model_path="models/vosk-model-small-en-us-0.15"` → resolves to `~/.jarvis/models/vosk-model-small-en-us-0.15`; verify/fix path), then test `VoskEngine().transcribe("test.wav")` returns `""` on silence without crashing.
2. Wire a full round-trip smoke test: wake word → record utterance → STT → print text. (Static response + TTS completes Milestone 1 exit criteria, but TTS is Dev B.)
3. Milestone 2+ per `06_Implementation_Plan.md` — read it in the new chat before starting anything new. Dev A areas: LLM, intent/security sandbox, DB usage. Confirm scope with Rox first.
4. Keep Dev B unblocked: after pushing, tell Rox to message Dev B that `develop` has wake-word + STT + Vosk and the model lives at `~/.jarvis/models/hey_jarvis_v0.1.onnx`.

## 8. Key files quick reference

- `src/jarvis/stt/audio_capture.py` — AudioCapture (Silero VAD + sounddevice), default device should be `None`.
- `src/jarvis/stt/stt_engine.py` — STTEngine: faster-whisper primary, Vosk fallback (`use_fallback` flag, auto-fallback on Whisper load/transcribe failure).
- `src/jarvis/stt/vosk_engine.py` — VoskEngine (needs model download, see §7.1; has SIM115 ruff issue §6.3).
- `src/jarvis/wake_word/wake_word.py` + `__init__.py` — WakeWordDetector (see §3; do not regress the `~/.jarvis/models/` loading or normalization).
- `tests/test_pipeline.py` — manual streaming wake-word test (mic required, NOT a CI test). `tests/test_stt.py` — manual STT script (prints blank transcription). `tests/unit/test_stt.py` — proper unit test (§6).
- `src/jarvis/db/{schema,repositories}.py`, `tests/unit/test_db.py` — Milestone 0, done & CI-green.
- `pyproject.toml` — deps pinned (faster-whisper==1.0.3, openwakeword==0.6.0, sounddevice==0.4.7, piper-tts==1.2.0, etc.); vosk/soundfile may be missing (§6).

---
*Created 2026-12-09 at Rox's request to continue in a fresh chat. Resume at §6.*
