"""
Database schema initialization for Jarvis.

Defines the SQLite schema with WAL journaling, foreign key enforcement and the
indexes used by the repository layer. Everything is local; no network access
is performed.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
from pathlib import Path

DB_PATH = Path.home() / ".jarvis" / "jarvis.db"

SCHEMA_SQL = """
-- Enable Write-Ahead Logging for better concurrency and crash safety
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- Schema version tracking
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Commands executed by Jarvis
CREATE TABLE IF NOT EXISTS commands (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT    NOT NULL,
    transcript      TEXT    NOT NULL,
    intent          TEXT    NOT NULL,
    entities        TEXT,
    handler         TEXT    NOT NULL,
    result_summary  TEXT,
    success         INTEGER NOT NULL DEFAULT 1,
    duration_ms     INTEGER,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Audit log for security tracking
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    command_id      INTEGER REFERENCES commands(id) ON DELETE SET NULL,
    action          TEXT    NOT NULL,
    detail          TEXT,
    risk_level      TEXT    NOT NULL DEFAULT 'LOW',
    blocked         INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Conversation history for context
CREATE TABLE IF NOT EXISTS conversation_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT    NOT NULL,
    role            TEXT    NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content         TEXT    NOT NULL,
    token_count     INTEGER,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Plugin state (key-value store per plugin)
CREATE TABLE IF NOT EXISTS plugin_state (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    plugin_name     TEXT    NOT NULL,
    key             TEXT    NOT NULL,
    value           TEXT,
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE(plugin_name, key)
);

-- Model registry
CREATE TABLE IF NOT EXISTS model_registry (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    model_type      TEXT    NOT NULL,
    model_name      TEXT    NOT NULL,
    file_path       TEXT    NOT NULL,
    sha256          TEXT    NOT NULL,
    size_bytes      INTEGER,
    downloaded_at   TEXT    NOT NULL DEFAULT (datetime('now')),
    is_active       INTEGER NOT NULL DEFAULT 1
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_commands_session    ON commands(session_id);
CREATE INDEX IF NOT EXISTS idx_commands_intent     ON commands(intent);
CREATE INDEX IF NOT EXISTS idx_commands_created    ON commands(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_command       ON audit_log(command_id);
CREATE INDEX IF NOT EXISTS idx_convo_session       ON conversation_history(session_id, created_at);
CREATE INDEX IF NOT EXISTS idx_plugin_state_name   ON plugin_state(plugin_name);
"""


def init_db() -> sqlite3.Connection:
    """
    Initialize the SQLite database at DB_PATH.

    Creates the parent directory, applies the schema, records the schema
    version and locks the database file down to owner-only permissions on
    POSIX systems.

    Returns:
        A configured sqlite3.Connection with row access by column name.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
    conn.commit()

    if os.name != "nt":
        with contextlib.suppress(OSError):
            os.chmod(DB_PATH, 0o600)

    return conn
