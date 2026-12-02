"""
Data access layer using the repository pattern.

All raw SQL lives in this module. Callers use typed repositories instead of
writing SQL inline.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CommandRecord:
    """Immutable row from the commands table."""

    id: int
    session_id: str
    transcript: str
    intent: str
    entities: dict[str, Any]
    handler: str
    result_summary: str | None
    success: bool
    duration_ms: int
    created_at: str


@dataclass(frozen=True)
class CommandRepository:
    """Repository for command execution records."""

    conn: sqlite3.Connection

    def insert(
        self,
        session_id: str,
        transcript: str,
        intent: str,
        entities: dict[str, Any],
        handler: str,
        result_summary: str | None,
        success: bool,
        duration_ms: int = 0,
    ) -> int:
        """Insert a command record and return its new row id."""
        cur = self.conn.execute(
            """
            INSERT INTO commands
              (session_id, transcript, intent, entities, handler,
               result_summary, success, duration_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                transcript,
                intent,
                json.dumps(entities),
                handler,
                result_summary,
                int(success),
                duration_ms,
            ),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_by_id(self, command_id: int) -> CommandRecord | None:
        """Return a command record by its primary key, or None if not found."""
        row = self.conn.execute(
            "SELECT * FROM commands WHERE id = ?", (command_id,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_record(row)

    def recent(self, session_id: str, limit: int = 10) -> list[CommandRecord]:
        """Return the most recent commands for a session, newest first."""
        rows = self.conn.execute(
            """
            SELECT * FROM commands
            WHERE session_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def all_by_intent(
        self,
        intent: str,
        session_id: str | None = None,
        limit: int = 100,
    ) -> list[CommandRecord]:
        """Return commands matching an intent, optionally within a session."""
        query = """
            SELECT * FROM commands
            WHERE intent = ?
        """
        params: list[Any] = [intent]

        if session_id is not None:
            query += " AND session_id = ?"
            params.append(session_id)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = self.conn.execute(query, params).fetchall()
        return [self._row_to_record(row) for row in rows]

    def _row_to_record(self, row: sqlite3.Row) -> CommandRecord:
        return CommandRecord(
            id=row["id"],
            session_id=row["session_id"],
            transcript=row["transcript"],
            intent=row["intent"],
            entities=json.loads(row["entities"] or "{}"),
            handler=row["handler"],
            result_summary=row["result_summary"],
            success=bool(row["success"]),
            duration_ms=row["duration_ms"],
            created_at=row["created_at"],
        )


@dataclass(frozen=True)
class ConversationRepository:
    """Repository for conversation history records."""

    conn: sqlite3.Connection

    def append(
        self,
        session_id: str,
        role: str,
        content: str,
        token_count: int = 0,
    ) -> int:
        """Append a message to conversation history and return its row id."""
        cur = self.conn.execute(
            """
            INSERT INTO conversation_history
              (session_id, role, content, token_count)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, role, content, token_count),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_context(self, session_id: str, max_turns: int = 10) -> list[dict[str, str]]:
        """Return up to max_turns messages, oldest first."""
        rows = self.conn.execute(
            """
            SELECT role, content FROM conversation_history
            WHERE session_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (session_id, max_turns * 2),
        ).fetchall()
        return [
            {"role": row["role"], "content": row["content"]}
            for row in reversed(rows)
        ]

    def get_turn_count(self, session_id: str) -> int:
        """Return the number of conversation turns (user + assistant) for a session."""
        return self.conn.execute(
            "SELECT COUNT(*) FROM conversation_history WHERE session_id = ?",
            (session_id,),
        ).fetchone()[0]

    def get_agent_messages(self, session_id: str, max_turns: int = 10) -> list[dict[str, str]]:
        """Return only assistant messages for a session."""
        rows = self.conn.execute(
            """
            SELECT role, content FROM conversation_history
            WHERE session_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (session_id, max_turns * 2),
        ).fetchall()
        return [
            {"role": row["role"], "content": row["content"]}
            for row in reversed(rows)
        ]

    def prune_old_sessions(self, keep_days: int = 30) -> int:
        """Delete conversation history older than keep_days. Returns rows deleted."""
        cur = self.conn.execute(
            "DELETE FROM conversation_history WHERE created_at < datetime('now', ?)",
            (f"-{keep_days} days",),
        )
        self.conn.commit()
        return cur.rowcount


@dataclass(frozen=True)
class PluginRepository:
    """Repository for plugin state key-value pairs."""

    conn: sqlite3.Connection

    def set(self, plugin_name: str, key: str, value: dict[str, Any]) -> None:
        """Insert or update plugin state under (plugin_name, key)."""
        self.conn.execute(
            """
            INSERT INTO plugin_state (plugin_name, key, value, updated_at)
            VALUES (?, ?, ?, datetime('now'))
            ON CONFLICT(plugin_name, key) DO UPDATE SET
              value = excluded.value,
              updated_at = excluded.updated_at
            """,
            (plugin_name, key, json.dumps(value)),
        )
        self.conn.commit()

    def get(self, plugin_name: str, key: str) -> dict[str, Any] | None:
        """Return plugin state for (plugin_name, key) or None if absent."""
        row = self.conn.execute(
            "SELECT value FROM plugin_state WHERE plugin_name = ? AND key = ?",
            (plugin_name, key),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["value"])

    def list_state(self, plugin_name: str) -> list[tuple[str, dict[str, Any]]]:
        """List (key, value) pairs for a plugin."""
        rows = self.conn.execute(
            "SELECT key, value FROM plugin_state WHERE plugin_name = ? ORDER BY key",
            (plugin_name,),
        ).fetchall()
        return [(row["key"], json.loads(row["value"])) for row in rows]

    def delete(self, plugin_name: str, key: str) -> bool:
        """Delete plugin state for (plugin_name, key). Returns True if removed."""
        cur = self.conn.execute(
            "DELETE FROM plugin_state WHERE plugin_name = ? AND key = ?",
            (plugin_name, key),
        )
        self.conn.commit()
        return cur.rowcount > 0


@dataclass(frozen=True)
class AuditRepository:
    """Repository for audit log entries."""

    conn: sqlite3.Connection

    def log(
        self,
        command_id: int | None,
        action: str,
        detail: str | None,
        risk_level: str = "LOW",
        blocked: bool = False,
    ) -> int:
        """Insert an audit row and return its new row id."""
        cur = self.conn.execute(
            """
            INSERT INTO audit_log
              (command_id, action, detail, risk_level, blocked)
            VALUES (?, ?, ?, ?, ?)
            """,
            (command_id, action, detail, risk_level, int(blocked)),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_by_command(self, command_id: int | None) -> list[Any]:
        """Return audit rows for a command, oldest first."""
        return self.conn.execute(
            """
            SELECT * FROM audit_log
            WHERE command_id IS ?
            ORDER BY created_at ASC
            """,
            (command_id,),
        ).fetchall()


# Remove trailing comment and ensure clean file end