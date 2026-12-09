"""
Piper TTS Engine implementation.

Wraps the piper-tts library to provide local, offline text-to-speech
synthesis. The Piper voice model is loaded lazily on first use and
cached for the lifetime of the engine instance.

All processing runs on the local machine; no network calls are made.
"""

from __future__ import annotations

import io
import logging
import re
import wave
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .base import TTSEngine

if TYPE_CHECKING:
    from piper_tts import PiperVoice

logger = logging.getLogger(__name__)

# Split on sentence-ending punctuation followed by whitespace.
# Keeps the punctuation attached to the sentence it ends.
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _audio_to_wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    """Convert a float32 mono audio array to WAV file bytes.

    Args:
        audio: Float32 samples in the range [-1.0, 1.0].
        sample_rate: Sample rate in Hz.

    Returns:
        Complete WAV file as bytes (RIFF header + PCM16 data).
    """
    pcm16 = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


class PiperTTSEngine(TTSEngine):
    """Piper-based local TTS engine.

    Loads a Piper voice model (ONNX) and synthesizes speech entirely
    on-device. Supports both blocking and sentence-streaming synthesis.

    The voice model is loaded lazily on first use to keep import time
    fast and allow the module to be imported without piper-tts installed.
    """

    def __init__(
        self,
        voice_model_path: str | Path,
        speed: float = 1.0,
        volume: float = 0.85,
    ) -> None:
        """Initialize the engine. The voice model is NOT loaded yet.

        Args:
            voice_model_path: Path to the ``.onnx`` Piper voice model
                (e.g. ``~/.jarvis/models/en_US-lessac-medium.onnx``).
            speed: Playback speed multiplier (0.5-2.0).
            volume: Output volume multiplier (0.0-1.0).

        Raises:
            ValueError: If speed or volume is outside the valid range.
        """
        self._model_path = Path(voice_model_path).expanduser()
        if not 0.5 <= speed <= 2.0:
            raise ValueError(f"speed must be in [0.5, 2.0], got {speed}")
        if not 0.0 <= volume <= 1.0:
            raise ValueError(f"volume must be in [0.0, 1.0], got {volume}")
        self._speed = speed
        self._volume = volume
        self._voice: PiperVoice | None = None
        self._sample_rate: int = 22050  # updated when model loads

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_loaded(self) -> PiperVoice:
        """Lazily load the Piper voice model on first use.

        Works with both the modern ``piper_tts`` package (>=1.4.2) and the
        legacy ``piper`` package (1.2.0); the modern name is preferred.

        Returns:
            The loaded PiperVoice instance.

        Raises:
            FileNotFoundError: If the model file does not exist.
        """
        if self._voice is None:
            if not self._model_path.exists():
                raise FileNotFoundError(
                    f"Piper voice model not found: {self._model_path}\n"
                    "Run: python scripts/download_models.py --preset minimal"
                )
            # Deferred, heavy import. The package was renamed piper -> piper_tts;
            # prefer the modern name, fall back to the legacy alias.
            try:
                import piper_tts as _piper_mod  # piper-tts >= 1.4.2
            except ModuleNotFoundError:  # pragma: no cover - legacy install
                import piper as _piper_mod  # type: ignore[no-redef]

            logger.info("Loading Piper voice model: %s", self._model_path)
            self._voice = _piper_mod.PiperVoice.load(str(self._model_path))
            self._sample_rate = int(self._voice.config.sample_rate)
            logger.info("Piper model loaded (sample_rate=%d Hz)", self._sample_rate)
        return self._voice

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        """Split *text* into sentences on ``. ! ?`` boundaries.

        The trailing punctuation stays with the sentence it belongs to.
        Empty or whitespace-only input returns an empty list.

        Args:
            text: The full text to split.

        Returns:
            A list of non-empty sentence strings.
        """
        stripped = text.strip()
        if not stripped:
            return []
        parts = _SENTENCE_RE.split(stripped)
        return [p for p in parts if p.strip()]

    def _piper_length_scale(self) -> float:
        """Map the config speed to Piper's length_scale parameter.

        A speed of 2.0 (twice as fast) maps to length_scale 0.5 (half
        the duration).
        """
        return 1.0 / self._speed

    def _render_chunks(self, text: str, length_scale: float) -> list[np.ndarray]:
        """Synthesize *text* and return a list of float32 mono audio arrays.

        Bridges the piper-tts API change:

        - Legacy (1.2.0): ``synthesize(text, length_scale=...)`` yields
          raw numpy arrays.
        - Modern (>=1.4.2): ``synthesize(text, SynthesisConfig(...))``
          yields ``AudioChunk`` objects; the float samples live on
          ``chunk.audio_float_array``.

        Volume is NOT applied here; call sites scale the arrays.

        Args:
            text: The sentence to synthesize.
            length_scale: Duration scale (1.0 = normal, 0.5 = 2x fast).

        Returns:
            A list of float32 arrays, one per synthesized chunk.
        """
        voice = self._ensure_loaded()

        # piper-tts >= 1.4.2: synthesize() takes a SynthesisConfig and yields
        # AudioChunk objects. Legacy 1.2.0: it takes a length_scale kwarg and
        # yields raw numpy arrays. The ModuleNotFoundError from the modern
        # import is the signal that we're on a legacy install.
        try:
            from piper_tts import SynthesisConfig

            generator = voice.synthesize(text, SynthesisConfig(length_scale=length_scale))
        except ModuleNotFoundError:  # pragma: no cover - legacy install
            # piper-tts 1.2.0 API: synthesize() took a length_scale kwarg and
            # yielded raw numpy arrays. mypy only sees the installed modern
            # signature, so this call is a flagged-but-correct legacy path.
            generator = voice.synthesize(text, length_scale=length_scale)  # type: ignore[call-arg]

        chunks: list[np.ndarray] = []
        for chunk in generator:
            # Modern chunks are AudioChunk; legacy chunks are numpy arrays.
            audio = getattr(chunk, "audio_float_array", None)
            if audio is None:
                audio = chunk
            chunks.append(np.asarray(audio, dtype=np.float32))
        return chunks

    # ------------------------------------------------------------------
    # TTSEngine contract (frozen per docs/05_Backend_Schema.md)
    # ------------------------------------------------------------------

    def synthesize(self, text: str) -> bytes:
        """Synthesize *text* and return the full WAV audio as bytes.

        Blocks until the entire utterance is rendered.

        Args:
            text: The sentence or paragraph to speak.

        Returns:
            Raw WAV file bytes (RIFF header + 16-bit PCM data).
            Returns an empty byte string if Piper produced no audio.
        """
        length_scale = self._piper_length_scale()
        chunks = [c * self._volume for c in self._render_chunks(text, length_scale)]
        if not chunks:
            logger.warning("synthesize: empty audio for text: %r", text[:80])
            return b""

        audio = np.concatenate(chunks)
        return _audio_to_wav_bytes(audio, self._sample_rate)

    def synthesize_stream(
        self,
        text: str,
    ) -> Generator[bytes, None, None]:
        """Yield WAV bytes one sentence at a time for low-latency playback.

        The input text is split into sentences and each sentence is
        synthesized independently. This lets the LLM pipeline start
        speaking the first sentence while the model is still
        generating the rest.

        Args:
            text: The full response text to synthesize.

        Yields:
            WAV audio bytes, one chunk per sentence.
        """
        for sentence in self._split_sentences(text):
            wav = self.synthesize(sentence)
            if wav:
                yield wav

    def speak(self, text: str) -> None:
        """Synthesize *text* and play it to the default audio output.

        Blocks until playback finishes.

        Args:
            text: The sentence or paragraph to speak aloud.
        """
        import sounddevice as sd  # deferred: not needed for synthesis-only tests

        length_scale = self._piper_length_scale()
        chunks = [c * self._volume for c in self._render_chunks(text, length_scale)]
        if not chunks:
            logger.warning("speak: nothing to play for text: %r", text[:80])
            return

        audio = np.concatenate(chunks)
        sd.play(audio, samplerate=self._sample_rate)
        sd.wait()
