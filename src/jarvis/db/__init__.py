"""
Jarvis Database Module

Provides SQLite-based persistence for commands, audit logs, conversation history,
plugin state, and model registry. All data stays local; no network calls.
"""

from .repositories import (
    AuditRepository,
    CommandRecord,
    CommandRepository,
    ConversationRepository,
    PluginRepository,
)
from .schema import DB_PATH, init_db


__all__ = [
    "AuditRepository",
    "CommandRecord",
    "CommandRepository",
    "ConversationRepository",
    "DB_PATH",
    "PluginRepository",
    "init_db",
]
