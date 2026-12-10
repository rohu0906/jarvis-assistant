# Milestone 1 Handoff Back — Dev B (Dhanu) → Dev A (Rox)

**Date:** 2026-12-10
**Response to:** `HANDOFF_M1_TO_DEV_B.md`

All of Dev A's Milestone 1 coordination points are addressed. Below is the
confirmed interface his side codes against, plus a copy-paste prompt for his
helper.

---

## 1. TTS interface Dev A will consume

The frozen `TTSEngine` ABC (`src/jarvis/tts/base.py`, `05_Backend_Schema.md` §5.2)
already exposes the three methods Dev A's pipeline needs. The minimal
contract sketched in the handoff (`speak` + `synthesize`) is a strict subset of
it — nothing to add.

```python
# src/jarvis/tts/base.py  (frozen — do not modify)
class TTSEngine(ABC):
    def synthesize(self, text: str) -> bytes: ...          # blocking, full WAV bytes
    def synthesize_stream(self, text: str) -> Generator[bytes, None, None]: ...  # per-sentence
    def speak(self, text: str) -> None: ...                # blocking, plays to default output
```

**Important difference from the sketched interface:** the handoff suggested a
constructor of `__init__(model_path, voice="en_US-lessac-medium")`. The real
implementation takes a **full path**, not a voice name + directory lookup. So
Dev A's pipeline instantiates the engine directly with the model path:

```python
from jarvis.tts import PiperTTSEngine

# voice model is downloaded by scripts/download_models.py to this location
tts = PiperTTSEngine("~/.jarvis/models/en_US-lessac-medium.onnx", speed=1.0, volume=0.85)
tts.speak("Hello from Jarvis.")          # blocking round-trip demo
# or, for the LLM sentence-streaming path:
for wav_chunk in tts.synthesize_stream(full_response_text):
    play(wav_chunk)
```

- `speed` ∈ [0.5, 2.0], `volume` ∈ [0.0, 1.0] (default 1.0 / 0.85).
- `synthesize()` returns raw **WAV bytes** (RIFF header + 16-bit mono PCM).
- `speak()` plays to the default output device via `sounddevice` and blocks
  until playback finishes — this is the method Dev A needs for the
  wake → STT → static-response → TTS round-trip demo.
- The voice model is **loaded lazily** on first synthesis; importing the
  module never pulls in `piper_tts`, so Dev A's import-time is unaffected.

---

## 2. Wake-word model — corrected URL, integrity pinned

The URL in `HANDOFF_M1_TO_DEV_B.md` §3B / §4
(`…/openwakeword/resources/models/hey_jarvis_v0.1.onnx` on raw GitHub)
**404s — it does not exist.** Verification on Dev B's machine confirmed the
openwakeword GitHub repo commits **no model binaries** (only source, docs, and
notebooks). Its `utils.download_models()` helper pulls the wake model from a
Hugging Face channel; the `resources/models/` path is the *local* destination
that helper fills in, not a git URL.

`scripts/download_models.py` was therefore reworked for the `hey_jarvis` entry:

- It fetches through openwakeword's own `download_models()` helper, then
  **relocates the produced `.onnx` to the exact filename Dev A loads**
  (`~/.jarvis/models/hey_jarvis_v0.1.onnx`).
- The locator is **name-gated** to only `*jarvis*` files. This matters because
  `~/.jarvis/models/` is *shared* with the Piper TTS voices (`en_US-*.onnx`);
  an unfiltered glob once copied a leftover Piper voice into the wake slot.
- The known-good SHA-256 (`94a13cfe…`) is **stamped and verified**. A
  re-download whose bytes don't match that hash is blocked and the bad file is
  removed, so Dev A always loads the exact model he tested against.

**Action for Dev A:** no code change on his side. His `WakeWordDetector`
auto-downloads the model if missing, and the install script now pre-provisions
it correctly for a fully offline setup. The one line to pass along: the wake
model is served by openwakeword's Hugging Face channel, not a raw GitHub URL.

---

## 3. Vosk model — extracted to the folder Dev A expects

