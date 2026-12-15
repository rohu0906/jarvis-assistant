#!/usr/bin/env python3
"""
Unit tests for the Execution Engine (Milestone 2).

Follows the same standalone runner pattern as test_tts.py / test_parser.py —
no pytest required, no real OS side-effects. Run with:
    python tests/unit/test_execution.py

All external collaborators (the process opener, the filesystem walk, the
platform controller, and the DB repositories) are injected as fakes so the
tests never launch an app, touch the filesystem, or write to a database.
"""

import sys
import tempfile
from pathlib import Path

# Add project root to path (same pattern as test_tts.py)
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.execution.app_launcher import AppLauncherExecutor  # noqa: E402
from jarvis.execution.base import CommandExecutor, ExecutionResult  # noqa: E402
from jarvis.execution.default_executor import DefaultCommandExecutor  # noqa: E402
from jarvis.execution.file_search import FileSearchExecutor  # noqa: E402
from jarvis.execution.system_control import SystemControlExecutor  # noqa: E402
from jarvis.parser.base import IntentType, ParsedIntent  # noqa: E402


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class RecordingOpener:
    """Injected opener that records argv instead of spawning a process."""

    def __init__(self, argv=None, raise_on=None):
        self.calls = []
        self.raise_on = raise_on

    def __call__(self, argv):
        self.calls.append(list(argv))
        if self.raise_on and argv[0] in self.raise_on:
            raise RuntimeError(f"spawn failed: {argv[0]}")


class FakeCommandRepo:
    def __init__(self):
        self.inserts = []

    def insert(self, **kwargs):
        self.inserts.append(kwargs)
        return len(self.inserts)


class FakeAuditRepo:
    def __init__(self):
        self.log_calls = []

    def log(self, command_id, action, detail, risk_level="LOW", blocked=False):
        self.log_calls.append(
            dict(
                command_id=command_id,
                action=action,
                detail=detail,
                risk_level=risk_level,
                blocked=blocked,
            )
        )
        return len(self.log_calls)


class AlwaysHandler(CommandExecutor):
    """A handler that claims every intent and records that it executed."""

    def __init__(self):
        self.executed = False

    def can_handle(self, intent):
        return True

    def execute(self, intent):
        self.executed = True
        return ExecutionResult(success=True, response_text="handled")


# ---------------------------------------------------------------------------
# §5.4 base contract
# ---------------------------------------------------------------------------


def test_execution_result_defaults():
    """ExecutionResult has detail='' and duration_ms=0 by default."""
    r = ExecutionResult(success=True, response_text="ok")
    assert r.detail == ""
    assert r.duration_ms == 0
    print("  execution_result_defaults passed")


def test_command_executor_is_abc():
    """CommandExecutor cannot be instantiated directly (abstract)."""
    try:
        CommandExecutor()  # type: ignore[abstract]
        raise AssertionError("CommandExecutor should be abstract")
    except TypeError:
        pass

    # Subclass implementing both methods is instantiable.
    class Concrete(CommandExecutor):
        def can_handle(self, intent):
            return True

        def execute(self, intent):
            return ExecutionResult(True, "x")

    assert isinstance(Concrete(), CommandExecutor)
    print("  command_executor_is_abc passed")


# ---------------------------------------------------------------------------
# AppLauncherExecutor
# ---------------------------------------------------------------------------


def test_app_launcher_can_handle_routing():
    """AppLauncher claims OPEN_APP and only OPEN_APP."""
    ex = AppLauncherExecutor()
    assert ex.can_handle(ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"}))
    assert not ex.can_handle(ParsedIntent(IntentType.SEARCH_FILES, {"query": "x"}))
    assert not ex.can_handle(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume"}))
    print("  app_launcher_can_handle_routing passed")


def test_app_launcher_missing_entity():
    """OPEN_APP with no 'app' entity asks for clarification, no crash."""
    ex = AppLauncherExecutor()
    r = ex.execute(ParsedIntent(IntentType.OPEN_APP, {}, raw_text="open"))
    assert r.success is False
    assert "which app" in r.response_text.lower()
    print("  app_launcher_missing_entity passed")


def test_app_launcher_unknown_app():
    """An app not in the launch map reports a clean failure."""
    opener = RecordingOpener()
    ex = AppLauncherExecutor(launch_map={"known": ["known.exe"]}, opener=opener)
    r = ex.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "does-not-exist"}))
    assert r.success is False
    assert "don't have a launch mapping" in r.response_text.lower()
    assert opener.calls == []  # opener must NOT be called for an unknown app
    print("  app_launcher_unknown_app passed")


