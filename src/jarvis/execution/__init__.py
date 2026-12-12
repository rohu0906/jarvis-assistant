"""
Jarvis Execution Engine (Milestone 2).

Turns a :class:`~jarvis.parser.base.ParsedIntent` into a real side-effect on
the user's machine and back with an :class:`ExecutionResult`.

The public seam is the frozen ``CommandExecutor`` ABC in :mod:`base`; the
concrete, pipeline-facing object is :class:`DefaultCommandExecutor`, which
delegates to the subsystem handlers and wires in the security gate and the
SQLite audit log.
"""

from .base import CommandExecutor, ExecutionResult
from .default_executor import DefaultCommandExecutor

__all__ = [
    "CommandExecutor",
    "DefaultCommandExecutor",
    "ExecutionResult",
]