`scripts/download_models.py` now downloads the `vosk-model-small-en-us-0.15`
zip and **extracts it into the folder** `~/.jarvis/models/vosk-model-small-en-us-0.15/`
that `VoskEngine(model_path=…)` expects (the handoff correctly flagged it's a
folder, not a single file). The SHA-256 is verified against the `.zip`.

---

## 4. Environment / dependency notes

- **Python 3.11** confirmed — matches `pyproject.toml` (`requires-python = ">=3.11"`).
  No Python 3.14 `av` bug on our side.
- **Dependencies:** `openwakeword==0.6.0`, `sounddevice`, `silero-vad`, and
  `faster-whisper` are already in base `pyproject.toml` deps. `piper-tts==1.9.0`
  and `llama-cpp-python` are in optional extras (`[voice]`, `[llm]`), not base
  deps — Dev A's pipeline importing TTS should install the `voice` extra.
  Dev A does **not** need to add `vosk`/`soundfile`/`openwakeword` to
  `pyproject.toml` for `openwakeword` (already present); `vosk` and
  `soundfile` should be added if his STT fallback path imports them, since they
  are not currently declared anywhere.

---

## 5. Branch / repo state (Dev B side)

- Dev B's changes are on branch **`feature/install-scripts`** (PR #1), currently
  with `scripts/download_models.py` modified and pending commit.
- Dev A's STT / Vosk / wake-word code is on **`develop`** and is **not yet in
  this working folder** — Dev B has only the handoff prose, not the source.
  When Dev A pushes to `develop`, Dev B will pull and re-run the reconciliation
  against the real files before the joint "Unit tests for STT + TTS" task.

---

## 6. Copy-paste prompt for Dev A's helper

> **Prompt for Dev A's Claude (read this in the repo root):**
>
> "I'm Dev A (Rox) on the Jarvis project (Milestone 1 — Voice Pipeline). Dev B
> (Dhanu) has completed his side of Milestone 1 — Piper TTS integration, the
> model downloader, and TTS unit tests. Read `RESPONSE_TO_DEV_A.md` at the
> repo root for the confirmed interface. Key points for my side:
>
> 1. **TTS:** import `PiperTTSEngine` from `jarvis.tts`. Construct it with a
>    **full model path**, not a voice name:
>    `PiperTTSEngine("~/.jarvis/models/en_US-lessac-medium.onnx")`.
>    Use `.speak(text)` for the blocking round-trip demo, and
>    `.synthesize_stream(text)` for the LLM sentence-streaming path. The frozen
>    ABC is `src/jarvis/tts/base.py` (§5.2) — do not modify it.
>
> 2. **Wake-word model:** the raw GitHub URL I had in my handoff
>    (`…/resources/models/hey_jarvis_v0.1.onnx`) 404s — openwakeword's repo has
>    no committed model binaries. The model comes via
>    `openwakeword.utils.download_models()` (Hugging Face channel). Dev B's
>    `scripts/download_models.py` now pre-provisions it to
>    `~/.jarvis/models/hey_jarvis_v0.1.onnx` with a stamped SHA-256
>    (`94a13cfe…`). My `WakeWordDetector` still auto-downloads if missing. No
>    change needed on my code, but confirm my detector's expected filename
>    matches `hey_jarvis_v0.1.onnx`.
>
> 3. **Vosk:** the downloader now extracts `vosk-model-small-en-us-0.15/` into
>    `~/.jarvis/models/` as a folder, matching what my `VoskEngine` expects.
>
> 4. **Remaining shared task:** 'Unit tests for STT + TTS' — TTS tests are done
>    (17 passing, `tests/unit/test_tts.py`). My STT tests are in
>    `tests/unit/test_stt.py`. Coordinate the joint pass so both suites are
>    green and CI is clean before we close the Milestone 1 exit criteria
>    (wake → STT → static response → TTS round-trip).
>
> All code stays 100% local (zero runtime network calls). Python 3.11.
> Use `PYTHONPATH=<repo>/src`."
