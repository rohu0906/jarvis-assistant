"""
Abstract base class for TTS engines.

This contract is frozen per docs/05_Backend_Schema.md Section 5.2.
Developer A codes against these method signatures; do NOT change them.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Generator


class TTSEngine(ABC):
    """Abstract interface for all TTS backends."""

    @abstractmethod
    def synthesize(self, text: str) -> bytes:
        """Synthesize *text* and return the full WAV audio as bytes.

        This is a blocking call — it waits until the entire utterance is
        rendered before returning.

        Args:
            text: The sentence or paragraph to speak.

        Returns:
            Raw WAV file bytes (RIFF header + PCM data).
        """
        ...

    @abstractmethod
    def synthesize_stream(
        self,
        text: str,
    ) -> Generator[bytes, None, None]:
        """Synthesize *text* progressively, yielding WAV chunks per sentence.

        Sentence-level streaming lets the LLM pipeline start speaking the
        first sentence while the model is still generating the rest.

        Args:
            text: The full response text to synthesize.

        Yields:
            WAV audio bytes, one chunk per sentence (or punctuation break).
        """
        ...

    @abstractmethod
    def speak(self, text: str) -> None:
        """Synthesize *text* and play it to the default audio output device.

        Blocks until playback finishes.

        Args:
            text: The sentence or paragraph to speak aloud.
        """
        ...
