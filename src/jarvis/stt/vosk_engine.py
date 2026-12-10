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

        Looks for the model under ~/.jarvis/<model_path>. If the model directory
        does not exist, raises FileNotFoundError with instructions.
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

    def transcribe(self, audio_path: str) -> str:
        """Transcribe a WAV file using Vosk. Returns the transcribed text."""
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
