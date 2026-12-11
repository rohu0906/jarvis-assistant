"""
Abstract base class and frozen contracts for the Intent Parser.

This contract is frozen per docs/05_Backend_Schema.md Section 5.3.
The Execution Engine (Dev A / Dev B) codes against these types; do NOT
change the enum members or dataclass fields without a coordinated update.

Resolution pipeline (see ``intent_parser.py``):
    1. Rule-based regex patterns        (fast, deterministic)
    2. rapidfuzz fuzzy app-name match   (tolerant to STT typos)
    3. spaCy NER entity extraction      (files, URLs, system targets)
    4. LLM fallback                    (ambiguous / free-form queries)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum


class IntentType(str, Enum):
    """Closed set of intent labels the Execution Engine understands.

    Subclasses ``str`` so values serialize cleanly to the SQLite
    ``commands.intent`` column and to JSON audit records.
    """

    OPEN_APP = "OPEN_APP"
    SEARCH_FILES = "SEARCH_FILES"
    SYSTEM_CTRL = "SYSTEM_CTRL"
    LLM_QUERY = "LLM_QUERY"
    PLUGIN = "PLUGIN"
    UNKNOWN = "UNKNOWN"


@dataclass
class ParsedIntent:
    """Structured result of running a transcript through the parser.

    Attributes:
        intent: The resolved :class:`IntentType`.
        entities: Free-form dict of extracted entities, e.g.
            ``{"app": "VS Code"}`` or ``{"query": "invoice pdf"}``.
        raw_text: The original transcript the parser was given.
        confidence: A value in ``[0.0, 1.0]``. ``1.0`` for exact rule
            matches, lower for fuzzy/NER/LLM-derived results.
        plugin_name: Set when ``intent == IntentType.PLUGIN`` to name the
            plugin that should handle the command; otherwise ``None``.
        source: Which pipeline stage produced the result —
            ``"regex"`` | ``"fuzzy"`` | ``"ner"`` | ``"llm"`` | ``"default"``.
    """

    intent: IntentType
    entities: dict = field(default_factory=dict)
    raw_text: str = ""
    confidence: float = 1.0
    plugin_name: str | None = None
    source: str = "default"


class IntentParser(ABC):
    """Abstract interface for all NLU back-ends."""

    @abstractmethod
    def parse(self, transcript: str) -> ParsedIntent:
        """Resolve *transcript* (STT output) into a :class:`ParsedIntent`.

        Args:
            transcript: Raw, untrimmed transcript text from the STT engine.

        Returns:
            A :class:`ParsedIntent` describing the detected intent and any
            extracted entities. Implementations must never raise on empty or
            nonsensical input; they should return a low-confidence
            ``UNKNOWN`` intent instead.
        """
        ...
