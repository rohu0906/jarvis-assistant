"""
Wake-word detection module for Jarvis using OpenWakeWord.
Includes automatic audio gain normalization for low-volume microphones.
"""

import os
from pathlib import Path

import numpy as np

try:
    import openwakeword.utils
    from openwakeword.model import Model

    HAS_OPENWAKEWORD = True
except ImportError:
    HAS_OPENWAKEWORD = False


class WakeWordDetector:
    """
    Detects wake words in audio streams using OpenWakeWord.
    Ensures model files are stored locally in ~/.jarvis/models/ and loaded via absolute paths.
    """

    CHUNK_SIZE = 1280  # Required frame size for openwakeword (80ms @ 16kHz)

    def __init__(
        self,
        model_name: str = "hey_jarvis",
        threshold: float = 0.35,
        custom_model_path: Path | None = None,
    ) -> None:
        if not HAS_OPENWAKEWORD:
            raise ImportError("openwakeword not installed.")

        self.threshold = threshold
        self.model_name = model_name
        self.buffer = np.array([], dtype=np.float32)

        # Ensure ~/.jarvis/models exists
        model_dir = Path.home() / ".jarvis" / "models"
        model_dir.mkdir(parents=True, exist_ok=True)

        target_model_path = model_dir / f"{model_name}_v0.1.onnx"

        # If custom path is provided, use that
        if custom_model_path and Path(custom_model_path).exists():
            target_model_path = Path(custom_model_path)

        # If model doesn't exist locally, download it using openwakeword utils
        if not target_model_path.exists():
            try:
                openwakeword.utils.download_models()
                import site

                for site_dir in site.getsitepackages():
                    stock_path = (
                        Path(site_dir)
                        / "openwakeword"
                        / "resources"
                        / "models"
                        / f"{model_name}_v0.1.onnx"
                    )
                    if stock_path.exists():
                        target_model_path.write_bytes(stock_path.read_bytes())
                        break
            except Exception as e:
                print(f"Warning: Could not auto-download model: {e}")

        # Final check for model existence
        if target_model_path.exists():
            model_str = os.fspath(target_model_path.resolve())
            self.model = Model(wakeword_models=[model_str], inference_framework="onnx")
        else:
            self.model = Model(wakeword_models=[model_name], inference_framework="onnx")

    def _normalize_and_convert(self, audio: np.ndarray) -> np.ndarray:
        """
        Normalize float32 audio volume and convert to 16-bit PCM integer format.
        """
        if len(audio) == 0:
            return np.array([], dtype=np.int16)

        audio = audio.astype(np.float32)

        max_val = np.max(np.abs(audio))
        if max_val > 0.001:
            gain = 0.8 / max_val
            gain = min(gain, 10.0)
            audio = audio * gain

        audio_int16 = (audio * 32767.0).clip(-32768, 32767).astype(np.int16)
        return audio_int16

    def predict(self, audio_chunk: np.ndarray) -> dict[str, float]:
        """
        Process audio through rolling buffer, normalize volume, and run inference.
        Returns the maximum score seen for each model in this chunk.
        """
        self.buffer = np.append(self.buffer, audio_chunk)
        int_audio = self._normalize_and_convert(self.buffer)

        max_scores = {}
        processed_until = 0

        for i in range(0, len(int_audio) - self.CHUNK_SIZE + 1, self.CHUNK_SIZE):
            frame = int_audio[i : i + self.CHUNK_SIZE]
            preds = self.model.predict(frame)

            for name, score in preds.items():
                max_scores[name] = max(max_scores.get(name, 0.0), float(score))

            processed_until = i + self.CHUNK_SIZE

        self.buffer = self.buffer[processed_until:]

        return max_scores

    def is_detected(self, audio_chunk: np.ndarray) -> bool:
        """Check if any target wake word passed the threshold."""
        scores = self.predict(audio_chunk)
        return any(score >= self.threshold for score in scores.values())

    def reset(self) -> None:
        """Clear the audio buffer and model state."""
        self.buffer = np.array([], dtype=np.float32)
        self.model.reset()
