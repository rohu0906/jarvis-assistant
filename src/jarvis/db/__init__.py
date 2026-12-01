"""
Jarvis Database Module

Provides SQLite-based persistence for commands, audit logs, conversation history,
plugin state, and model registry. All data stays local; no network calls.
"""

from .schema import DB_PATH, init_db
from .repositories import (
    CommandRecord,
    CommandRepository,
    ConversationRepository,
    PluginRepository,
    AuditRepository,
)

__all__ = [
    "DB_PATH",
    "init_db",
    "CommandRecord",
    "CommandRepository",
    "ConversationRepository",
    "PluginRepository",
    "AuditRepository",
]