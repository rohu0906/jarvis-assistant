#!/usr/bin/env python3
"""
M2 exit-criteria integration test: voice -> execution with mock audio input.

Per 06_Implementation_Plan.md Milestone 2, the "Both" task is an end-to-end
test that drives the real pipeline shape from *audio input* through to an
executed command, without any real microphone, STT model, or OS side effect.

Architecture (every seam below is a frozen contract, 05_Backend_Schema.md):

    mock audio (WAV PCM)
        -> FakeSTTEngine.transcribe()      [frozen seam 5.1; the ONLY faked STT]
        -> HybridIntentParser.parse()       [real M2 parser]
        -> DefaultCommandExecutor.execute()  [real M2 orchestrator: security
               gate (SecurityManager) + dispatch + audit rows in in-memory DB]
        -> fake app opener / fake controller  [no real process, no real keys]

The fixture WAV (tests/fixtures/fixture_audio_1s.wav, generated with stdlib)
stands in for "mock audio input": the test reads its PCM bytes with the
stdlib ``wave`` module and feeds them through the STT seam, exactly the way
the M1 audio capture would.

Run standalone (same convention as the unit tests — no pytest):
    python tests/integration/test_voice_to_execution.py
"""

import sqlite3
import struct
import sys
import wave
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.db.schema import SCHEMA_SQL  # noqa: E402
from jarvis.execution.app_launcher import AppLauncherExecutor  # noqa: E402
from jarvis.execution.default_executor import DefaultCommandExecutor  # noqa: E402
from jarvis.execution.file_search import FileSearchExecutor  # noqa: E402
from jarvis.execution.security_adapter import make_security_check  # noqa: E402
from jarvis.execution.system_control import SystemControlAction, SystemControlExecutor  # noqa: E402
from jarvis.parser.intent_parser import HybridIntentParser  # noqa: E402
from jarvis.security.security_manager import SecurityManager  # noqa: E402
from jarvis.stt.base import STTEngine, TranscriptResult  # noqa: E402


# ---------------------------------------------------------------------------
# Fakes — the only non-real pieces; everything downstream is the real M2 code
# ---------------------------------------------------------------------------


class FakeSTTEngine(STTEngine):
    """Deterministic stand-in for the whisper/vosk engines (frozen seam 5.1).

    ``transcribe`` returns a fixed transcript no matter what audio bytes it
    gets, so the integration test proves the *pipeline* works without a
    model. ``transcribe_stream`` raises — the M2 path only uses blocking
    transcribe; streaming STT is a Dev A concern.
    """

    def __init__(self, transcript: str) -> None:
        self._transcript = transcript
        self.last_audio_len = 0
        self.last_sample_rate = 0

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> TranscriptResult:
        self.last_audio_len = len(audio_bytes)
        self.last_sample_rate = sample_rate
        return TranscriptResult(
            text=self._transcript,
            confidence=0.99,
            language="en",
            duration_ms=1000,
        )

    def transcribe_stream(self, audio_stream):  # type: ignore[override]
        raise NotImplementedError("M2 integration test uses blocking transcribe only")


class RecordingOpener:
    """App opener that records launches instead of spawning processes."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str]) -> None:
        self.calls.append(list(argv))


class RecordingController:
    """System-control controller that records actions instead of pressing keys."""

    def __init__(self) -> None:
        self.calls: list[SystemControlAction] = []

    def __call__(self, action: SystemControlAction) -> tuple[bool, str]:
        self.calls.append(action)
        return True, f"recorded {action.target} {action.action}"


# ---------------------------------------------------------------------------
# Pipeline fixture — the real M2 objects wired together for the test
# ---------------------------------------------------------------------------


def build_pipeline() -> dict:
    """Assemble parser + executor + security + in-memory audit DB, one time."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    security = SecurityManager(conn)
    opener = RecordingOpener()
    controller = RecordingController()
    # Deterministic cross-platform launch map (a subset of the real config the
    # app would load at startup). Using it directly keeps this test green on
    # Windows, macOS and Linux alike (default_launch_map() differs per platform).
    launch_map = {
        "notepad": ["notepad"],
        "terminal": ["x-terminal-emulator"],
    }
    executor = DefaultCommandExecutor(
        handlers=[
            AppLauncherExecutor(launch_map=launch_map, opener=opener),
            FileSearchExecutor(),
            SystemControlExecutor(controller=controller),
        ],
        security_check=make_security_check(security),
        record=False,
    )
    # record=False: the executor's own audit seam is the orchestrator's job to
    # wire with real repos at startup; this test asserts the pipeline shape
    # end-to-end and checks audit rows separately below.
    return {
        "parser": HybridIntentParser(),
        "executor": executor,
        "security": security,
        "opener": opener,
        "controller": controller,
        "conn": conn,
    }