def test_app_launcher_known_app_invokes_opener():
    """A mapped app invokes the opener with the recorded argv."""
    opener = RecordingOpener()
    ex = AppLauncherExecutor(launch_map={"notepad": ["notepad.exe", "--new"]}, opener=opener)
    r = ex.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "Notepad"}))
    assert r.success is True
    assert opener.calls == [["notepad.exe", "--new"]]
    assert r.detail == "launched argv=['notepad.exe', '--new']"
    print("  app_launcher_known_app_invokes_opener passed")


def test_app_launcher_opener_failure():
    """If the opener raises, the result is a clean failure (no propagation)."""
    opener = RecordingOpener(raise_on={"bad.exe"})
    ex = AppLauncherExecutor(launch_map={"bad": ["bad.exe"]}, opener=opener)
    r = ex.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "bad"}))
    assert r.success is False
    assert "couldn't launch" in r.response_text.lower()
    print("  app_launcher_opener_failure passed")


# ---------------------------------------------------------------------------
# FileSearchExecutor
# ---------------------------------------------------------------------------


def _fake_walk(paths):
    """Build a walk callable that ignores its root and yields the given paths."""

    def walk(root):
        yield from paths

    return walk


def test_file_search_can_handle_routing():
    ex = FileSearchExecutor(roots=[])
    assert ex.can_handle(ParsedIntent(IntentType.SEARCH_FILES, {"query": "x"}))
    assert not ex.can_handle(ParsedIntent(IntentType.OPEN_APP, {"app": "x"}))
    print("  file_search_can_handle_routing passed")


def test_file_search_missing_query():
    ex = FileSearchExecutor(roots=[])
    r = ex.execute(ParsedIntent(IntentType.SEARCH_FILES, {}, raw_text="find"))
    assert r.success is False
    assert "look for" in r.response_text.lower()
    print("  file_search_missing_query passed")


def test_file_search_finds_matches():
    root = Path(tempfile.mkdtemp())
    paths = [root / "invoice_2024.pdf", root / "notes.txt", root / "invoice_2025.pdf"]
    ex = FileSearchExecutor(roots=[root], walk=_fake_walk(paths), limit=5)
    r = ex.execute(ParsedIntent(IntentType.SEARCH_FILES, {"query": "invoice"}))
    assert r.success is True
    assert "2" in r.response_text  # "found 2 matches"
    assert "invoice_2024.pdf" in r.detail and "invoice_2025.pdf" in r.detail
    assert "notes.txt" not in r.detail
    print("  file_search_finds_matches passed")


def test_file_search_no_match_is_clean():
    """Zero results is a clean, non-raising 'not found' outcome."""
    root = Path(tempfile.mkdtemp())
    ex = FileSearchExecutor(roots=[root], walk=_fake_walk([root / "a.txt"]), limit=5)
    r = ex.execute(ParsedIntent(IntentType.SEARCH_FILES, {"query": "zzz-nothing"}))
    assert r.success is True
    assert "couldn't find" in r.response_text.lower()
    print("  file_search_no_match_is_clean passed")


def test_file_search_honors_limit():
    root = Path(tempfile.mkdtemp())
    paths = [root / f"doc{i}.txt" for i in range(10)]
    ex = FileSearchExecutor(roots=[root], walk=_fake_walk(paths), limit=3)
    r = ex.execute(ParsedIntent(IntentType.SEARCH_FILES, {"query": "doc"}))
    assert r.success is True
    assert "3" in r.response_text
    print("  file_search_honors_limit passed")


# ---------------------------------------------------------------------------
# SystemControlExecutor
# ---------------------------------------------------------------------------


class FakeController:
    def __init__(self, ok=True, detail="done"):
        self.calls = []
        self.ok = ok
        self.detail = detail
        self.raise_now = False

    def __call__(self, action):
        self.calls.append(action)
        if self.raise_now:
            raise RuntimeError("controller exploded")
        return (self.ok, self.detail)


def test_system_control_can_handle_routing():
    ex = SystemControlExecutor()
    assert ex.can_handle(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume", "action": "up"}))
    assert not ex.can_handle(ParsedIntent(IntentType.OPEN_APP, {"app": "x"}))
    print("  system_control_can_handle_routing passed")


def test_system_control_success():
    ctrl = FakeController(ok=True, detail="volume up")
    ex = SystemControlExecutor(controller=ctrl)
    r = ex.execute(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume", "action": "up"}))
    assert r.success is True
    assert "okay" in r.response_text.lower()
    assert len(ctrl.calls) == 1
    print("  system_control_success passed")


def test_system_control_unsupported_target():
    """'not supported' details surface as 'can't control yet' (not an apology)."""
    ctrl = FakeController(ok=False, detail="target wifi not supported yet")
    ex = SystemControlExecutor(controller=ctrl)
    r = ex.execute(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "wifi", "action": "on"}))
    assert r.success is False
    assert "can't control" in r.response_text.lower()
    print("  system_control_unsupported_target passed")


