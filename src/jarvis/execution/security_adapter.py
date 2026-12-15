"""
Security adapter: bridges SecurityManager into DefaultCommandExecutor's security_check seam.

The executor's seam:  security_check(intent, config) -> (bool, str)
SecurityManager API: check_intent(intent, command_id) -> (bool, str)

This adapter wraps a SecurityManager instance and adapts the signature.
Since command_id is only known after the command row is inserted,
the pre-check passes command_id=None (Dev A's AuditRepository supports
ON DELETE SET NULL on the command_id FK).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from jarvis.parser.base import ParsedIntent

if TYPE_CHECKING:
    from jarvis.security.security_manager import SecurityManager


def make_security_check(
    security_manager: SecurityManager,
) -> Callable[[ParsedIntent, dict[str, Any]], tuple[bool, str]]:
    """
    Build a security_check callable for DefaultCommandExecutor.

    Args:
        security_manager: Configured SecurityManager instance.

    Returns:
        A callable matching the executor's expected signature:
        (intent: ParsedIntent, config: dict) -> (is_safe: bool, reason: str)
    """

    def security_check(
        intent: ParsedIntent,
        config: dict[str, Any],
    ) -> tuple[bool, str]:
        # command_id is not yet known at pre-check time; pass None.
        # Dev A's AuditRepository.log handles None via ON DELETE SET NULL.
        return security_manager.check_intent(intent, command_id=None)

    return security_check
