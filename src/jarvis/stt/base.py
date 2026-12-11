"""
Frozen STT engine interface.

Implements the contract defined in ``05_Backend_Schema.md`` section 5.1.
Do not change the signatures here without updating the schema doc and
notifying both developers -- the execution pipeline codes against this seam.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass
class TranscriptResult:
    text: str
    confidence: float  # 0.0 - 1.0
    language: str
    duration_ms: int


class STTEngine(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        """Transcribe raw PCM audio bytes. Blocking call."""
        ...

    @abstractmethod
    def transcribe_stream(self, audio_stream: Iterable[bytes]) -> TranscriptResult:
        """Transcribe from a real-time audio generator (for streaming STT)."""
        ...