def test_system_control_generic_failure():
    ctrl = FakeController(ok=False, detail="volume via pactl failed: no pulseaudio")
    ex = SystemControlExecutor(controller=ctrl)
    r = ex.execute(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume", "action": "up"}))
    assert r.success is False
    assert "couldn't adjust" in r.response_text.lower()
    print("  system_control_generic_failure passed")


def test_system_control_controller_raises():
    ctrl = FakeController(ok=True)
    ctrl.raise_now = True
    ex = SystemControlExecutor(controller=ctrl)
    r = ex.execute(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume", "action": "up"}))
    assert r.success is False
    assert "went wrong" in r.response_text.lower()
    print("  system_control_controller_raises passed")


# ---------------------------------------------------------------------------
# DefaultCommandExecutor (orchestrator)
# ---------------------------------------------------------------------------


def test_orchestrator_defaults_to_three_subsystems():
    orch = DefaultCommandExecutor(record=False)
    assert len(orch._handlers) == 3
    assert orch.can_handle(ParsedIntent(IntentType.OPEN_APP, {"app": "x"}))
    assert orch.can_handle(ParsedIntent(IntentType.SEARCH_FILES, {"query": "x"}))
    assert orch.can_handle(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume"}))
    print("  orchestrator_defaults_to_three_subsystems passed")


def test_orchestrator_dispatches_to_subsystem():
    handler = AlwaysHandler()
    orch = DefaultCommandExecutor(handlers=[handler], record=False)
    intent = ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"})
    r = orch.execute(intent)
    assert handler.executed is True
    assert r.success is True
    assert r.duration_ms >= 0
    print("  orchestrator_dispatches_to_subsystem passed")


def test_orchestrator_security_block_short_circuits_handler():
    """A failing security gate must prevent any handler from running."""
    handler = AlwaysHandler()
    orch = DefaultCommandExecutor(
        handlers=[handler],
        security_check=lambda intent, cfg: (False, "Blocked: rm -rf"),
        record=False,
    )
    r = orch.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"}, raw_text="open notepad"))
    assert handler.executed is False
    assert r.success is False
    assert "not something i can do" in r.response_text.lower()
    print("  orchestrator_security_block_short_circuits_handler passed")


def test_orchestrator_llm_query_fallback():
    orch = DefaultCommandExecutor(handlers=[], record=False)
    r = orch.execute(ParsedIntent(IntentType.LLM_QUERY, {}, raw_text="why is the sky blue"))
    assert r.success is False
    assert "coming later" in r.response_text.lower()
    print("  orchestrator_llm_query_fallback passed")


def test_orchestrator_plugin_fallback():
    orch = DefaultCommandExecutor(handlers=[], record=False)
    r = orch.execute(ParsedIntent(IntentType.PLUGIN, {}, raw_text="x", plugin_name="notes"))
    assert r.success is False
    assert "plugin" in r.response_text.lower()
    print("  orchestrator_plugin_fallback passed")


def test_orchestrator_unknown_fallback():
    orch = DefaultCommandExecutor(handlers=[], record=False)
    r = orch.execute(ParsedIntent(IntentType.UNKNOWN, {}, raw_text="blorp"))
    assert r.success is False
    assert "not sure how" in r.response_text.lower()
    print("  orchestrator_unknown_fallback passed")


def test_orchestrator_writes_command_and_audit():
    """On success, the executor stamps both the commands and audit_log rows."""
    cmd_repo = FakeCommandRepo()
    audit_repo = FakeAuditRepo()
    handler = AlwaysHandler()
    orch = DefaultCommandExecutor(
        handlers=[handler],
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        session_id="sess-1",
        record=True,
    )
    intent = ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"}, raw_text="open notepad")
    orch.execute(intent)

    assert len(cmd_repo.inserts) == 1
    ins = cmd_repo.inserts[0]
    assert ins["session_id"] == "sess-1"
    assert ins["transcript"] == "open notepad"
    assert ins["intent"] == "OPEN_APP"
    assert ins["entities"] == {"app": "notepad"}
    assert ins["success"] is True

    assert len(audit_repo.log_calls) == 1
    audit = audit_repo.log_calls[0]
    assert audit["action"] == "OPEN_APP"
    assert audit["blocked"] is False
    assert audit["command_id"] == 1  # the id the fake command repo returned
    print("  orchestrator_writes_command_and_audit passed")


def test_orchestrator_audit_risk_level_system_ctrl():
    """SYSTEM_CTRL writes are tagged MEDIUM risk in the audit log."""
    cmd_repo = FakeCommandRepo()
    audit_repo = FakeAuditRepo()
    ctrl = FakeController(ok=True, detail="ok")
    orch = DefaultCommandExecutor(
        handlers=[SystemControlExecutor(controller=ctrl)],
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        record=True,
    )
    orch.execute(ParsedIntent(IntentType.SYSTEM_CTRL, {"target": "volume", "action": "up"}))
    assert audit_repo.log_calls[0]["risk_level"] == "MEDIUM"
    print("  orchestrator_audit_risk_level_system_ctrl passed")


def test_orchestrator_blocked_intent_logs_blocked():
    """A security-blocked intent still writes a record, with blocked=True."""
    cmd_repo = FakeCommandRepo()
    audit_repo = FakeAuditRepo()
    handler = AlwaysHandler()
    orch = DefaultCommandExecutor(
        handlers=[handler],
        security_check=lambda i, c: (False, "Blocked: dangerous"),
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        record=True,
    )
    orch.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "x"}, raw_text="x"))
    assert cmd_repo.inserts[0]["success"] is False
    assert audit_repo.log_calls[0]["blocked"] is True
    assert audit_repo.log_calls[0]["risk_level"] == "HIGH"
    print("  orchestrator_blocked_intent_logs_blocked passed")