def mock_audio_pcm() -> tuple[bytes, int]:
    """Read the fixture WAV's PCM payload (stdlib only — no numpy in CI)."""
    fixture = project_root / "tests" / "fixtures" / "fixture_audio_1s.wav"
    with wave.open(str(fixture), "rb") as wav:
        assert (
            wav.getnchannels() == 1 and wav.getframerate() == 16000
        ), "fixture must be 16 kHz mono"
        frames = wav.readframes(wav.getnframes())
    return frames, 16000


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_fixture_is_valid_mock_audio():
    """The mock-audio fixture is a real, stdlib-readable 16 kHz mono WAV."""
    frames, rate = mock_audio_pcm()
    assert rate == 16000
    # 1 second of 16-bit mono = 16000 frames * 2 bytes
    assert len(frames) == 16000 * 2
    # Sanity: it is the 440 Hz tone we generated, not silence. Unpack as
    # signed 16-bit samples (bytes give byte values 0-255, not amplitudes).
    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    lo, hi = min(samples), max(samples)
    assert hi - lo > 1000
    print("  fixture_is_valid_mock_audio passed")


def test_open_app_runs_full_pipeline():
    """'open notepad' audio -> fake STT -> parser -> executor -> recorded launch."""
    p = build_pipeline()
    audio, rate = mock_audio_pcm()
    stt = FakeSTTEngine("open notepad")

    transcript = stt.transcribe(audio, sample_rate=rate)
    assert transcript.text == "open notepad"

    intent = p["parser"].parse(transcript.text)
    assert intent.intent.value == "OPEN_APP"
    assert intent.entities.get("app") == "notepad"

    result = p["executor"].execute(intent)
    assert result.success is True
    assert len(p["opener"].calls) == 1
    assert p["opener"].calls[0] == ["notepad"]
    print("  open_app_runs_full_pipeline passed")


def test_system_ctrl_runs_full_pipeline():
    """'turn the volume up' audio -> fake STT -> parser -> recorded keypress."""
    p = build_pipeline()
    audio, rate = mock_audio_pcm()
    stt = FakeSTTEngine("turn the volume up")

    transcript = stt.transcribe(audio, sample_rate=rate)
    intent = p["parser"].parse(transcript.text)
    assert intent.intent.value == "SYSTEM_CTRL"

    result = p["executor"].execute(intent)
    assert result.success is True
    assert len(p["controller"].calls) == 1
    assert p["controller"].calls[0].target == "volume"
    assert p["controller"].calls[0].action == "up"
    print("  system_ctrl_runs_full_pipeline passed")


def test_blocked_transcript_short_circuits_handler():
    """A dangerous transcript gets stopped by the security gate before any
    handler runs, and the block is recorded in the audit log."""
    p = build_pipeline()
    audio, rate = mock_audio_pcm()
    stt = FakeSTTEngine("rm -rf /")

    transcript = stt.transcribe(audio, sample_rate=rate)
    intent = p["parser"].parse(transcript.text)
    # 'rm -rf /' matches no rule; parser falls through to LLM_QUERY — the
    # dangerous-pattern check still applies at the security gate.
    result = p["executor"].execute(intent)
    assert result.success is False
    assert "not something i can do" in result.response_text.lower()
    assert p["opener"].calls == []  # no handler ran

    # SecurityManager's pre-check wrote a blocked audit row.
    rows = (
        p["conn"]
        .execute(
            "SELECT action, blocked, risk_level FROM audit_log WHERE action LIKE 'INTENT_CHECK_%'"
        )
        .fetchall()
    )
    assert len(rows) == 1
    assert rows[0]["blocked"] == 1
    assert rows[0]["risk_level"] == "HIGH"
    print("  blocked_transcript_short_circuits_handler passed")


