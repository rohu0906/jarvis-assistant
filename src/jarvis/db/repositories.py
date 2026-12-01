"""
Data Access Layer - Repository Pattern

Typed repository classes for database operations. All raw SQL is localized
to this module — calling code uses the typed records.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional, List, Any

import sqlite3

__all__ = ["CommandRecord", "CommandRepository", "ConversationRepository", "PluginStateRecord"]


@dataclass(frozen=True)
class CommandRecord:
    """Immutable record representing a command execution."""
    id: int
    session_id: str
    transcript: str
    intent: str
    entities: dict
    handler: str
    result_summary: str
    success: bool
    duration_ms: int
    created_at: str


@dataclass(frozen=True)
class AuditLogRecord:
    """Immutable record representing an audit log entry."""
    id: int
    command_id: Optional[int]
    action: str
    detail: Optional[str]
    risk_level: str
    blocked: bool
    created_at: str


@dataclass(frozen=True)
class PluginStateRecord:
    """Immutable record representing plugin state."""
    id: int
    plugin_name: str
    key: str
    value: Optional[dict]
    updated_at: str


class CommandRepository:
    """
    Repository for command execution records.

    Provides type-safe access to the commands table with support for
    inserting new commands and querying recent ones.
    """

    def __init__(self, conn: sqlite3.Connection):
        """
        Initialize the repository with a database connection.

        Args:
            conn: Open SQLite connection (already configured with row_factory)
        """
        self._conn = conn

    def insert(
        self,
        session_id: str,
        transcript: str,
        intent: str,
        entities: dict,
        handler: str,
        result_summary: str,
        success: bool,
        duration_ms: int = 0,
    ) -> int:
        """
        Insert a new command record.

        Args:
            session_id: Session UUID identifying the application run.
            transcript: Raw text transcription from STT.
            intent: Classified intent label (e.g., OPEN_APP, SEARCH_FILES).
            entities: Dict of extracted entities (app name, file paths, etc.).
            handler: Module path that handled this command.
            result_summary: Human-readable outcome string.
            success: Whether the command succeeded (True) or failed (False).
            duration_ms: End-to-end processing time in milliseconds.

        Returns:
            int: The inserted row ID.

        Example:
            >>> repo.insert(
            ...     session_id="abc123",
            ...     transcript="open visual studio code",
            ...     intent="OPEN_APP",
            ...     entities={"app": "VS Code"},
            ...     handler="src/jarvis/execution/app_launcher.py",
            ...     result_summary="App launched successfully",
            ...     success=True,
            ...     duration_ms=1240,
            ... )
        """
        cur = self._conn.execute(
            """INSERT INTO commands
               (session_id, transcript, intent, entities, handler,
                result_summary, success, duration_ms)
               VALUES (?,?,?,?,?,?,?,?)""",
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
        self._conn.commit()
        return cur.lastrowid

    def get_by_id(self, command_id: int) -> Optional[CommandRecord]:
        """
        Retrieve a command record by its ID.

        Args:
            command_id: The command's row ID.

        Returns:
            CommandRecord if found, None otherwise.
        """
        row = self._conn.execute(
            "SELECT * FROM commands WHERE id = ?",
            (command_id,),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_record(row)

    def recent(self, session_id: str, limit: int = 10) -> List[CommandRecord]:
        """
        Get the most recent commands for a session, ordered by creation time.

        Args:
            session_id: Session UUID.
            limit: Maximum number of records to return (default: 10).

        Returns:
            List of CommandRecord, most recent first.

        Example:
            >>> repo.recent("abc123", limit=5)
        """
        rows = self._conn.execute(
            """SELECT * FROM commands WHERE session_id=?
               ORDER BY created_at DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def all_by_intent(
        self, intent: str, session_id: Optional[str] = None, limit: int = 100
    ) -> List[CommandRecord]:
        """
        Get all commands matching a specific intent.

        Args:
            intent: Intent label to filter by.
            session_id: Optional session UUID filter.
            limit: Maximum number of records to return.

        Returns:
            List of CommandRecord matching the criteria.
        """
        query = "SELECT * FROM commands WHERE intent = ?"
        params = [intent]

        if session_id:
            query += " AND session_id = ?"
            params.append(session_id)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_record(r) for r in rows]

    def aggregate_stats(
        self, session_id: Optional[str] = None, days: int = 30
    ) -> dict[str, Any]:
        """
        Get aggregated statistics for commands.

        Args:
            session_id: Optional session UUID filter.
            days: Number of days to include (default: 30).

        Returns:
            Dict containing: total, success_count, failure_count,
            by_intent, avg_duration_ms.
        """
        where_clause = ""
        params: list[Any] = []

        if session_id:
            where_clause = "WHERE session_id = ?"
            params.append(session_id)

        cutoff = (datetime.now() - timedelta(days=days)).isoformat()

        stats = self._conn.execute(
            f"""
            SELECT
                COUNT(*) as total,
                SUM(success) as success_count,
                SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failure_count,
                AVG(duration_ms) as avg_duration_ms
            FROM commands
            WHERE created_at >= ?
                {'AND ' + where_clause[6:] if where_clause else ''}
            """,
            params + [cutoff],
        ).fetchone()

        # Get count by intent
        by_intent = {}
        self._conn.execute(
            f"""
            SELECT intent, COUNT(*) as count
            FROM commands
            WHERE created_at >= ?
                {'AND ' + where_clause[6:] if where_clause else ''}
            GROUP BY intent
            ORDER BY count DESC
            """,
            params + [cutoff],
        ).fetchall()
        for row in self._conn.execute(
            f"""
            SELECT intent, COUNT(*) as count
            FROM commands
            WHERE created_at >= ?
                {'AND ' + where_clause[6:] if where_clause else ''}
            GROUP BY intent
            ORDER BY count DESC
            """,
            params + [cutoff],
        ).fetchall():
            by_intent[row["intent"]] = row["count"]

        return {
            "total": stats["total"] or 0,
            "success_count": stats["success_count"] or 0,
            "failure_count": stats["failure_count"] or 0,
            "by_intent": by_intent,
            "avg_duration_ms": round(stats["avg_duration_ms"], 1) if stats["avg_duration_ms"] else 0,
        }

    def _row_to_record(self, row: sqlite3.Row) -> CommandRecord:
        """Convert a sqlite3.Row to a CommandRecord."""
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