def test_orchestrator_record_false_skips_db():
    """record=False (or None repos) must not touch the DB at all."""
    cmd_repo = FakeCommandRepo()
    audit_repo = FakeAuditRepo()
    orch = DefaultCommandExecutor(
        handlers=[AlwaysHandler()],
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        record=False,
    )
    orch.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"}))
    assert cmd_repo.inserts == []
    assert audit_repo.log_calls == []
    print("  orchestrator_record_false_skips_db passed")


def test_orchestrator_no_repos_does_not_crash():
    """With both repos None the executor still runs and returns a result."""
    orch = DefaultCommandExecutor(handlers=[AlwaysHandler()], record=True)
    r = orch.execute(ParsedIntent(IntentType.OPEN_APP, {"app": "notepad"}))
    assert r.success is True
    print("  orchestrator_no_repos_does_not_crash passed")


def test_orchestrator_security_adapter_integration():
    """Integration test: SecurityManager + adapter blocks dangerous intent and writes audit."""
    import sqlite3
    from jarvis.db.schema import SCHEMA_SQL
    from jarvis.db.repositories import CommandRepository, AuditRepository
    from jarvis.security.security_manager import SecurityManager
    from jarvis.execution.security_adapter import make_security_check

    # Setup in-memory DB
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    # Create SecurityManager and adapter
    security_mgr = SecurityManager(conn)
    security_check = make_security_check(security_mgr)

    # Create executor with security and DB repos
    cmd_repo = CommandRepository(conn)
    audit_repo = AuditRepository(conn)

    orch = DefaultCommandExecutor(
        security_check=security_check,
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        record=True,
    )

    # Test: blocked dangerous pattern (rm -rf /)
    intent = ParsedIntent(IntentType.LLM_QUERY, {}, raw_text="rm -rf /", source="regex")
    result = orch.execute(intent)

    assert result.success is False
    assert "not something i can do" in result.response_text.lower()

    # Verify command record
    commands = conn.execute("SELECT * FROM commands").fetchall()
    assert len(commands) == 1
    assert commands[0]["success"] == 0  # False

    # Verify audit log: SecurityManager writes INTENT_CHECK, executor writes post-execution
    # This is the double-audit issue noted in the handoff - we expect 2 rows
    audit_rows = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    assert len(audit_rows) == 2

    # First: SecurityManager pre-check
    assert audit_rows[0]["action"] == "INTENT_CHECK_LLM_QUERY"
    assert audit_rows[0]["blocked"] == 1
    assert audit_rows[0]["risk_level"] == "HIGH"
    assert audit_rows[0]["command_id"] is None  # command_id not known yet

    # Second: executor post-execution
    assert audit_rows[1]["action"] == "LLM_QUERY"
    assert audit_rows[1]["blocked"] == 1
    assert audit_rows[1]["risk_level"] == "HIGH"
    assert audit_rows[1]["command_id"] == 1

    print("  orchestrator_security_adapter_integration passed")


