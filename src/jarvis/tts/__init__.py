"""
Jarvis TTS Module

Provides the abstract TTSEngine contract and the Piper-based implementation
for fully local, offline text-to-speech synthesis.
"""

from .base import TTSEngine
from .piper_engine import PiperTTSEngine

__all__ = [
    "PiperTTSEngine",
    "TTSEngine",
]
