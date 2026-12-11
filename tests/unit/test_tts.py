#!/usr/bin/env python3
"""
Unit tests for the TTS module (PiperTTSEngine).

Follows the same standalone runner pattern as test_db.py — no pytest
required. Run with:  python tests/unit/test_tts.py

All Piper and sounddevice calls are mocked so the tests run without
the actual audio libraries or hardware.
"""

import io
import struct
import sys
import wave
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import numpy as np

# Add project root to path (same pattern as test_db.py)
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.tts.base import TTSEngine  # noqa: E402
from jarvis.tts.piper_engine import (  # noqa: E402
    PiperTTSEngine,
    _audio_to_wav_bytes,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fake_voice(sample_rate: int = 22050, num_chunks: int = 2) -> MagicMock:
    """Create a mock that behaves like PiperVoice without importing piper."""
    voice = MagicMock()
    # PiperVoice.synthesize returns a generator of np.ndarray[float32]
    samples = np.random.default_rng(42).uniform(-0.5, 0.5, size=(sample_rate,))
    half = sample_rate // 2
    all_chunks = [samples[:half], samples[half:]]

    def _fake_synthesize(text: str, *_args: object, **_kwargs: object) -> Iterator[np.ndarray]:
        """Return a fresh iterator on each call (mimics Piper's generator).

        Accepts a positional SynthesisConfig (piper-tts >= 1.4.2) or a
        length_scale kwarg (legacy 1.2.0) — both ignored in the mock.
        """
        return iter(all_chunks[:num_chunks])

    voice.synthesize.side_effect = _fake_synthesize
    voice.config.sample_rate = sample_rate
    return voice


def _assert_valid_wav(data: bytes, label: str = "") -> None:
    """Assert that *data* is a non-empty, parseable RIFF/WAVE blob."""
    assert len(data) > 44, f"{label}: WAV too short ({len(data)} bytes)"
    assert data[:4] == b"RIFF", f"{label}: missing RIFF header"
    assert data[8:12] == b"WAVE", f"{label}: missing WAVE format tag"
    # Should be readable by the wave module
    buf = io.BytesIO(data)
    with wave.open(buf) as wf:
        assert wf.getnchannels() == 1, f"{label}: expected mono"
        assert wf.getsampwidth() == 2, f"{label}: expected 16-bit"
        assert wf.getnframes() > 0, f"{label}: zero frames"


def _fake_piper_module() -> ModuleType:
    """Return a mock piper module that can be injected into sys.modules."""
    fake_mod = ModuleType("piper")
    fake_mod.PiperVoice = MagicMock()
    return fake_mod


def _fake_sounddevice_module() -> ModuleType:
    """Return a mock sounddevice module that can be injected into sys.modules."""
    fake_mod = ModuleType("sounddevice")
    fake_mod.play = MagicMock()
    fake_mod.wait = MagicMock()
    return fake_mod


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_inherits_from_tts_engine():
    """PiperTTSEngine must implement the frozen TTSEngine ABC."""
    assert issubclass(PiperTTSEngine, TTSEngine)
    for method in ("synthesize", "synthesize_stream", "speak"):
        assert hasattr(PiperTTSEngine, method), f"missing {method}"
    print("  inherits_from_tts_engine passed")


def test_constructor_rejects_invalid_speed():
    """Speed outside [0.5, 2.0] must raise ValueError."""
    for bad in (0.4, 2.5, 0.0, -1):
        try:
            PiperTTSEngine("/tmp/fake.onnx", speed=bad)
            raise AssertionError(f"speed={bad} should raise ValueError")
        except ValueError:
            pass
    print("  constructor_rejects_invalid_speed passed")


def test_constructor_rejects_invalid_volume():
    """Volume outside [0.0, 1.0] must raise ValueError."""
    for bad in (1.5, -0.1):
        try:
            PiperTTSEngine("/tmp/fake.onnx", volume=bad)
            raise AssertionError(f"volume={bad} should raise ValueError")
        except ValueError:
            pass
    print("  constructor_rejects_invalid_volume passed")


def test_constructor_valid_params():
    """Default and valid params should construct cleanly without loading the model."""
    eng = PiperTTSEngine("/tmp/fake.onnx")
    assert eng._voice is None, "model must not be loaded at construction"
    assert eng._speed == 1.0
    assert eng._volume == 0.85

    eng2 = PiperTTSEngine("/tmp/fake.onnx", speed=0.5, volume=1.0)
    assert eng2._speed == 0.5
    assert eng2._volume == 1.0
    print("  constructor_valid_params passed")


def test_audio_to_wav_bytes_produces_valid_wav():
    """_audio_to_wav_bytes should return a parseable RIFF/WAVE blob."""
    audio = np.random.default_rng(0).uniform(-0.5, 0.5, size=22050).astype(np.float32)
    wav = _audio_to_wav_bytes(audio, 22050)
    _assert_valid_wav(wav, "audio_to_wav")
    print("  audio_to_wav_bytes_produces_valid_wav passed")


def test_audio_to_wav_bytes_clamps_overflow():
    """Values outside [-1.0, 1.0] must be clamped to 16-bit PCM range."""
    audio = np.array([1.5, -2.0, 0.0], dtype=np.float32)
    wav = _audio_to_wav_bytes(audio, 8000)
    with wave.open(io.BytesIO(wav), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    # 16-bit signed: after clip to [-1.0, 1.0] and *32767:
    #   1.5 -> 1.0 -> 32767 (max int16)
    #  -2.0 -> -1.0 -> -32767 (min int16 is -32768 but -1.0*32767=-32767)
    assert struct.unpack_from("<h", frames, 0)[0] == 32767
    assert struct.unpack_from("<h", frames, 2)[0] == -32767
    print("  audio_to_wav_bytes_clamps_overflow passed")


def test_split_sentences():
    """Sentence splitter edge cases."""
    eng = PiperTTSEngine("/tmp/fake.onnx")
    assert eng._split_sentences("") == []
    assert eng._split_sentences("   ") == []
    assert eng._split_sentences("Hello.") == ["Hello."]
    assert eng._split_sentences("Hello. World!") == ["Hello.", "World!"]
    assert eng._split_sentences("One. Two. Three.") == ["One.", "Two.", "Three."]
    # No punctuation — entire string is one chunk
    assert eng._split_sentences("no punctuation here") == ["no punctuation here"]
    # Multiple exclamation/question marks
    assert eng._split_sentences("Really?! What?") == ["Really?!", "What?"]
    print("  split_sentences passed")


def test_piper_length_scale_mapping():
    """speed=1.0 -> 1.0, speed=2.0 -> 0.5, speed=0.5 -> 2.0."""
    eng = PiperTTSEngine("/tmp/fake.onnx", speed=1.0)
    assert eng._piper_length_scale() == 1.0
    eng2 = PiperTTSEngine("/tmp/fake.onnx", speed=2.0)
    assert abs(eng2._piper_length_scale() - 0.5) < 1e-9
    eng3 = PiperTTSEngine("/tmp/fake.onnx", speed=0.5)
    assert abs(eng3._piper_length_scale() - 2.0) < 1e-9
    print("  piper_length_scale_mapping passed")


def test_synthesize_returns_valid_wav():
    """synthesize() must return a parseable WAV byte blob when Piper works."""
    fake_voice = _make_fake_voice()
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice  # inject mock to skip _ensure_loaded

    wav = eng.synthesize("Hello world.")
    _assert_valid_wav(wav, "synthesize")

    # Piper was called with the right args
    fake_voice.synthesize.assert_called_once()
    call_args = fake_voice.synthesize.call_args
    assert call_args[0][0] == "Hello world."
    print("  synthesize_returns_valid_wav passed")


def test_synthesize_empty_audio_returns_empty_bytes():
    """If Piper returns no chunks, synthesize() should return b''."""
    fake_voice = MagicMock()
    fake_voice.synthesize.return_value = iter([])
    fake_voice.config.sample_rate = 22050
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    assert eng.synthesize("empty") == b""
    print("  synthesize_empty_audio_returns_empty_bytes passed")


def test_synthesize_stream_multiple_sentences():
    """Multi-sentence text should yield one WAV chunk per sentence."""
    fake_voice = _make_fake_voice(num_chunks=2)
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    result = list(eng.synthesize_stream("First sentence. Second sentence. Third?"))
    # 3 sentences -> 3 calls to synthesize
    assert len(result) == 3, f"expected 3 chunks, got {len(result)}"
    for i, chunk in enumerate(result):
        _assert_valid_wav(chunk, f"stream chunk {i}")
    print("  synthesize_stream_multiple_sentences passed")


def test_synthesize_stream_single_sentence():
    """A single sentence with no internal breaks yields exactly 1 chunk."""
    fake_voice = _make_fake_voice(num_chunks=1)
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    result = list(eng.synthesize_stream("Just one sentence."))
    assert len(result) == 1
    _assert_valid_wav(result[0], "stream single")
    print("  synthesize_stream_single_sentence passed")


def test_synthesize_stream_empty_text():
    """Empty or whitespace text should yield zero chunks."""
    fake_voice = _make_fake_voice()
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    assert list(eng.synthesize_stream("")) == []
    assert list(eng.synthesize_stream("   ")) == []
    print("  synthesize_stream_empty_text passed")


def test_ensure_loaded_raises_for_missing_model():
    """_ensure_loaded must raise FileNotFoundError when model is absent."""
    eng = PiperTTSEngine("/tmp/nonexistent_model_zzz.onnx")
    # No patching needed: _ensure_loaded checks path.exists() first,
    # so it raises before ever importing piper.
    try:
        eng._ensure_loaded()
        raise AssertionError("should have raised FileNotFoundError")
    except FileNotFoundError:
        pass
    print("  ensure_loaded_raises_for_missing_model passed")


def test_speak_calls_sounddevice():
    """speak() must call sounddevice.play and sounddevice.wait."""
    fake_voice = _make_fake_voice()
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    fake_sd = _fake_sounddevice_module()
    old_sd = sys.modules.get("sounddevice")
    sys.modules["sounddevice"] = fake_sd
    try:
        eng.speak("Testing playback.")
        fake_sd.play.assert_called_once()
        play_args = fake_sd.play.call_args
        audio_arg = play_args[0][0] if play_args[0] else play_args[1].get("buffer")
        assert isinstance(audio_arg, np.ndarray), "play should receive a numpy array"
        fake_sd.wait.assert_called_once()
    finally:
        if old_sd is not None:
            sys.modules["sounddevice"] = old_sd
        else:
            del sys.modules["sounddevice"]
    print("  speak_calls_sounddevice passed")


def test_speak_empty_audio_skips_playback():
    """If Piper returns no chunks, speak() should not call sounddevice."""
    fake_voice = MagicMock()
    fake_voice.synthesize.return_value = iter([])
    fake_voice.config.sample_rate = 22050
    eng = PiperTTSEngine("/tmp/fake.onnx")
    eng._voice = fake_voice

    fake_sd = _fake_sounddevice_module()
    old_sd = sys.modules.get("sounddevice")
    sys.modules["sounddevice"] = fake_sd
    try:
        eng.speak("nothing")
        fake_sd.play.assert_not_called()
    finally:
        if old_sd is not None:
            sys.modules["sounddevice"] = old_sd
        else:
            del sys.modules["sounddevice"]
    print("  speak_empty_audio_skips_playback passed")


def test_lazy_loading():
    """Voice model must be loaded on first _ensure_loaded, not at __init__."""
    fake_voice = _make_fake_voice()
    eng = PiperTTSEngine("/tmp/fake.onnx")
    # Make the model path exist by creating a temp file (cross-platform)
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".onnx", delete=False) as tmp:
        fake_model_path = Path(tmp.name)
        fake_model_path.write_bytes(b"fake")
    eng._model_path = fake_model_path

    fake_piper = _fake_piper_module()
    fake_piper.PiperVoice.load.return_value = fake_voice
    # Pre-seed BOTH module names so _ensure_loaded's `import piper_tts`
    # resolves to the fake whether or not the real package is installed
    # (piper-tts >= 1.4.2 is "piper_tts"; legacy 1.2.0 is "piper").
    old_mods = {k: sys.modules.get(k) for k in ("piper_tts", "piper")}
    sys.modules["piper_tts"] = fake_piper
    sys.modules["piper"] = fake_piper
    try:
        loaded = eng._ensure_loaded()
        assert loaded is fake_voice
        assert eng._voice is not None
        fake_piper.PiperVoice.load.assert_called_once()
        # Second call should not re-load
        eng._ensure_loaded()
        fake_piper.PiperVoice.load.assert_called_once()
    finally:
        for k, v in old_mods.items():
            if v is not None:
                sys.modules[k] = v
            else:
                sys.modules.pop(k, None)
        fake_model_path.unlink(missing_ok=True)
    print("  lazy_loading passed")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def main():
    tests = [
        test_inherits_from_tts_engine,
        test_constructor_rejects_invalid_speed,
        test_constructor_rejects_invalid_volume,
        test_constructor_valid_params,
        test_audio_to_wav_bytes_produces_valid_wav,
        test_audio_to_wav_bytes_clamps_overflow,
        test_split_sentences,
        test_piper_length_scale_mapping,
        test_synthesize_returns_valid_wav,
        test_synthesize_empty_audio_returns_empty_bytes,
        test_synthesize_stream_multiple_sentences,
        test_synthesize_stream_single_sentence,
        test_synthesize_stream_empty_text,
        test_ensure_loaded_raises_for_missing_model,
        test_speak_calls_sounddevice,
        test_speak_empty_audio_skips_playback,
        test_lazy_loading,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} TTS tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
