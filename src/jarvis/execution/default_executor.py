"""
Default command executor: the pipeline-facing object that turns a
:class:`~jarvis.parser.base.ParsedIntent` into a side-effect.

It composes the subsystem handlers (app launch, file search, system control)
and wraps each execution in the three cross-cutting concerns the orchestrator
owns, per ``05_Backend_Schema.md``:

- **Security gate** (``§6``) -- run before any OS call.
- **Audit log** (``§2``) -- write to ``commands`` + ``audit_log`` (Dev A's DB).
- **Timing** -- record ``duration_ms`` on the result.

Everything external is injected at construction (per ``§9``: no cross-module
imports; DI at startup) so this module stays importable and testable with none
of its collaborators present:

- ``security_check``: ``f(intent, config) -> (is_safe: bool, reason: str)``.
  Default is allow-all; wire it to ``sandbox.check_intent`` once the
  security module (Dev A, ``§6``) lands.
- ``command_repo`` / ``audit_repo``: Dev A's DB repositories (``§2``). Either
  may be ``None``; logging is skipped when absent (graceful degradation).
- ``handlers``: the subsystem :class:`CommandExecutor` instances.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, TypeAlias

from jarvis.parser.base import IntentType, ParsedIntent

from .app_launcher import AppLauncherExecutor
from .base import CommandExecutor, ExecutionResult
from .file_search import FileSearchExecutor
from .system_control import SystemControlExecutor

if TYPE_CHECKING:  # pragma: no cover - only for type annotations
    from jarvis.db.repositories import AuditRepository, CommandRepository


# security_check signature: (ParsedIntent, config dict) -> (is_safe, reason)
SecurityCheck: TypeAlias = "Callable[[ParsedIntent, dict], tuple[bool, str]]"


def _allow_all(intent: ParsedIntent, config: dict[str, Any]) -> tuple[bool, str]:
    """Default (no-op) security gate. Replace with ``sandbox.check_intent``."""
    return True, ""


def _risk_level(intent: ParsedIntent, blocked: bool) -> str:
    """A coarse, documented risk label for the audit log.

    The security module (``§6``) owns the authoritative taxonomy; this is only
    the executor's best-effort default when writing a command record.
    """
    if blocked:
        return "HIGH"
    if intent.intent is IntentType.SYSTEM_CTRL:
        return "MEDIUM"  # changes live system state (volume/brightness/etc)
    return "LOW"


class DefaultCommandExecutor(CommandExecutor):
    """Compose the M2 subsystems with security + audit + timing.

    ``LLM_QUERY`` (M3) and ``PLUGIN`` (M5) intents are not handled by any M2
    subsystem, so they return a clean "not ready yet" result rather than
    raising -- M2's scope is app launch, file search, and system control.
    """

    def __init__(
        self,
        handlers: list[CommandExecutor] | None = None,
        security_check: SecurityCheck | None = None,
        command_repo: CommandRepository | None = None,
        audit_repo: AuditRepository | None = None,
        config: dict[str, Any] | None = None,
        session_id: str = "default",
        record: bool = True,
    ) -> None:
        """
        Args:
            handlers: Subsystem executors. Defaults to the three M2
                subsystems (app, file search, system control).
            security_check: The ``§6`` gate callable. Defaults to allow-all.
            command_repo: Dev A's ``CommandRepository`` (or ``None``).
            audit_repo: Dev A's ``AuditRepository`` (or ``None``).
            config: The config dict passed to the security gate.
            session_id: Session id to stamp on command records.
            record: Whether to write to the DB at all (default True; pass
                False for hot paths / tests that don't want DB I/O).
        """
        self._handlers = handlers if handlers is not None else self._default_handlers()
        self._security = security_check or _allow_all
        self._command_repo = command_repo
        self._audit_repo = audit_repo
        self._config = config if config is not None else {}
        self._session_id = session_id
        self._record = record

    @staticmethod
    def _default_handlers() -> list[CommandExecutor]:
        return [
            AppLauncherExecutor(),
            FileSearchExecutor(),
            SystemControlExecutor(),
        ]

    # ------------------------------------------------------------------
    # CommandExecutor contract (§5.4)
    # ------------------------------------------------------------------

    def can_handle(self, intent: ParsedIntent) -> bool:
        """True when any subsystem claims the intent."""
        return any(h.can_handle(intent) for h in self._handlers)

    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        """Gate, delegate, time, and audit -- then return the result."""
        start = time.perf_counter()

        # 1. Security gate (must run before any OS side-effect).
        is_safe, reason = self._security(intent, self._config)
        security_blocked = not is_safe
        if security_blocked:
            result = ExecutionResult(
                success=False,
                response_text="That's not something I can do.",
                detail=reason,
            )
        # 2. Delegate to the first subsystem that claims the intent.
        else:
            result = self._dispatch(intent)

        # 3. Timing.
        result.duration_ms = int((time.perf_counter() - start) * 1000)

        # 4. Audit (graceful when the DB layer is absent).
        if self._record:
            self._log(intent, result, security_blocked)

        return result

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _dispatch(self, intent: ParsedIntent) -> ExecutionResult:
        for handler in self._handlers:
            if handler.can_handle(intent):
                return handler.execute(intent)

        # No M2 subsystem claims this intent (LLM_QUERY / PLUGIN / UNKNOWN /
        # a target we don't implement yet).
        if intent.intent is IntentType.LLM_QUERY:
            return ExecutionResult(
                success=False,
                response_text="I can't answer that yet -- that feature is coming later.",
                detail="LLM_QUERY not wired in M2",
            )
        if intent.intent is IntentType.PLUGIN:
            return ExecutionResult(
                success=False,
                response_text="I don't have that plugin available.",
                detail=f"PLUGIN {intent.plugin_name!r} not handled in M2",
            )
        return ExecutionResult(
            success=False,
            response_text=f"I'm not sure how to do that one ({intent.intent.value}).",
            detail=f"unhandled intent {intent.intent.value}",
        )

    def _log(self, intent: ParsedIntent, result: ExecutionResult, blocked: bool) -> None:
        """Write to ``commands`` + ``audit_log`` when the repos are available."""
        command_id: int | None = None
        if self._command_repo is not None:
            command_id = self._command_repo.insert(
                session_id=self._session_id,
                transcript=intent.raw_text,
                intent=intent.intent.value,
                entities=intent.entities,
                handler=self._handler_name(intent),
                result_summary=result.response_text,
                success=result.success,
                duration_ms=result.duration_ms,
            )
        if self._audit_repo is not None:
            self._audit_repo.log(
                command_id=command_id,
                action=intent.intent.value,
                detail=result.detail,
                risk_level=_risk_level(intent, blocked),
                blocked=blocked,
            )

    def _handler_name(self, intent: ParsedIntent) -> str:
        """Best-effort name of the subsystem that handled the intent."""
        for handler in self._handlers:
            if handler.can_handle(intent):
                return type(handler).__name__
        return "DefaultCommandExecutor"
