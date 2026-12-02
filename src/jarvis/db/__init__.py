"""
Jarvis Database Module

Provides SQLite-based persistence for commands, audit logs, conversation history,
plugin state, and model registry. All data stays local; no network calls.
"""

from .schema import DB_PATH, init_db
from .repositories import (
    AuditRepository,
    CommandRecord,
    CommandRepository,
    ConversationRepository,
    PluginRepository,
)


__all__ = [
    "DB_PATH",
    "AuditRepository",
    "CommandRecord",
    "CommandRepository",
    "ConversationRepository",
    "PluginRepository",
    "init_db",
]
