"""
Primary STT engine for Jarvis (faster-whisper) with Vosk fallback.

Public seam follows the frozen contract in ``05_Backend_Schema.md`` section
5.1 (see ``jarvis.stt.base``): raw PCM bytes in, ``TranscriptResult`` out.
The faster-whisper + Vosk internals are unchanged; only the seam moved
from file-path-in/text-out to bytes-in/``TranscriptResult``-out.
"""

import io
import wave
from collections.abc import Iterable
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from jarvis.stt.audio_capture import AudioCapture
from jarvis.stt.base import STTEngine as BaseSTTEngine
from jarvis.stt.base import TranscriptResult
from jarvis.stt.vosk_engine import VoskEngine


class STTEngine(BaseSTTEngine):
    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        use_fallback: bool = False,
        vosk_model_path: str = "models/vosk-model-small-en-us-0.15",
        language: str | None = "en",
        use_vad: bool = True,
        vad_model_path: str | None = None,
    ):
        """
        Initialize the Whisper model, optionally with Vosk fallback enabled.

        ``use_fallback=True`` makes Vosk the primary engine (low-resource
        mode). ``use_fallback=False`` tries Whisper first and only falls
        back to Vosk if Whisper fails *and* a Vosk model is available.

        ``language`` pins the transcription language. Tiny models auto-detect
        badly on short/noisy clips (they have hallucinated Turkish/Korean
        out of English audio). Default ``"en"``; pass ``None`` to let
        whisper auto-detect.
        """
        self.use_fallback = use_fallback
        self.language = language
        self.use_vad = use_vad
        self.whisper_model: WhisperModel | None = None
        try:
            self.whisper_model = WhisperModel(model_size, device=device, compute_type="int8")
        except Exception as e:
            print(f"Warning: Failed to load Whisper model ({e}). Forcing Vosk fallback.")
            self.use_fallback = True

        # Lazily created so constructing the engine without a Vosk model
        # present never fails.
        self._vosk_engine: VoskEngine | None = None
        self._vosk_model_path = vosk_model_path

        # VAD for filtering silence before transcription (optional, reduces
        # hallucinations on short/noisy clips with small models).
        self._vad: AudioCapture | None = None
        if self.use_vad:
            try:
                self._vad = AudioCapture(vad_model_path=vad_model_path)
            except Exception as e:
                print(f"Warning: VAD unavailable ({e}). Proceeding without VAD filtering.")
                self._vad = None

    @property
    def vosk_engine(self) -> VoskEngine | None:
        """Vosk fallback engine, created on first use (None if unavailable)."""
        if self._vosk_engine is None:
            try:
                self._vosk_engine = VoskEngine(self._vosk_model_path)
            except Exception as e:
                print(f"Warning: Vosk fallback unavailable: {e}")
                return None
        return self._vosk_engine

    # -- frozen §5.1 contract ---------------------------------------------------

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        """Transcribe raw PCM16 mono audio bytes. Blocking call."""
        if not audio_bytes:
            return TranscriptResult(text="", confidence=0.0, language="en", duration_ms=0)

        if self.use_fallback:
            vosk = self.vosk_engine
            if vosk is not None:
                try:
                    return vosk.transcribe(audio_bytes, sample_rate)
                except Exception as e:
                    print(f"Vosk fallback failed: {e}. Attempting primary engine.")

        if self.whisper_model is None:
            vosk = self.vosk_engine
            if vosk is not None:
                return vosk.transcribe(audio_bytes, sample_rate)
            raise RuntimeError("No STT engine available (Whisper failed to load, no Vosk model).")

        try:
            return self._transcribe_whisper(audio_bytes, sample_rate)
        except Exception as e:
            print(f"Primary STT failed ({e}), trying Vosk fallback...")
            vosk = self.vosk_engine
            if vosk is not None:
                return vosk.transcribe(audio_bytes, sample_rate)
            raise RuntimeError("All STT engines failed.") from e

    def transcribe_stream(self, audio_stream: Iterable[bytes]) -> TranscriptResult:
        """Buffer a real-time chunk generator, then transcribe it in one pass."""
        return self.transcribe(b"".join(audio_stream))

    # -- helpers ----------------------------------------------------------------

    def transcribe_file(self, audio_path: str | Path) -> TranscriptResult:
        """Convenience helper: read an on-disk WAV file and transcribe it."""
        with wave.open(str(audio_path), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            return self.transcribe(pcm, wf.getframerate() or 16000)

    def _transcribe_whisper(self, audio_bytes: bytes, sample_rate: int) -> TranscriptResult:
        """Run faster-whisper over in-memory PCM16 audio (no temp files)."""
        if self.whisper_model is None:  # guarded by caller; for type checkers
            raise RuntimeError("Whisper model not loaded.")

        pcm_int16 = np.frombuffer(audio_bytes, dtype=np.int16)
        audio_float32 = pcm_int16.astype(np.float32) / 32768.0

        # VAD: strip leading/trailing silence so small models don't
        # hallucinate on quiet segments.
        if self._vad is not None:
            if not self._vad.speech_detected(audio_float32):
                # No speech at all — return an empty result instead of letting
                # whisper hallucinate on pure silence (short quiet clips have
                # produced "Ciao!" and similar phantom words).
                duration_ms = int(len(pcm_int16) / sample_rate * 1000) if sample_rate else 0
                return TranscriptResult(
                    text="", confidence=0.0, language="en", duration_ms=duration_ms
                )
            audio_float32 = self._vad.filter_speech(audio_float32)
            pcm_int16 = (audio_float32 * 32767.0).astype(np.int16)

        # faster-whisper accepts a float32 numpy array directly, so feed it
        # the decoded samples instead of a file path (av/file-decoding path
        # only triggers for path/BytesIO inputs).
        audio_float32 = pcm_int16.astype(np.float32) / 32768.0

        # Pin the language (default "en"). Tiny models auto-detecting on
        # short clips produces cross-language hallucinations.
        transcribe_kwargs: dict[str, object] = {"beam_size": 5}
        if self.language is not None:
            transcribe_kwargs["language"] = self.language

        segments, info = self.whisper_model.transcribe(audio_float32, **transcribe_kwargs)  # type: ignore[call-arg]
        text = " ".join(segment.text for segment in segments).strip()

        # faster-whisper segment avg_logprob is a log-likelihood; map it to
        # a 0-1 confidence. Each segment carries its own value.
        segment_probs = [
            float(np.exp(segment.avg_logprob)) for segment in segments if segment.avg_logprob
        ]
        confidence = sum(segment_probs) / len(segment_probs) if segment_probs else 0.0

        duration_ms = int(len(pcm_int16) / sample_rate * 1000) if sample_rate else 0
        language = getattr(info, "language", None) or "en"
        return TranscriptResult(
            text=text, confidence=confidence, language=language, duration_ms=duration_ms
        )

    @staticmethod
    def _pcm_bytes_to_wav_bytes(pcm_bytes: bytes, sample_rate: int) -> bytes:
        """Wrap raw PCM16 mono bytes in a WAV container (kept for callers)."""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)
        return buf.getvalue()
