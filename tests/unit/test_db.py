#!/usr/bin/env python3
"""
Simple in-memory test runner for the database layer.
No pytest required — just pure SQLite assertions.
"""

import sqlite3
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

# Import schema to get the exact schema SQL
import jarvis.db.schema as schema_module  # noqa: E402

# Recreate schema for in-memory use (no WAL mode)
SCHEMA_SQL_TEST = schema_module.SCHEMA_SQL.replace(
    "PRAGMA journal_mode = WAL;", "PRAGMA journal_mode = OFF;"
)


def _create_conn():
    """Create an in-memory DB with full schema."""
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL_TEST)
    conn.execute("INSERT OR IGNORE INTO schema_version(version) VALUES (1)")
    conn.commit()
    return conn


def test_schema_tables_and_indexes():
    conn = _create_conn()
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected_tables = {
        "schema_version",
        "commands",
        "audit_log",
        "conversation_history",
        "plugin_state",
        "model_registry",
    }
    assert expected_tables.issubset(tables), f"Missing tables: {expected_tables - tables}"

    indexes = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    expected_indexes = {
        "idx_commands_session",
        "idx_commands_intent",
        "idx_commands_created",
        "idx_audit_command",
        "idx_convo_session",
        "idx_plugin_state_name",
    }
    assert expected_indexes.issubset(indexes), f"Missing indexes: {expected_indexes - indexes}"
    conn.close()
    print("schema_tables_and_indexes passed")


def test_command_repository_works():
    from jarvis.db.repositories import CommandRepository

    conn = _create_conn()
    repo = CommandRepository(conn)

    cmd_id = repo.insert(
        session_id="test-s1",
        transcript="open calculator",
        intent="OPEN_APP",
        entities={"app": "Calculator"},
        handler="test.py",
        result_summary="success",
        success=True,
        duration_ms=500,
    )
    assert cmd_id > 0

    cmd = repo.get_by_id(cmd_id)
    assert cmd.transcript == "open calculator"

    recent = repo.recent("test-s1", limit=5)
    assert len(recent) == 1
    assert recent[0].transcript == "open calculator"

    all_open = repo.all_by_intent("OPEN_APP")
    assert len(all_open) == 1
    assert all_open[0].intent == "OPEN_APP"

    conn.close()
    print("command_repository_works passed")


def test_conversation_repository_works():
    from jarvis.db.repositories import ConversationRepository

    conn = _create_conn()
    repo = ConversationRepository(conn)

    repo.append("test-s1", "user", "Hello")
    context = repo.get_context("test-s1")
    assert len(context) == 1 and context[0]["content"] == "Hello"
    assert repo.get_turn_count("test-s1") == 1

    conn.close()
    print("conversation_repository_works passed")


def test_plugin_repository_works():
    from jarvis.db.repositories import PluginRepository

    conn = _create_conn()
    repo = PluginRepository(conn)

    test_val = {"foo": "bar"}
    repo.set("test_plugin", "test_key", test_val)

    retrieved = repo.get("test_plugin", "test_key")
    assert retrieved == test_val

    records = repo.list_state("test_plugin")
    assert len(records) == 1
    assert records[0][0] == "test_key"

    conn.close()
    print("plugin_repository_works passed")


def test_audit_repository_works():
    from jarvis.db.repositories import AuditRepository, CommandRepository

    conn = _create_conn()
    repo = AuditRepository(conn)

    cmd_repo = CommandRepository(conn)
    cmd_id = cmd_repo.insert(
        session_id="audit-s1",
        transcript="test transcript",
        intent="OPEN_APP",
        entities={"app": "test"},
        handler="test.py",
        result_summary="done",
        success=True,
        duration_ms=100,
    )

    entry_id = repo.log(
        command_id=cmd_id,
        action="TEST_ACTION",
        detail="test detail",
        risk_level="LOW",
        blocked=False,
    )
    assert entry_id > 0

    entries = repo.get_by_command(cmd_id)
    assert len(entries) == 1
    assert entries[0]["action"] == "TEST_ACTION"

    conn.close()
    print("audit_repository_works passed")


def main():
    try:
        test_schema_tables_and_indexes()
        test_command_repository_works()
        test_conversation_repository_works()
        test_plugin_repository_works()
        test_audit_repository_works()
        print("\nAll tests passed!")
        return 0
    except Exception as e:
        print(f"\nTest failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
