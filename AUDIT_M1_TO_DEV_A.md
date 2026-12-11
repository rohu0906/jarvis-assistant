# Milestone 1 Contract Audit — Dev B (Dhanu) → Dev A (Rox)

**Date:** 2026-12-11
**Scope:** Frozen-contract audit of the STT / wake-word modules Dev A merged into
`develop` (now on Dev B's `feature/install-scripts` via the M1 integration merge).
This is a review note, not a code change. Nothing here blocks the fact that
Milestone 1's exit criteria are met (19/19 tests pass; the live
wake → record → STT → TTS round-trip runs). The points below are about
**contract compliance before PR #1 merges**, so Milestone 2 integrates against
the agreed seams instead of ad-hoc ones.

---

## 1. Finding — STT does not implement the frozen §5.1 contract

`05_Backend_Schema.md` §5.1 defines the STT interface both developers code
against:

```python
# src/stt/base.py
@dataclass
class TranscriptResult:
    text: str
    confidence: float       # 0.0 – 1.0
    language: str
    duration_ms: int

class STTEngine(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult: ...
    @abstractmethod
    def transcribe_stream(self, audio_stream) -> TranscriptResult: ...
```

The merged implementation (`src/jarvis/stt/stt_engine.py`) diverges on every
axis:

| Aspect | Frozen §5.1 | Merged `stt_engine.py` |
|---|---|---|
| Base class | `STTEngine(ABC)` in `src/stt/base.py` | **No `base.py`; class is standalone** (`stt_engine.py:11`) |
| Input | `audio_bytes: bytes` (raw PCM) | `audio_path: str` — a **filesystem path** (`stt_engine.py:30`) |
| Return | `TranscriptResult` (text + confidence + language + duration) | bare `str` (`stt_engine.py:30,43`) |
| Streaming | `transcribe_stream(...)` required | **Not implemented** |
| `@abstractmethod` enforcement | Yes | No |

For comparison, the TTS side *does* follow the contract: `src/jarvis/tts/base.py`
implements §5.2 exactly (`synthesize`/`synthesize_stream`/`speak`, frozen,
"A codes against these signatures"). The parser side likewise has
`src/jarvis/parser/base.py` (§5.3). STT is the only module missing its ABC.

**Why it matters:** Milestone 2's Execution Engine glue (Dev B) will call STT.
If it codes to §5.1 (bytes in, `TranscriptResult` out), it will not type-match
the merged engine. The M1 round-trip passes only because Dev B's demo script
(`scripts/round_trip_demo.py`) was written to the *merged* signature — write a
WAV, pass the path, take the string — i.e. the demo adapted to the code, not the
code to the contract.

### Decision needed (pick one, together)

- **Option A (preferred): retrofit STT to §5.1.** Add `src/jarvis/stt/base.py`
  (`TranscriptResult` + `STTEngine` ABC), make `STTEngine` inherit it, change
  `transcribe` to accept raw PCM `bytes` + `sample_rate` and return
  `TranscriptResult`. Internally it keeps using faster-whisper/Vosk exactly as
  today — only the public seam changes. `VoskEngine` becomes the private
  fallback behind the same seam (or implements the ABC too).
- **Option B: amend §5.1** to the merged shape (path in, `str` out, no
  `TranscriptResult`). Only if both of us agree the bytes/`TranscriptResult`
  design is wrong. This must be a coordinated doc change — not a unilateral one.

Either way, please don't let PR #1 merge with the divergence silent: whichever
option we choose, M2 starts from the agreed seam.

---

## 2. Finding — duplicate / misplaced test file

There are now two STT test files:

- `tests/unit/test_stt.py` — the canonical unit tests (the 2 tests in the
  19-pass run).
- `tests/test_stt.py` — a manual demo **script** (not a unit test): it writes a
  `test.wav` into the current working directory, asserts nothing, and imports
  `soundfile` (`tests/test_stt.py:8`) — which is **not declared** in
  `pyproject.toml`, so it breaks a clean-environment run.

Please remove `tests/test_stt.py` (or move it to `scripts/` as a dev demo).
`tests/test_pipeline.py` is fine — it's the wake-word integration demo Dev B's
round-trip script reuses.

---

## 3. Finding — `AudioCapture` eager `torch` import + network model fetch

`src/jarvis/stt/audio_capture.py`:

- Line 8: `import torch` at module top — eager heavy import. The rest of the
  codebase treats heavy deps as lazy/optional (TTS, config, parser all import
  at call-site). Importing `jarvis.stt.audio_capture` therefore fails on any
  machine without torch, even if capture is never used.
