"""
Fallback STT engine for Jarvis using Vosk.

Lightweight, fast transcription for low-resource environments. Used when
``faster-whisper`` is unavailable or fails. The public seam follows the
frozen contract in ``05_Backend_Schema.md`` section 5.1 (see
``jarvis.stt.base``): raw PCM16 bytes in, ``TranscriptResult`` out.
"""

import json
import wave
from collections.abc import Iterable
from pathlib import Path

from vosk import KaldiRecognizer, Model

from jarvis.stt.base import STTEngine, TranscriptResult


class VoskEngine(STTEngine):
    def __init__(self, model_path: str = "models/vosk-model-small-en-us-0.15"):
        """
        Initialize the Vosk model.

        Looks for the model under ``~/.jarvis/<model_path>``. If the model
        directory does not exist, raises ``FileNotFoundError`` with
        instructions. ``scripts/download_models.py`` provisions this folder.
        """
        model_dir = Path.home() / ".jarvis" / model_path
        if not model_dir.exists():
            raise FileNotFoundError(
                f"Vosk model not found at {model_dir}. "
                "Download vosk-model-small-en-us-0.15 from "
                "https://alphacephei.com/vosk/models, unzip it, and place the "
                "folder under ~/.jarvis/models/."
            )

        self.model = Model(str(model_dir))

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        """Transcribe raw PCM16 mono audio bytes (see ``jarvis.stt.base``)."""
        if not audio_bytes:
            return TranscriptResult(text="", confidence=0.0, language="en", duration_ms=0)

        # Contract input is bare PCM16 (no WAV header). Vosk's KaldiRecognizer
        # consumes raw frames directly, so no wave.Reader is needed here.
        framerate = sample_rate or 16000
        rec = KaldiRecognizer(self.model, framerate)

        results = []
        frame_bytes = 8000  # 4000 PCM16 samples per chunk
        for offset in range(0, len(audio_bytes), frame_bytes):
            data = audio_bytes[offset : offset + frame_bytes]
            if rec.AcceptWaveform(data):
                jres = json.loads(rec.Result())
                results.append(jres.get("text", ""))

        final_res = json.loads(rec.FinalResult())
        results.append(final_res.get("text", ""))

        text = " ".join([r for r in results if r]).strip()
        duration_ms = int(len(audio_bytes) / (2 * framerate) * 1000) if framerate else 0
        confidence = 0.8 if text else 0.0
        return TranscriptResult(
            text=text, confidence=confidence, language="en", duration_ms=duration_ms
        )

    def transcribe_stream(self, audio_stream: Iterable[bytes]) -> TranscriptResult:
        """Buffer a real-time chunk generator, then transcribe it in one pass."""
        return self.transcribe(b"".join(audio_stream))

    def transcribe_file(self, audio_path: str | Path) -> TranscriptResult:
        """Convenience helper: read an on-disk WAV and transcribe its PCM data."""
        with wave.open(str(audio_path), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            return self.transcribe(pcm, wf.getframerate() or 16000)
