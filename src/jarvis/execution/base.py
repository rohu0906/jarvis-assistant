"""
Frozen Execution Engine interface.

Implements the contract defined in ``05_Backend_Schema.md`` section 5.4.
Do not change the signatures here without updating the schema doc and
notifying both developers -- the orchestrator and every subsystem handler
code against this seam.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from jarvis.parser.base import ParsedIntent


@dataclass
class ExecutionResult:
    """Outcome of executing a command.

    Attributes:
        success: Whether the side-effect ran without error.
        response_text: What Jarvis should say out loud. Kept short and
            natural -- TTS reads this verbatim.
        detail: Technical detail for the SQLite audit log (may be empty for
            user-facing success; the audit keeps the full command record).
        duration_ms: Wall-clock execution time in milliseconds.
    """

    success: bool
    response_text: str
    detail: str = ""
    duration_ms: int = 0


class CommandExecutor(ABC):
    """Abstract interface for all command-execution backends."""

    @abstractmethod
    def can_handle(self, intent: ParsedIntent) -> bool:
        """Return ``True`` if this executor handles *intent*."""
        ...

    @abstractmethod
    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        """Execute *intent* and return the result.

        Implementations must not raise for a well-formed intent they claim
        to handle; return a ``success=False`` result with a descriptive
        ``response_text`` instead.
        """
        ...
