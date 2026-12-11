"""
Unit tests for Jarvis STT engine (frozen contract: 05_Backend_Schema.md s5.1).

Runs without a microphone, GPU, torch, or a Vosk model. The real engines
are replaced with fakes; only the public seam is exercised:

    transcribe(audio_bytes: bytes, sample_rate: int) -> TranscriptResult
    transcribe_stream(audio_stream) -> TranscriptResult
"""

import wave
from dataclasses import is_dataclass

import pytest

from jarvis.stt.base import STTEngine, TranscriptResult
from jarvis.stt.stt_engine import STTEngine as WhisperSTTEngine
from jarvis.stt.vosk_engine import VoskEngine


def test_engine_implements_frozen_contract():
    """STTEngine (whisper) and VoskEngine must satisfy the s5.1 ABC."""
    assert issubclass(WhisperSTTEngine, STTEngine)
    assert issubclass(VoskEngine, STTEngine)
    assert is_dataclass(TranscriptResult)


def _pcm16_silence(seconds: float = 1.0, sample_rate: int = 16000) -> bytes:
    """Raw PCM16 mono silence (what AudioCapture hands to STT)."""
    return b"\x00\x00" * int(seconds * sample_rate)


class _FakeVosk(STTEngine):
    """Stand-in Vosk engine: returns a fixed transcript, records its input."""

    last_bytes: bytes | None = None

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        type(self).last_bytes = audio_bytes
        assert sample_rate == 16000
        return TranscriptResult(
            text="hello jarvis", confidence=0.9, language="en", duration_ms=1000
        )

    def transcribe_stream(self, audio_stream) -> TranscriptResult:
        return self.transcribe(b"".join(audio_stream))


def test_whisper_engine_with_fallback_returns_transcript_result():
    """Bytes in -> TranscriptResult out, via the Vosk fallback path."""
    engine = WhisperSTTEngine.__new__(WhisperSTTEngine)
    engine.use_fallback = True
    engine.whisper_model = None
    engine._vosk_engine = _FakeVosk()
    engine._vosk_model_path = "unused"

    result = engine.transcribe(_pcm16_silence())

    assert isinstance(result, TranscriptResult)
    assert result.text == "hello jarvis"
    assert result.language == "en"
    assert _FakeVosk.last_bytes == _pcm16_silence()


def test_transcribe_stream_buffers_chunks():
    """transcribe_stream joins the chunk generator, then transcribes once."""
    engine = WhisperSTTEngine.__new__(WhisperSTTEngine)
    engine.use_fallback = True
    engine.whisper_model = None
    engine._vosk_engine = _FakeVosk()
    engine._vosk_model_path = "unused"

    chunks = [_pcm16_silence(0.5), _pcm16_silence(0.5)]
    result = engine.transcribe_stream(iter(chunks))

    assert isinstance(result, TranscriptResult)
    assert _FakeVosk.last_bytes == b"".join(chunks)


def test_empty_audio_returns_empty_transcript():
    """Empty bytes short-circuit to an empty TranscriptResult (no engine hit)."""
    engine = WhisperSTTEngine.__new__(WhisperSTTEngine)
    engine.use_fallback = False
    engine.whisper_model = None
    engine._vosk_engine = None
    engine._vosk_model_path = "unused"

    result = engine.transcribe(b"")

    assert result == TranscriptResult(text="", confidence=0.0, language="en", duration_ms=0)


def test_engine_initialization():
    """WhisperSTTEngine constructs without a Vosk model present (lazy fallback)."""
    engine = WhisperSTTEngine(model_size="tiny", use_fallback=False)
    assert engine is not None
    assert engine._vosk_engine is None  # created lazily, only when needed


def test_transcribe_file_helper(tmp_path):
    """transcribe_file reads a WAV from disk and returns a TranscriptResult."""
    wav_path = tmp_path / "dummy.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(16000)
        wf.writeframes(_pcm16_silence())

    engine = WhisperSTTEngine.__new__(WhisperSTTEngine)
    engine.use_fallback = True
    engine.whisper_model = None
    engine._vosk_engine = _FakeVosk()
    engine._vosk_model_path = "unused"

    result = engine.transcribe_file(wav_path)

    assert isinstance(result, TranscriptResult)
    assert result.duration_ms == 1000


def test_real_engine_on_silence_is_best_effort():
    """If Whisper loads, silence transcribes to some TranscriptResult.

    Skipped on environments where the Whisper/av stack cannot run
    (e.g. Python 3.14 + PyAV mismatch seen locally) -- the fake-engine
    tests above cover the contract regardless.
    """
    try:
        engine = WhisperSTTEngine(model_size="tiny", use_fallback=False)
        result = engine.transcribe(_pcm16_silence())
    except Exception as e:  # model download / av / device issues
        pytest.skip(f"real Whisper unavailable here: {e}")

    assert isinstance(result, TranscriptResult)
    assert isinstance(result.text, str)
