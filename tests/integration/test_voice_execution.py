"""
End-to-End Integration Test for Milestone 2: Voice -> Execution Pipeline.
Tests the full flow from Audio/Transcript input to Intent Parsing, Security Check,
Command Execution, and SQLite Audit Logging.
"""

import sqlite3
from unittest.mock import MagicMock

import pytest

from jarvis.db.repositories import AuditRepository, CommandRepository
from jarvis.db.schema import SCHEMA_SQL
from jarvis.execution.base import ExecutionResult
from jarvis.execution.default_executor import DefaultCommandExecutor
from jarvis.parser.intent_parser import HybridIntentParser
from jarvis.security.security_manager import SecurityManager
from jarvis.stt.base import TranscriptResult
from jarvis.stt.stt_engine import STTEngine


@pytest.fixture
def db_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn


def test_voice_to_execution_end_to_end(db_conn):
    # 1. Setup DB Repositories
    cmd_repo = CommandRepository(db_conn)
    audit_repo = AuditRepository(db_conn)

    # 2. Setup Security Manager
    sec_manager = SecurityManager(db_conn)

    # 3. Setup Intent Parser (Dev B's Hybrid Parser)
    parser = HybridIntentParser()

    # 4. Setup Execution Engine, wiring in Security and Repositories
    def security_check(intent, config):
        return sec_manager.check_intent(intent)

    executor = DefaultCommandExecutor(
        security_check=security_check,
        command_repo=cmd_repo,
        audit_repo=audit_repo,
    )

    # 5. Mock STT Engine (returns "open notepad" transcript)
    stt_engine = STTEngine.__new__(STTEngine)
    stt_engine.transcribe = MagicMock(
        return_value=TranscriptResult(
            text="open notepad",
            confidence=0.95,
            language="en",
            duration_ms=1200,
        )
    )

    # --- PIPELINE EXECUTION ---

    # Step A: STT Engine processes raw audio bytes
    mock_pcm_bytes = b"\x00\x00" * 16000
    stt_result = stt_engine.transcribe(mock_pcm_bytes, 16000)
    assert stt_result.text == "open notepad"

    # Step B: Intent Parser processes transcript
    parsed_intent = parser.parse(stt_result.text)
    assert parsed_intent.intent.value == "OPEN_APP"

    # Step C: Execution Engine gates, executes, and logs
    execution_result = executor.execute(parsed_intent)
    assert isinstance(execution_result, ExecutionResult)

    # Step D: Verify Audit Logging
    logs = db_conn.execute("SELECT * FROM audit_log").fetchall()
    assert len(logs) > 0


def test_voice_to_execution_blocked_command(db_conn):
    cmd_repo = CommandRepository(db_conn)
    audit_repo = AuditRepository(db_conn)
    sec_manager = SecurityManager(db_conn)
    parser = HybridIntentParser()

    def security_check(intent, config):
        return sec_manager.check_intent(intent)

    executor = DefaultCommandExecutor(
        security_check=security_check,
        command_repo=cmd_repo,
        audit_repo=audit_repo,
    )

    # Mock STT with a blocked command
    stt_engine = STTEngine.__new__(STTEngine)
    stt_engine.transcribe = MagicMock(
        return_value=TranscriptResult(
            text="rm -rf /",
            confidence=0.99,
            language="en",
            duration_ms=500,
        )
    )

    # Pipeline execution
    stt_result = stt_engine.transcribe(b"\x00\x00" * 16000)
    parsed_intent = parser.parse(stt_result.text)
    execution_result = executor.execute(parsed_intent)

    # Security sandbox must block it
    assert execution_result.success is False
    assert "That's not something I can do" in execution_result.response_text

    # Audit log must reflect blocked state
    blocked_logs = db_conn.execute("SELECT * FROM audit_log WHERE blocked = 1").fetchall()
    assert len(blocked_logs) > 0
    assert blocked_logs[0]["blocked"] == 1