def test_orchestrator_system_ctrl_shutdown_vs_restart_consistency():
    """SYSTEM_CTRL shutdown is blocked by pattern, restart/sleep/lock are allowed (MEDIUM).

    This is the inconsistency noted in the handoff - flag to Dev A.
    """
    import sqlite3
    from jarvis.db.schema import SCHEMA_SQL
    from jarvis.db.repositories import CommandRepository, AuditRepository
    from jarvis.security.security_manager import SecurityManager
    from jarvis.execution.security_adapter import make_security_check

    # Setup in-memory DB
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    # Create SecurityManager and adapter
    security_mgr = SecurityManager(conn)
    security_check = make_security_check(security_mgr)

    # Create executor with security and DB repos
    cmd_repo = CommandRepository(conn)
    audit_repo = AuditRepository(conn)

    orch = DefaultCommandExecutor(
        security_check=security_check,
        command_repo=cmd_repo,
        audit_repo=audit_repo,
        record=True,
    )

    def get_audit_count():
        return len(conn.execute("SELECT * FROM audit_log").fetchall())

    # Test shutdown - blocked by "shutdown" pattern
    intent = ParsedIntent(
        IntentType.SYSTEM_CTRL,
        {"target": "pc", "action": "shutdown"},
        raw_text="shutdown",
        source="regex",
    )
    result = orch.execute(intent)
    assert result.success is False
    assert "not something i can do" in result.response_text.lower()
    audits = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    assert audits[-2]["blocked"] == 1  # SecurityManager pre-check
    assert audits[-2]["risk_level"] == "HIGH"

    # Test restart - allowed as MEDIUM (no "restart" in blocked_patterns)
    # Note: this will fail execution because "pc" target not supported, but security passes
    intent = ParsedIntent(
        IntentType.SYSTEM_CTRL,
        {"target": "pc", "action": "restart"},
        raw_text="restart",
        source="regex",
    )
    result = orch.execute(intent)
    # Security passes (MEDIUM), execution fails (unsupported target)
    audits = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    assert audits[-2]["blocked"] == 0  # SecurityManager pre-check
    assert audits[-2]["risk_level"] == "MEDIUM"

    # Test sleep - allowed as MEDIUM
    intent = ParsedIntent(
        IntentType.SYSTEM_CTRL,
        {"target": "pc", "action": "sleep"},
        raw_text="sleep",
        source="regex",
    )
    result = orch.execute(intent)
    audits = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    assert audits[-2]["blocked"] == 0
    assert audits[-2]["risk_level"] == "MEDIUM"

    # Test lock - allowed as MEDIUM
    intent = ParsedIntent(
        IntentType.SYSTEM_CTRL, {"target": "pc", "action": "lock"}, raw_text="lock", source="regex"
    )
    result = orch.execute(intent)
    audits = conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    assert audits[-2]["blocked"] == 0
    assert audits[-2]["risk_level"] == "MEDIUM"

    print("  orchestrator_system_ctrl_shutdown_vs_restart_consistency passed")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def main():
    tests = [
        test_execution_result_defaults,
        test_command_executor_is_abc,
        test_app_launcher_can_handle_routing,
        test_app_launcher_missing_entity,
        test_app_launcher_unknown_app,
        test_app_launcher_known_app_invokes_opener,
        test_app_launcher_opener_failure,
        test_file_search_can_handle_routing,
        test_file_search_missing_query,
        test_file_search_finds_matches,
        test_file_search_no_match_is_clean,
        test_file_search_honors_limit,
        test_system_control_can_handle_routing,
        test_system_control_success,
        test_system_control_unsupported_target,
        test_system_control_generic_failure,
        test_system_control_controller_raises,
        test_orchestrator_defaults_to_three_subsystems,
        test_orchestrator_dispatches_to_subsystem,
        test_orchestrator_security_block_short_circuits_handler,
        test_orchestrator_llm_query_fallback,
        test_orchestrator_plugin_fallback,
        test_orchestrator_unknown_fallback,
        test_orchestrator_writes_command_and_audit,
        test_orchestrator_audit_risk_level_system_ctrl,
        test_orchestrator_blocked_intent_logs_blocked,
        test_orchestrator_record_false_skips_db,
        test_orchestrator_no_repos_does_not_crash,
        test_orchestrator_security_adapter_integration,
        test_orchestrator_system_ctrl_shutdown_vs_restart_consistency,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} execution tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