- Lines 20–25: `torch.hub.load("snakers4/silero-vad", ...)` in `__init__` —
  this is a **network download** on first construction, which contradicts the
  100%-offline guarantee and makes `AudioCapture()` unusable offline before the
  model is cached.

Suggested fix (low risk): move the `import torch` and the `torch.hub.load`
inside `__init__` behind a lazy `_ensure_model()`, and load Silero from a
vendored local checkpoint under `~/.jarvis/models/` (the model downloader can
provision it) so construction never hits the network. Dev B's
`scripts/round_trip_demo.py` deliberately catches this and records with raw
`sounddevice` instead — production capture should follow the same offline rule.

---

## 4. Verified fine (no action)

- **`VoskEngine` model path agrees with the downloader.** `vosk_engine.py:21`
  resolves `Path.home() / ".jarvis" / "models/vosk-model-small-en-us-0.15"`,
  which is exactly the folder `scripts/download_models.py` extracts to. ✓
- **Wake-word path agrees.** `WakeWordDetector` loads
  `~/.jarvis/models/hey_jarvis_v0.1.onnx` with `inference_framework="onnx"`
  (`wake_word.py:45,74`), matching the downloader's integrity-pinned provision. ✓
- **`vosk` dependency:** Dev B added `vosk==0.3.45` to `pyproject.toml` base
  deps (it was missing; fresh clones hit `ModuleNotFoundError` at collection). ✓

---

## 5. Copy-paste prompt for Dev A's helper

> **Prompt for Dev A's Claude (read this in the repo root, then read
> `AUDIT_M1_TO_DEV_A.md`):**
>
> "I'm Dev A (Rox) on the Jarvis project (Milestone 1 — Voice Pipeline). Dev B
> (Dhanu) ran a frozen-contract audit and found the STT side diverges from
> `05_Backend_Schema.md` §5.1. Read `AUDIT_M1_TO_DEV_A.md` for the full findings
> with file:line evidence. Please:
>
> 1. **Retrofit STT to §5.1 (Option A):** create `src/jarvis/stt/base.py` with the
>    `TranscriptResult` dataclass and the `STTEngine` ABC exactly as frozen
>    (`transcribe(audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult`
>    and `transcribe_stream`). Make `src/jarvis/stt/stt_engine.py`'s `STTEngine`
>    inherit the ABC, accept raw PCM bytes, and return a `TranscriptResult`
>    (populate confidence/language/duration_ms sensibly; use 1.0/\"en\"/computed
>    duration if the backend doesn't supply them). Keep the faster-whisper +
>    Vosk-fallback internals. Have `VoskEngine` implement the same seam or sit
>    behind `STTEngine` as the fallback. Do NOT change the TTS or parser ABCs.
>
> 2. **Remove the stray script:** delete `tests/test_stt.py` (manual demo that
>    writes `test.wav` to CWD and imports undeclared `soundfile`). Keep
>    `tests/unit/test_stt.py` (canonical) and `tests/test_pipeline.py` (wake demo).
>
> 3. **Make `AudioCapture` offline + lazy:** in
>    `src/jarvis/stt/audio_capture.py`, remove the top-level `import torch`
>    (line 8); load torch lazily inside a helper. Replace
>    `torch.hub.load(\"snakers4/silero-vad\")` (network) with loading a vendored
>    Silero checkpoint from `~/.jarvis/models/` so construction never phones
>    home. If no checkpoint is present, raise a clear `FileNotFoundError`
>    telling the user to run `python scripts/download_models.py`.
>
> 4. **Verify (run on your machine, Git Bash):**
>    `python -m ruff check src/ tests/` → 0 errors;
>    `python -m pytest tests/unit/test_stt.py tests/unit/test_tts.py` → all pass;
>    `python scripts/round_trip_demo.py --skip-wake --echo` → still round-trips
>    (update the demo only if the STT seam changed its call shape).
>
> 5. Commit on `develop` with Conventional Commits, e.g.
>    `refactor(stt): implement frozen §5.1 TranscriptResult contract`,
>    `chore(audio): lazy-load torch and vendored Silero for offline capture`,
>    `test: remove stray tests/test_stt.py demo script`.
>
> All code stays 100% local (zero runtime network calls). Python 3.11.
> `from __future__ import annotations` on new modules; match the existing
> standalone-test style. Do not touch `HANDOFF_TO_NEW_SESSION.md`."
