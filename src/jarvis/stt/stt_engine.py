"""
STT engine for Jarvis using faster-whisper with Vosk fallback.
Transcribes audio into text locally.
"""

from faster_whisper import WhisperModel

from jarvis.stt.vosk_engine import VoskEngine


class STTEngine:
    def __init__(self, model_size: str = "tiny", device: str = "cpu", use_fallback: bool = False):
        """
        Initialize the Whisper model with optional Vosk fallback.
        """
        self.use_fallback = use_fallback
        try:
            self.whisper_model = WhisperModel(model_size, device=device, compute_type="int8")
        except Exception as e:
            print(f"Warning: Failed to load Whisper model ({e}). Forcing Vosk fallback.")
            self.use_fallback = True

        self.vosk_engine = None
        if self.use_fallback:
            try:
                self.vosk_engine = VoskEngine()
            except Exception as e:
                print(f"Warning: Vosk fallback engine could not be initialized: {e}")

    def transcribe(self, audio_path: str) -> str:
        """
        Transcribe the audio file using Whisper, with Vosk fallback.
        """
        if self.use_fallback and self.vosk_engine:
            try:
                return self.vosk_engine.transcribe(audio_path)
            except Exception as e:
                print(f"Vosk fallback failed: {e}. Attempting primary engine.")

        try:
            segments, _ = self.whisper_model.transcribe(audio_path, beam_size=5)
            text = " ".join([segment.text for segment in segments])
            return text.strip()
        except Exception as e:
            print(f"Primary STT failed ({e}), trying Vosk fallback...")
            if self.vosk_engine:
                return self.vosk_engine.transcribe(audio_path)
            raise RuntimeError("All STT engines failed.") from e
