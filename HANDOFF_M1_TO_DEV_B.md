# Milestone 1 Handoff — Dev A (Rox) → Dev B

**Date:** 2026-12-10
**Branch:** `develop` — pull latest before reading this.

---

## 1. What Dev A (Rox) has completed for Milestone 1

### Audio Capture (`src/jarvis/stt/audio_capture.py`)
- `AudioCapture` class using **Silero VAD** (`torch.hub.load("snakers4/silero-vad")`).
- Records at 16 kHz mono via `sounddevice` with automatic device fallback.
- Default `device_index=None` (system default) — works reliably on Rox's laptop.

### Wake-Word Detection (`src/jarvis/wake_word/wake_word.py`)
- `WakeWordDetector` using **OpenWakeWord ONNX** (`hey_jarvis_v0.1.onnx`).
- Model file: `~/.jarvis/models/hey_jarvis_v0.1.onnx` (auto-downloaded by `openwakeword.utils.download_models()` if missing).
- Rolling 1280-sample (80 ms) buffer, float32→int16 conversion, **peak gain normalization** (boost to 0.8, capped 10×) — essential for low-volume mics.
- Default threshold **0.35**. `predict()` returns max score per chunk; `is_detected()` uses it; `reset()` clears buffer + model state.
- **Proven working:** "Hey Jarvis" triggers with score **0.5784** on laptop built-in mic via continuous `sd.InputStream`.

### STT Engine (`src/jarvis/stt/stt_engine.py`)
- `STTEngine(model_size="tiny", use_fallback=False)` — primary engine is **faster-whisper** (`WhisperModel`).
- `use_fallback=True` enables **Vosk fallback** (`VoskEngine`) for low-RAM/low-resource environments.
- Auto-fallback on Whisper load failure and on transcription failure.
- `transcribe(audio_path)` returns `str`.

### Vosk Fallback Engine (`src/jarvis/stt/vosk_engine.py`)
- `VoskEngine(model_path="models/vosk-model-small-en-us-0.15")`.
- Model expected at `~/.jarvis/models/vosk-model-small-en-us-0.15` (small English model, ~40 MB).
- Uses stdlib `wave` + `KaldiRecognizer` to transcribe WAV files.
- **Does not auto-download** — manual download from https://alphacephei.com/vosk/models.

### Unit Tests (`tests/unit/test_stt.py`)
- `test_stt_engine_initialization`: verifies `STTEngine` instantiates without crashing.
- `test_stt_transcribe_dummy_audio`: creates a 1 s silent WAV, calls `transcribe()`, asserts result is `str`. Gracefully skips on Python 3.14 `av` bug.
- All ruff checks pass (0 errors).

---

## 2. What Dev B needs to do next (his remaining Milestone 1 tasks)

Per `06_Implementation_Plan.md` §3 Milestone 1, Dev B's remaining tasks are:

1. **Piper TTS integration** (his own task, but Dev A needs to know the interface)
2. **Unit tests for TTS** (shared task — both devs)
3. **Model downloader script** (`scripts/download_models.py`) — Dev B mentioned he's already working on this

---

## 3. What Dev B needs from Dev A — coordination points

### A. TTS interface contract
Dev A will consume TTS from the pipeline. Suggested minimal interface:

```python
class TTSEngine:
    def __init__(self, model_path: str | None = None, voice: str = "en_US-lessac-medium"): ...
    def speak(self, text: str) -> None: ...   # blocking, plays audio
    def synthesize(self, text: str) -> bytes: ...  # returns raw PCM/WAV bytes
```

- Model directory: `~/.jarvis/models/piper/` (Dev B decides subfolder layout).
- Piper models are `.onnx` files — Dev A's loader will look for the `.onnx` in the model dir.
- If Dev B can provide a `speak(text)` that blocks until playback finishes, that's all Dev A needs for the round-trip demo.

### B. Wake-word model location (already coordinated)
- `~/.jarvis/models/hey_jarvis_v0.1.onnx` — stock OpenWakeWord model, auto-downloaded on first use.
- Dev B's downloader should fetch from `https://github.com/dscripka/openwakeword/raw/main/openwakeword/resources/models/hey_jarvis_v0.1.onnx`.

### C. Vosk model (new — Dev B may want this in downloader)
- `~/.jarvis/models/vosk-model-small-en-us-0.15/` — small English model (~40 MB).
- Download from https://alphacephei.com/vosk/models.
- Dev B's downloader should optionally fetch this (it's a folder, not a single file).

### D. Environment note
- Project now uses **Python 3.11** (not 3.14). Dev B should ensure his venv is 3.11.
- `PYTHONPATH` must include `H:\jarvis\src` (or `L:\Important\Projects\jarvis\src` on his machine).
- All deps: `pip install -r requirements.txt` — Dev B may need to add `vosk`, `soundfile`, `openwakeword` to `pyproject.toml` if not already there.

---

## 4. Prompt for Dev B's Claude helper

Copy-paste this prompt into Dev B's Claude Desktop session (with folder access to `L:\Important\Projects\jarvis`):

---

> **Prompt for Dev B's Claude:**
>
> "I'm working on the Jarvis project (Milestone 1 — Voice Pipeline) as Developer B. Dev A (Rox) has completed Audio Capture, Wake-Word Detection, STT (faster-whisper + Vosk fallback), and the Vosk fallback engine. His code is on the `develop` branch.
>
> My remaining Milestone 1 tasks are:
> 1. Piper TTS integration (`src/jarvis/tts/tts_engine.py` or wherever appropriate)
> 2. Unit tests for TTS (shared task with Dev A)
> 3. Model downloader script (`scripts/download_models.py`)
>
> Dev A needs the following from my side:
> - **TTS interface:** A class with `__init__(model_path, voice)` and `speak(text)` (blocking, plays audio) + `synthesize(text) -> bytes`. Models go in `~/.jarvis/models/piper/`.
> - **Model downloader:** Should fetch `hey_jarvis_v0.1.onnx` from `https://github.com/dscripka/openwakeword/raw/main/openwakeword/resources/models/hey_jarvis_v0.1.onnx` → `~/.jarvis/models/`. Optionally fetch `vosk-model-small-en-us-0.15` from `https://alphacephei.com/vosk/models` → `~/.jarvis/models/`.
> - **Wake-word model location:** `~/.jarvis/models/hey_jarvis_v0.1.onnx`
>
> Please:
> 1. Pull latest `develop` branch.
> 2. Read `HANDOFF_M1_TO_DEV_B.md` at repo root for full context.
> 3. Create the TTS engine module with the interface above.
> 4. Create `scripts/download_models.py` with entries for: hey_jarvis (ONNX), vosk-model-small-en-us-0.15 (zip folder), and piper voice model (placeholder URL).
> 5. Write a unit test for TTS (no audio hardware needed — mock the model).
> 6. Run `python -m ruff check --fix src/ tests/` and `python -m ruff format src/ tests/` before committing.
> 7. Commit and push to `develop`.
>
> All code must be fully local (zero network calls at runtime). Python 3.11. Use `PYTHONPATH=L:\Important\Projects\jarvis\src`."

---

## 5. After Dev B completes his tasks

Dev A and Dev B will jointly work on the **last Milestone 1 task**: **Unit tests for STT + TTS** (shared). Once both test suites pass and CI is green, Milestone 1 exit criteria (wake-word → STT → static response → TTS round-trip) are met.

Dev A's next step after pushing Vosk fallback: message Dev B that `develop` has the latest STT + Vosk code and he can start his TTS + downloader work.
