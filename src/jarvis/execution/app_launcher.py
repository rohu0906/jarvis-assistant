"""
App-launch subsystem.

Resolves the canonical app name from a ``OPEN_APP`` intent to a concrete
launch command and starts it, so Jarvis can "open X" on the user's machine.

Design notes:
- The parser already resolves the spoken target to a *canonical* app name
  (via its fuzzy app registry), so ``entities["app"]`` is a clean key we can
  look up. The name -> command mapping is user/machine specific, so it lives
  in a :data:`launch_map` injected at construction time (typically from
  config, see ``05_Backend_Schema.md`` §4); :func:`default_launch_map` provides
  a sensible cross-platform starting set.
- The actual process spawn is an injected :data:`opener` callable so the unit
  tests never launch a real app. The default opener uses only the stdlib
  and detaches the child so Jarvis's own process does not wait on it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from typing import Any, TypeAlias

from jarvis.parser.base import ParsedIntent

from .base import CommandExecutor, ExecutionResult

# An argv list. The first element is the program (resolved via PATH on POSIX,
# or a known exe/.cmd on Windows); the rest are arguments.
AppLaunchSpec = list[str]

# opener signature: (argv: list[str]) -> None. Raises on failure.
Opener: TypeAlias = "Callable[[list[str]], None]"


def default_launch_map() -> dict[str, AppLaunchSpec]:
    """A small, overridable name -> argv map for the current platform.

    Keys are lower-case canonical names the parser's app registry is likely
    to emit. Real deployments should load this from config so each user maps
    to *their* machines' commands.
    """
    if sys.platform.startswith("win"):
        # "terminal" prefers Windows Terminal (`wt`) when it is on PATH;
        # otherwise fall back to PowerShell via `cmd /c start` which launches
        # a truly independent console window that stays open even with
        # DEVNULL stdio. `wt` and `powershell -NoExit` both fail with DEVNULL.
        terminal = ["wt"] if shutil.which("wt") else ["cmd", "/c", "start", "", "powershell"]
        return {
            "notepad": ["notepad"],
            "calculator": ["calc"],
            "paint": ["mspaint"],
            "file explorer": ["explorer"],
            "explorer": ["explorer"],
            # bare "cmd"/"powershell" with DEVNULL stdio flash-close; launch
            # them via `start` so they get their own persistent console window
            # (same pattern as the "terminal" fallback).
            "command prompt": ["cmd", "/c", "start", "", "cmd"],
            "powershell": ["cmd", "/c", "start", "", "powershell"],
            "vs code": ["code"],
            "code": ["code"],
            "terminal": terminal,
        }
    if sys.platform == "darwin":
        return {
            "finder": ["open", "-a", "Finder"],
            "terminal": ["open", "-a", "Terminal"],
            "calculator": ["open", "-a", "Calculator"],
            "system settings": ["open", "-a", "System Settings"],
            "settings": ["open", "-a", "System Settings"],
        }
    # Linux / other POSIX
    return {
        "terminal": ["x-terminal-emulator"],
        "file manager": ["nautilus"],
        "nautilus": ["nautilus"],
        "firefox": ["firefox"],
        "chromium": ["chromium"],
    }


def _default_opener(argv: list[str]) -> None:
    """Spawn *argv* as a detached background process (stdlib only)."""
    popen_kwargs: dict[str, Any] = dict(
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if os.name == "posix":
        popen_kwargs["start_new_session"] = True
    else:  # Windows: console apps (cmd, powershell) must get their OWN
        # console window, or they attach to the parent console and never
        # become visible. CREATE_NEW_CONSOLE makes "open terminal" actually
        # pop a window; CREATE_NEW_PROCESS_GROUP keeps the child from
        # terminating Jarvis with us (Ctrl+C isolation). GUI apps (notepad,
        # explorer) ignore the console flag harmlessly.
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    subprocess.Popen(argv, **popen_kwargs)


class AppLauncherExecutor(CommandExecutor):
    """Opens applications by canonical name."""

    def __init__(
        self,
        launch_map: Mapping[str, AppLaunchSpec] | None = None,
        opener: Opener | None = None,
    ) -> None:
        """
        Args:
            launch_map: Canonical (lower-case) app name -> argv. Defaults to
                :func:`default_launch_map`.
            opener: Callable ``argv -> None`` that performs the launch.
                Defaults to a detached :func:`subprocess.Popen`.
        """
        self._launch_map = {
            k.lower(): list(v) for k, v in (launch_map or default_launch_map()).items()
        }
        self._opener = opener or _default_opener

    def can_handle(self, intent: ParsedIntent) -> bool:
        from jarvis.parser.base import IntentType

        return intent.intent is IntentType.OPEN_APP

    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        app = intent.entities.get("app", "").strip()
        if not app:
            return ExecutionResult(
                success=False,
                response_text="Which app would you like me to open?",
                detail="OPEN_APP intent with no 'app' entity",
            )

        argv = self._launch_map.get(app.lower())
        if argv is None:
            return ExecutionResult(
                success=False,
                response_text=f"I don't have a launch mapping for {app!r} yet.",
                detail=f"no launch_map entry for {app!r}",
            )

        try:
            self._opener(argv)
        except Exception as exc:  # report any spawn failure as a result
            return ExecutionResult(
                success=False,
                response_text=f"I couldn't launch {app!r}.",
                detail=f"opener raised: {exc}",
            )
        return ExecutionResult(
            success=True,
            response_text=f"Opening {app}.",
            detail=f"launched argv={argv}",
        )
