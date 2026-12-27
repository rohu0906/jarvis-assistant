"""
Audio capture module for Jarvis voice pipeline.

Records from the microphone and performs voice activity detection (VAD)
with Silero. Runs 100% offline:

- ``torch`` is imported lazily inside ``__init__`` (this module imports
  cleanly in environments without torch, e.g. Dev B's CI).
- Silero VAD is loaded from the ``silero-vad`` pip package's bundled data
  files via ``silero_vad.load_silero_vad(onnx=True)``. The package ships
  the ``.onnx`` checkpoint inside itself, so there is no ``torch.hub``
  download and no network access at runtime -- unlike the old
  ``torch.hub.load("snakers4/silero-vad")`` call.

``silero-vad`` is already declared in ``pyproject.toml`` (pinned 5.1.2;
the pip package bundles its own model files in every version).
"""

from pathlib import Path
from typing import Any

import numpy as np
import sounddevice as sd


class AudioCapture:
    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        device_index: int | None = None,
        vad_model_path: str | Path | None = None,
    ):
        self.sample_rate = sample_rate
        self.channels = channels
        self.device_index = device_index

        # Lazy, offline Silero VAD load (see module docstring).
        self.model, self.get_speech_timestamps = self._load_silero_vad(vad_model_path)

    @staticmethod
    def _load_silero_vad(vad_model_path: str | Path | None) -> tuple[Any, Any]:
        """Load Silero VAD + speech-timestamp helper, fully offline.

        Default: the ``silero-vad`` pip package's bundled ONNX checkpoint
        (loaded via the package itself; onnxruntime underneath, no torch
        needed at runtime). If ``vad_model_path`` points at an existing
        ``.jit`` checkpoint under e.g. ``~/.jarvis/models/``, torch is
        imported lazily here and the checkpoint is loaded with
        ``torch.jit.load`` -- still no network.
        """
        if vad_model_path is not None:
            path = Path(vad_model_path).expanduser()
            if path.exists() and path.suffix == ".jit":
                import torch  # lazy: only needed for the .jit path
                from silero_vad.utils_vad import get_speech_timestamps

                model = torch.jit.load(str(path)).eval()
                return model, get_speech_timestamps
            if path.exists() and path.suffix == ".onnx":
                from silero_vad.model import load_silero_vad

                # load_silero_vad(onnx=True) has no path argument; build
                # the wrapper directly so a vendored .onnx is honored.
                from silero_vad.utils_vad import OnnxWrapper, get_speech_timestamps

                return OnnxWrapper(str(path), force_onnx_cpu=True), get_speech_timestamps

        from silero_vad import get_speech_timestamps, load_silero_vad

        model = load_silero_vad(onnx=True)
        return model, get_speech_timestamps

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

    def filter_speech(self, audio: np.ndarray) -> np.ndarray:
        """Trim *audio* to the span that contains speech, using Silero VAD.

        Keeps everything from the FIRST speech start to the LAST speech end
        (internal pauses are preserved so word/phoneme continuity survives).
        If no speech is detected, returns the original audio unchanged.
        """
        timestamps = self.get_speech_timestamps(audio, self.model)
        if not timestamps:
            return audio
        start = int(timestamps[0]["start"])
        end = int(timestamps[-1]["end"])
        if start <= 0 and end >= len(audio):
            return audio
        return audio[start:end]

    def speech_detected(self, audio: np.ndarray) -> bool:
        """True if Silero VAD finds any speech segment in *audio*.

        Use this BEFORE handing audio to a small whisper model: transcribing
        pure silence makes whisper hallucinate short phrases (a quiet clip
        once came back as "Ciao!").
        """
        return self.has_speech(audio)
