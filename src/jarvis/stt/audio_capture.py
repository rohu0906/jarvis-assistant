"""
Audio capture module for Jarvis voice pipeline.
Records from microphone and performs voice activity detection.
"""

import numpy as np
import sounddevice as sd
import torch


class AudioCapture:
    def __init__(
        self, sample_rate: int = 16000, channels: int = 1, device_index: int | None = None
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.device_index = device_index

        # Load Silero VAD model
        self.model, self.utils = torch.hub.load(
            repo_or_dir="snakers4/silero-vad",
            model="silero_vad",
            force_reload=False,
            onnx=False,
        )
        self.get_speech_timestamps = self.utils[0]

    def record(self, duration_seconds: float = 1.0) -> np.ndarray:
        """Record audio at strictly 16kHz."""
        try:
            target_sr = 16000
            recording = sd.rec(
                int(duration_seconds * target_sr),
                samplerate=target_sr,
                channels=self.channels,
                device=self.device_index,
                dtype="float32",
            )
            sd.wait()
        except Exception as e:
            print(f"Warning: Device {self.device_index} failed ({e}). Falling back to default.")
            recording = sd.rec(
                int(duration_seconds * self.sample_rate),
                samplerate=self.sample_rate,
                channels=self.channels,
                device=None,
                dtype="float32",
            )
            sd.wait()

        return recording.flatten()

    def has_speech(self, audio: np.ndarray) -> bool:
        """Return True if the audio contains speech."""
        timestamps = self.get_speech_timestamps(audio, self.model)
        return len(timestamps) > 0
