# TTS Module

**Location:** `src/jarvis/tts/`

The TTS module wraps [Piper TTS](https://github.com/ohf-voice/piper1-gpl) for fully offline, sentence-streaming text-to-speech synthesis.

## Files

| File | Purpose |
|---|---|
| `base.py` | `TTSEngine` — the frozen abstract base class. |
| `piper_engine.py` | `PiperTTSEngine` — the Piper-backed implementation. |

## `TTSEngine` (ABC)

```python
class TTSEngine(ABC):
    @abstractmethod
    def synthesize(self, text: str) -> bytes:
        """Synthesize `text` and return the full PCM byte stream."""

    @abstractmethod
    def synthesize_stream(self, text: str) -> Iterator[bytes]:
        """Yield sentence-level PCM chunks as they become available."""

    @abstractmethod
    def play(self, pcm: bytes) -> None:
        """Play a PCM byte stream via sounddevice."""

    @property
    @abstractmethod
    def sample_rate(self) -> int:
        """The output sample rate in Hz."""
```

## `PiperTTSEngine`

Key design points:

- **Lazy model loading.** The Piper `.onnx` model is loaded on first call to `synthesize` or `synthesize_stream`, not at construction time. This keeps the app startup fast.
- **Sentence-level streaming.** `synthesize_stream` splits input text on sentence boundaries (`.`, `!`, `?`, newline) and yields each sentence's PCM as soon as it is synthesised. The player can start the first sentence while the second is still being computed.
- **Playback.** `play()` uses `sounddevice.play()` with the configured sample rate and channel count.
- **Thread-safe.** An internal lock guards the model handle so concurrent `synthesize` calls don't race.

## Usage

```python
from jarvis.tts.piper_engine import PiperTTSEngine

engine = PiperTTSEngine(model_path="~/.jarvis/models/piper/en_US-lessac-medium.onnx")

# Full synthesis
pcm = engine.synthesize("Hello, I am Jarvis.")
engine.play(pcm)

# Streaming (start playback earlier)
for chunk in engine.synthesize_stream("This is a long response. It spans multiple sentences."):
    engine.play(chunk)
```

## Unit Tests

`tests/unit/test_tts.py` — 17 mock-based tests covering lazy loading, stream chunking, playback delegation, and error propagation. No real Piper model is required (all Piper calls are mocked).
