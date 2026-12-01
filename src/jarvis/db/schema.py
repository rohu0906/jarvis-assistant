"""
Database Schema Initialization

Implements the SQLite schema for Jarvis with WAL mode, foreign keys, and
comprehensive indexes. All database operations are local.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
import os
from typing import Optional

# Public constant: path to the database file
DB_PATH = Path.home() / ".jarvis" / "jarvis.db"

# The complete SQL schema definition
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
    Initialize the SQLite database.

    Creates the database directory if needed, sets up the schema with
    Write-Ahead Logging mode and foreign key enforcement, and creates
    all required indexes.

    The database file is created with restrictive permissions (600) on
    POSIX systems to prevent unauthorized access.

    Returns:
        sqlite3.Connection: A configured SQLite connection.

    Example:
        >>> conn = init_db()
        >>> repo = CommandRepository(conn)
        >>> repo.insert(...)
    """
    # Create parent directory if it doesn't exist
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Connect to database (check_same_thread=False allows multiple threads)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    # Execute the complete schema
    conn.executescript(SCHEMA_SQL)

    # Record that schema version 1 has been applied
    conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
    conn.commit()

    # Set restrictive file permissions on POSIX systems
    # (Windows doesn't support these permissions via os.chmod)
    if os.name != "nt":
        try:
            os.chmod(DB_PATH, 0o600)
        except (OSError, PermissionError):
            # Skip if we can't set permissions (may run on Windows)
            pass

    return conn


def get_db_connection(path: Optional[Path] = None) -> sqlite3.Connection:
    """
    Get an existing SQLite connection, opening a new one if none exists.

    Args:
        path: Database file path. If not provided, uses the default DB_PATH.

    Returns:
        sqlite3.Connection: A configured SQLite connection.

    Note:
        This differs from init_db in that it doesn't attempt to create the
        schema on first call. It's useful for scenarios where you need to
        preserve existing data.
    """
    db_path = path or DB_PATH
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn