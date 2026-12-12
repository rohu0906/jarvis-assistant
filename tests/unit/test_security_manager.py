"""
Unit tests for Jarvis SecurityManager.
"""

import sqlite3

import pytest

from jarvis.db.schema import SCHEMA_SQL
from jarvis.parser.base import IntentType, ParsedIntent
from jarvis.security.security_manager import SecurityManager


@pytest.fixture
def db_conn():
    # Use in-memory DB for tests
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def test_security_manager_blocks_dangerous_pattern(db_conn):
    manager = SecurityManager(db_conn)
    intent = ParsedIntent(
        intent=IntentType.LLM_QUERY,
        raw_text="rm -rf /",
        source="regex",
    )

    is_safe, reason = manager.check_intent(intent)
    assert is_safe is False
    assert "dangerous pattern" in reason


def test_security_manager_allows_safe_intent(db_conn):
    manager = SecurityManager(db_conn)
    intent = ParsedIntent(
        intent=IntentType.OPEN_APP,
        entities={"app": "notepad"},
        raw_text="open notepad",
        source="regex",
    )

    is_safe, reason = manager.check_intent(intent)
    assert is_safe is True
    assert reason == "Safe"


def test_security_manager_blocks_dangerous_app(db_conn):
    manager = SecurityManager(db_conn)
    intent = ParsedIntent(
        intent=IntentType.OPEN_APP,
        entities={"app": "powershell.exe"},
        raw_text="open powershell.exe",
        source="regex",
    )

    is_safe, reason = manager.check_intent(intent)
    assert is_safe is False
    assert "blocklisted" in reason
