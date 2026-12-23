"""
Security Sandbox and Blocklist Management for Jarvis.

Provides validation of parsed intents against security policies,
including app blocklists, sensitive directory access prevention,
and dangerous shell command patterns. Logs all security-relevant
events to the SQLite audit log.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

from jarvis.db.repositories import AuditRepository
from jarvis.parser.base import IntentType, ParsedIntent


@dataclass
class SecurityPolicy:
    """Configurable security policy for command execution."""

    blocked_apps: set[str] = field(
        default_factory=lambda: {
            "regedit",
            "regedt32",
            "cmd.exe",
            "powershell.exe",
            "bash",
            "sh",
        }
    )
    blocked_patterns: list[str] = field(
        default_factory=lambda: [
            r"rm\s+-rf",
            r"del\s+/[fF]\s+/[sS]\s+/[qQ]",
            r"format\s+[a-zA-Z]:",
            r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:",  # Fork bomb
            r"drop\s+database",
            r"shutdown",
            r"reboot",
        ]
    )
    sensitive_paths: list[str] = field(
        default_factory=lambda: [
            r"C:\\Windows\\System32",
            r"C:\\Windows",
            r"/etc",
            r"/var/run",
            r"/boot",
            r"/root",
        ]
    )


class SecurityManager:
    """Manages security validation and audit logging for Jarvis commands."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        policy: SecurityPolicy | None = None,
    ):
        self.conn = conn
        self.audit_repo = AuditRepository(conn)
        self.policy = policy or SecurityPolicy()

    def check_intent(self, intent: ParsedIntent, command_id: int | None = None) -> tuple[bool, str]:
        """Validate if a ParsedIntent is safe to execute.

        Returns:
            A tuple of (is_safe, reason). If unsafe, logs a blocked audit entry.
        """
        is_safe, risk_level, reason = self._evaluate_intent(intent)

        # Log to audit trail
        action = f"INTENT_CHECK_{intent.intent.value}"
        detail = f"raw_text='{intent.raw_text}', reason='{reason}'"

        self.audit_repo.log(
            command_id=command_id,
            action=action,
            detail=detail,
            risk_level=risk_level,
            blocked=not is_safe,
        )

        return is_safe, reason

    def _evaluate_intent(self, intent: ParsedIntent) -> tuple[bool, str, str]:
        """Internal evaluation returning (is_safe, risk_level, reason)."""
        # 1. Check raw text against dangerous patterns
        for pattern in self.policy.blocked_patterns:
            if re.search(pattern, intent.raw_text, re.IGNORECASE):
                return False, "HIGH", f"Matches dangerous pattern: {pattern}"

        # 2. Intent-specific checks
        if intent.intent == IntentType.OPEN_APP:
            app_name = intent.entities.get("app", "").lower().strip()
            # Exact or word-boundary match only — "powershell.exe" shouldn't block "powershell"
            for blocked in self.policy.blocked_apps:
                b = blocked.lower()
                if app_name == b or re.search(rf"\b{re.escape(b)}\b", app_name):
                    return False, "HIGH", f"Application '{app_name}' is blocklisted"

        elif intent.intent == IntentType.SEARCH_FILES:
            query = intent.entities.get("query", "")
            for sensitive in self.policy.sensitive_paths:
                if re.search(sensitive, query, re.IGNORECASE):
                    return False, "MEDIUM", f"Query targets sensitive path: {sensitive}"

        elif intent.intent == IntentType.SYSTEM_CTRL:
            action = intent.entities.get("action", "").lower()
            if any(term in action for term in ["shutdown", "restart", "sleep", "lock"]):
                return True, "MEDIUM", "System power state change requested"

        return True, "LOW", "Safe"

    def log_execution(
        self,
        command_id: int | None,
        action: str,
        detail: str | None = None,
        success: bool = True,
    ) -> int:
        """Helper to log post-execution status to the audit trail."""
        risk_level = "LOW" if success else "MEDIUM"
        return self.audit_repo.log(
            command_id=command_id,
            action=action,
            detail=detail,
            risk_level=risk_level,
            blocked=not success,
        )
