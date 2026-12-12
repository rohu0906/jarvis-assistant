#!/usr/bin/env python3
"""
M2 smoke demo: run text commands through the real intent parser and the
real execution engine, showing exactly what each stage does.

This is the M2 "see it work" check for the five Dev B tasks (intent
classifier, entity extraction, app launch, file search, system control)
without needing a microphone — audio was already proven in M1.

Usage:
    python scripts/m2_smoke_demo.py            # dry-run: NO OS side effects
    python scripts/m2_smoke_demo.py --live     # real actions: launches
                                                # notepad, bumps volume,
                                                # searches your home dir
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Same sys.path convention as the unit tests / round_trip_demo.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from jarvis.execution.app_launcher import AppLauncherExecutor
from jarvis.execution.base import CommandExecutor
from jarvis.execution.default_executor import DefaultCommandExecutor
from jarvis.execution.file_search import FileSearchExecutor
from jarvis.execution.system_control import SystemControlAction, SystemControlExecutor
from jarvis.parser.intent_parser import HybridIntentParser

DEMO_COMMANDS = [
    "open notepad",
    "turn the volume up",
    "find config.yaml",
]


def _make_dry_handlers() -> list[CommandExecutor]:
    """Subsystems with fakes injected for the OS-facing seams only.

    File search is read-only, so it runs for real even in dry mode.
    """

    def fake_opener(argv: list[str]) -> None:
        print(f"        [dry-run] would launch: {' '.join(argv)}")

    def fake_controller(action: SystemControlAction) -> tuple[bool, str]:
        print(f"        [dry-run] would run: {action.target} {action.action}")
        return True, f"dry-run {action.target} {action.action}"

    return [
        AppLauncherExecutor(opener=fake_opener),
        FileSearchExecutor(),
        SystemControlExecutor(controller=fake_controller),
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description="Jarvis M2 text smoke demo.")
    ap.add_argument(
        "--live",
        action="store_true",
        help="Perform real OS actions (launch apps, adjust volume).",
    )
    args = ap.parse_args()

    parser = HybridIntentParser()
    # handlers=None -> the executor builds the real default subsystems.
    handlers = _make_dry_handlers() if not args.live else None
    executor = DefaultCommandExecutor(handlers=handlers, record=False)

    mode = "LIVE (real OS actions)" if args.live else "DRY-RUN (no OS side effects)"
    print(f"M2 smoke demo — {mode}\n")

    for cmd in DEMO_COMMANDS:
        intent = parser.parse(cmd)
        result = executor.execute(intent)
        print(f"  command:  {cmd!r}")
        print(
            f"  parsed:   intent={intent.intent.value}  "
            f"entities={intent.entities}  source={intent.source}  "
            f"confidence={intent.confidence}"
        )
        print(f"  result:   success={result.success}")
        print(f"            response: {result.response_text!r}")
        print(f"            detail:   {result.detail!r}")
        print()

    print("Demo complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