class ConversationRepository:
    """
    Repository for conversation history records.

    Provides management of session-based conversation context with
    pruning of old sessions.
    """

    def __init__(self, conn: sqlite3.Connection):
        """
        Initialize the repository with a database connection.

        Args:
            conn: Open SQLite connection.
        """
        self._conn = conn

    def append(
        self, session_id: str, role: str, content: str, token_count: int = 0
    ) -> int:
        """
        Append a new message to conversation history.

        Args:
            session_id: Session UUID.
            role: Message role - 'user', 'assistant', or 'system'.
            content: Message text.
            token_count: Estimated token count (for context window management).

        Returns:
            int: The inserted row ID.

        Example:
            >>> repo.append("abc123", "user", "What's the weather?")
        """
        cur = self._conn.execute(
            """INSERT INTO conversation_history
               (session_id, role, content, token_count) VALUES (?,?,?,?)""",
            (session_id, role, content, token_count),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_context(
        self, session_id: str, max_turns: int = 10
    ) -> List[dict[str, str]]:
        """
        Get the last N turns for conversation context.

        Args:
            session_id: Session UUID.
            max_turns: Maximum number of messages to return (each turn = user + assistant).

        Returns:
            List of {'role': str, 'content': str} dicts, oldest first.

        Example:
            >>> ctx = repo.get_context("abc123", max_turns=5)
            >>> ctx[-1]  # Most recent message
            {'role': 'assistant', 'content': 'Here is your summary'}
        """
        rows = self._conn.execute(
            """SELECT role, content FROM conversation_history
               WHERE session_id=? ORDER BY created_at DESC LIMIT ?""",
            (session_id, max_turns * 2),
        ).fetchall()

        # Reverse to get oldest first, maintaining order
        return [
            {"role": r["role"], "content": r["content"]}
            for r in reversed(rows)
        ]

    def get_agent_messages(
        self, session_id: str, max_turns: int = 10
    ) -> List[dict[str, str]]:
        """
        Get conversation limited to assistant-only messages.

        Args:
            session_id: Session UUID.
            max_turns: Maximum number of assistant messages to return.

        Returns:
            List of {'role': 'assistant', 'content': str} dicts.

        Example:
            >>> assistant_messages = repo.get_agent_messages("abc123", max_turns=3)
        """
        rows = self._conn.execute(
            """SELECT content FROM conversation_history
               WHERE session_id=? AND role='assistant'
               ORDER BY created_at DESC LIMIT ?""",
            (session_id, max_turns),
        ).fetchall()

        return [{"role": "assistant", "content": r["content"]} for r in reversed(rows)]

    def get_turn_count(self, session_id: str) -> int:
        """
        Count total turns (user + assistant) in a session.

        Args:
            session_id: Session UUID.

        Returns:
            int: Number of conversation turns.
        """
        row = self._conn.execute(
            "SELECT COUNT(DISTINCT role) as count FROM conversation_history WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        return row["count"] or 0

    def prune_old_sessions(self, keep_days: int = 30) -> int:
        """
        Delete conversation history older than specified days.

        Args:
            keep_days: Number of days to keep (default: 30).

        Returns:
            int: Number of rows deleted.

        Example:
            >>> deleted = repo.prune_old_sessions(30)
            >>> print(f"Cleaned up {deleted} old messages")
        """
        cur = self._conn.execute(
            "DELETE FROM conversation_history WHERE created_at < datetime('now', ?)",
            (f"-{keep_days} days",),
        )
        self._conn.commit()
        return cur.rowcount

    def get_session_stats(self, session_id: str) -> dict[str, Any]:
        """
        Get statistics for a specific session.

        Args:
            session_id: Session UUID.

        Returns:
            Dict containing turn_count, message_count, and timestamps.
        """
        last = self._conn.execute(
            "SELECT MAX(created_at) as last FROM conversation_history WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        first = self._conn.execute(
            "SELECT MIN(created_at) as first FROM conversation_history WHERE session_id = ?",
            (session_id,),
        ).fetchone()

        return {
            "session_id": session_id,
            "turn_count": self.get_turn_count(session_id),
            "total_messages": self._conn.execute(
                "SELECT COUNT(*) FROM conversation_history WHERE session_id = ?",
                (session_id,),
            ).fetchone()["COUNT(*)"],
            "first_message": first["first"] or None,
            "last_message": last["last"] or None,
        }


class PluginRepository:
    """
    Repository for plugin state management.

    Provides get/set operations for plugin-specific state.
    """

    def __init__(self, conn: sqlite3.Connection):
        """
        Initialize the repository.

        Args:
            conn: Open SQLite connection.
        """
        self._conn = conn

    def get(self, plugin_name: str, key: str) -> Optional[dict]:
        """
        Get a plugin state value by name and key.

        Args:
            plugin_name: Plugin identifier (e.g., 'calendar_plugin').
            key: State key (e.g., 'last_sync').

        Returns:
            State value as dict, or None if not found.
        """
        row = self._conn.execute(
            "SELECT value FROM plugin_state WHERE plugin_name=? AND key=?",
            (plugin_name, key),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["value"])

    def set(
        self, plugin_name: str, key: str, value: dict, timestamp: Optional[str] = None
    ) -> None:
        """
        Set or update a plugin state value.

        Args:
            plugin_name: Plugin identifier.
            key: State key.
            value: State value as dict.
            timestamp: Optional ISO timestamp (defaults to now).

        Example:
            >>> repo.set("calendar_plugin", "last_sync", {"timestamp": "2026-01-01T10:00:00Z"})
        """
        ts = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._conn.execute(
            """INSERT INTO plugin_state (plugin_name, key, value, updated_at)
               VALUES (?,?,?,?)
               ON CONFLICT(plugin_name,key) DO UPDATE SET value=excluded.value,
               updated_at=excluded.updated_at""",
            (plugin_name, key, json.dumps(value), ts),
        )
        self._conn.commit()

    def delete(self, plugin_name: str, key: str) -> bool:
        """
        Delete a plugin state value.

        Args:
            plugin_name: Plugin identifier.
            key: State key.

        Returns:
            bool: True if a row was deleted, False otherwise.
        """
        cur = self._conn.execute(
            "DELETE FROM plugin_state WHERE plugin_name=? AND key=?",
            (plugin_name, key),
        )
        self._conn.commit()
        return cur.rowcount > 0

    def list_state(
        self, plugin_name: str, include_keys: Optional[List[str]] = None
    ) -> list[PluginStateRecord]:
        """
        List all state keys for a plugin.

        Args:
            plugin_name: Plugin identifier.
            include_keys: Optional list of specific keys to filter.

        Returns:
            List of PluginStateRecord.
        """
        query = "SELECT * FROM plugin_state WHERE plugin_name = ?"
        params = [plugin_name]

        if include_keys:
            placeholders = ",".join(["?" for _ in include_keys])
            query += f" AND key IN ({placeholders})"
            params.extend(include_keys)

        query += " ORDER BY key"
        rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_record(r) for r in rows]

    def _row_to_record(self, row: sqlite3.Row) -> PluginStateRecord:
        """Convert sqlite3.Row to PluginStateRecord."""
        return PluginStateRecord(
            id=row["id"],
            plugin_name=row["plugin_name"],
            key=row["key"],
            value=json.loads(row["value"]) if row["value"] else None,
            updated_at=row["updated_at"],
        )


class AuditRepository:
    """
    Repository for audit log entries.

    Provides logging of security-relevant actions.
    """

    def __init__(self, conn: sqlite3.Connection):
        """
        Initialize the repository.

        Args:
            conn: Open SQLite connection.
        """
        self._conn = conn

    def log(
        self,
        command_id: Optional[int],
        action: str,
        detail: Optional[str],
        risk_level: str = "LOW",
        blocked: bool = False,
    ) -> int:
        """
        Insert an audit log entry.

        Args:
            command_id: Optional FK to the commands table.
            action: Action performed (e.g., SUBPROCESS_EXEC, FILE_READ).
            detail: Sanitized detail (no credentials).
            risk_level: Risk level (LOW, MEDIUM, HIGH).
            blocked: Whether the action was blocked.

        Returns:
            int: The inserted row ID.
        """
        cur = self._conn.execute(
            """INSERT INTO audit_log
               (command_id, action, detail, risk_level, blocked) VALUES (?,?,?,?,?)""",
            (command_id, action, detail, risk_level, int(blocked)),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_by_command(self, command_id: int) -> List[AuditLogRecord]:
        """
        Get all audit entries for a command.

        Args:
            command_id: Command FK.

        Returns:
            List of AuditLogRecord.
        """
        rows = self._conn.execute(
            "SELECT * FROM audit_log WHERE command_id = ? ORDER BY created_at ASC",
            (command_id,),
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def recent_logs(self, limit: int = 100) -> List[AuditLogRecord]:
        """
        Get recent audit logs across all commands.

        Args:
            limit: Maximum number of records.

        Returns:
            List of AuditLogRecord, most recent first.
        """
        rows = self._conn.execute(
            "SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def get_blocked_actions(self) -> List[AuditLogRecord]:
        """
        Get all blocked audit entries.

        Returns:
            List of AuditLogRecord for blocked actions.
        """
        rows = self._conn.execute(
            "SELECT * FROM audit_log WHERE blocked = 1 ORDER BY created_at DESC"
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def _row_to_record(self, row: sqlite3.Row) -> AuditLogRecord:
        """Convert sqlite3.Row to AuditLogRecord."""
        return AuditLogRecord(
            id=row["id"],
            command_id=row["command_id"],
            action=row["action"],
            detail=row["detail"],
            risk_level=row["risk_level"],
            blocked=bool(row["blocked"]),
            created_at=row["created_at"],
        )