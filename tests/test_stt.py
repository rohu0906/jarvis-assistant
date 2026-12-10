"""
Test script for STT engine.
"""

import os

import numpy as np
import soundfile as sf

from jarvis.stt.stt_engine import STTEngine


def test_stt():
    print("Initializing STT Engine (this may take a moment to load the model)...")
    engine = STTEngine(model_size="tiny")

    # Create a dummy audio file for testing (silent for now)
    dummy_audio = np.zeros(16000 * 2, dtype=np.float32)
    sf.write("test.wav", dummy_audio, 16000)

    print("Transcribing...")
    text = engine.transcribe("test.wav")
    print(f"Transcription: '{text}'")

    if os.path.exists("test.wav"):
        os.remove("test.wav")


if __name__ == "__main__":
    test_stt()