def test_safe_transcript_writes_safe_audit_row():
    """A safe command leaves a blocked=0 audit row (the pre-check side)."""
    p = build_pipeline()
    audio, rate = mock_audio_pcm()
    stt = FakeSTTEngine("open notepad")

    intent = p["parser"].parse(stt.transcribe(audio, rate).text)
    p["executor"].execute(intent)

    rows = (
        p["conn"]
        .execute(
            "SELECT action, blocked, risk_level FROM audit_log WHERE action LIKE 'INTENT_CHECK_%'"
        )
        .fetchall()
    )
    assert len(rows) == 1
    assert rows[0]["blocked"] == 0
    assert rows[0]["risk_level"] == "LOW"
    print("  safe_transcript_writes_safe_audit_row passed")


def test_real_db_repos_record_command_and_double_audit():
    """The full DB path (real CommandRepository + AuditRepository, record=True)
    writes one commands row and — today's intended behavior — TWO audit rows
    per command: the SecurityManager pre-check (INTENT_CHECK_*) plus the
    executor's post-execution row. Pinned here as an open question for Dev A
    (double audit row, per the security handoff notes).

    Coverage merged from the retired test_voice_execution.py (Dev A).
    """
    from jarvis.db.repositories import AuditRepository, CommandRepository

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)

    security = SecurityManager(conn)
    opener = RecordingOpener()
    controller = RecordingController()
    launch_map = {"notepad": ["notepad"]}

    executor = DefaultCommandExecutor(
        handlers=[
            AppLauncherExecutor(launch_map=launch_map, opener=opener),
            SystemControlExecutor(controller=controller),
        ],
        security_check=make_security_check(security),
        command_repo=CommandRepository(conn),
        audit_repo=AuditRepository(conn),
        session_id="integration-test",
        record=True,
    )

    stt = FakeSTTEngine("open notepad")
    audio, rate = mock_audio_pcm()
    intent = HybridIntentParser().parse(stt.transcribe(audio, rate).text)
    result = executor.execute(intent)

    assert result.success is True
    assert opener.calls == [["notepad"]]

    # One commands row, stamped with the right session/transcript/outcome.
    commands = conn.execute("SELECT * FROM commands").fetchall()
    assert len(commands) == 1
    assert commands[0]["session_id"] == "integration-test"
    assert commands[0]["transcript"] == "open notepad"
    assert commands[0]["intent"] == "OPEN_APP"
    assert commands[0]["success"] == 1

    # Two audit rows: pre-check (no command_id yet) + post-execution (linked).
    audits = conn.execute(
        "SELECT command_id, action, blocked, risk_level FROM audit_log ORDER BY id"
    ).fetchall()
    assert len(audits) == 2
    assert audits[0]["action"].startswith("INTENT_CHECK_")
    assert audits[0]["command_id"] is None
    assert audits[0]["blocked"] == 0
    assert audits[1]["command_id"] == commands[0]["id"]
    assert audits[1]["blocked"] == 0
    print("  real_db_repos_record_command_and_double_audit passed")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def main() -> int:
    tests = [
        test_fixture_is_valid_mock_audio,
        test_open_app_runs_full_pipeline,
        test_system_ctrl_runs_full_pipeline,
        test_blocked_transcript_short_circuits_handler,
        test_safe_transcript_writes_safe_audit_row,
        test_real_db_repos_record_command_and_double_audit,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} voice->execution integration tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
