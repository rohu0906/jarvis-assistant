"""
Fallback STT engine for Jarvis using Vosk.
Lightweight, fast transcription for low-resource environments.
"""

import json
import wave
from pathlib import Path

from vosk import KaldiRecognizer, Model


class VoskEngine:
    def __init__(self, model_path: str = "models/vosk-model-small-en-us-0.15"):
        """
        Initialize Vosk model.
        Note: You must download a small Vosk model to ~/.jarvis/models/vosk/
        """
        model_dir = Path.home() / ".jarvis" / model_path
        if not model_dir.exists():
            raise FileNotFoundError(f"Vosk model not found at {model_dir}. Please download a small model.")

        self.model = Model(str(model_dir))

    def transcribe(self, audio_path: str) -> str:
        """Transcribe using Vosk."""
        with wave.open(audio_path, "rb") as wf:
            rec = KaldiRecognizer(self.model, wf.getframerate())

            results = []
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                if rec.AcceptWaveform(data):
                    jres = json.loads(rec.Result())
                    results.append(jres.get("text", ""))

            final_res = json.loads(rec.FinalResult())
            results.append(final_res.get("text", ""))

            return " ".join([r for r in results if r]).strip()