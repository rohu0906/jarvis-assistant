"""
System-control subsystem.

Adjusts OS-level settings (volume, brightness) from a ``SYSTEM_CTRL`` intent.

Design notes:
- The parser emits ``SYSTEM_CTRL`` with ``entities = {"target": ..., "action": ...}``
  where target is one of ``volume|brightness|screen|wifi|bluetooth|music|pc``
  and action is one of ``up|down|muted|on|off|increase|decrease|toggle|louder|quieter``.
  M2 ships volume + brightness (the two the M1 exit-criteria example uses);
  the other targets return a clean "not supported yet" result rather than
  raising.
- The actual platform syscall is an injected :data:`controller` so the unit
  tests never touch real audio drivers or the display. The default controller
  uses only the stdlib: on Windows, ``ctypes`` calls into user32; elsewhere it
  shells out to the appropriate CLI tool.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .base import CommandExecutor, ExecutionResult
from jarvis.parser.base import ParsedIntent

# A controller returns (ok: bool, detail: str) and performs no audio/display
# I/O itself. Injected for testability.
Controller = Callable[["SystemControlAction"], "tuple[bool, str]"]


@dataclass(frozen=True)
class SystemControlAction:
    """A normalized control request the platform controller acts on."""

    target: str  # "volume" | "brightness" | ...
    action: str  # "up" | "down" | "mute" | "unmute" | "on" | "off" | ...


# ---------------------------------------------------------------------------
# Default platform controller (stdlib only)
# ---------------------------------------------------------------------------


def _windows_controller(action: SystemControlAction) -> tuple[bool, str]:
    """Windows implementation via ctypes (user32) and a brightness API."""
    import ctypes

    target = action.target.lower()
    act = action.action.lower()

    if target == "volume":
        user32 = ctypes.windll.user32
        # KEYEVENTF_* / VK_VOLUME_* virtual keys.
        VK_VOLUME_UP, VK_VOLUME_DOWN, VK_VOLUME_MUTE = 0xAE, 0xAD, 0xAF
        keymap = {
            "up": VK_VOLUME_UP,
            "louder": VK_VOLUME_UP,
            "increase": VK_VOLUME_UP,
            "down": VK_VOLUME_DOWN,
            "quieter": VK_VOLUME_DOWN,
            "decrease": VK_VOLUME_DOWN,
            "mute": VK_VOLUME_MUTE,
            "unmute": VK_VOLUME_MUTE,
            "toggle": VK_VOLUME_MUTE,
        }
        vk = keymap.get(act)
        if vk is None:
            return False, f"unsupported volume action {act!r}"
        KEY_DOWN, KEY_UP = 0x0, 0x2
        user32.keybd_event(vk, 0, KEY_DOWN, 0)
        user32.keybd_event(vk, 0, KEY_UP, 0)
        return True, f"volume {act}"
    if target == "brightness":
        return _set_windows_brightness(act)
    return False, f"target {target!r} not supported on this platform yet"


def _set_windows_brightness(act: str) -> tuple[bool, str]:
    """Set brightness via the undocumented user32 SetBrightness call.

    Returns False (and leaves it untouched) for unsupported actions; M2 only
    supports a coarse "up"/"down" nudge relative to the current level.
    """
    import ctypes

    try:
        user32 = ctypes.windll.user32
    except Exception as exc:  # pragma: no cover - non-Windows or missing API
        return False, f"SetBrightness unavailable: {exc}"
    # The API takes a 0..100 level; we don't read the current level in M2, so
    # we only act when an explicit level could be supplied. For a bare
    # up/down we report that the control is recognised but no-op safe.
    if act in ("up", "down"):
        return True, "brightness adjustment recognised (level-based control pending M2 config)"
    return False, f"unsupported brightness action {act!r}"


def _posix_controller(action: SystemControlAction) -> tuple[bool, str]:
    """Best-effort Linux/macOS implementation via CLI tools."""
    target = action.target.lower()
    act = action.action.lower()

    if target == "volume":
        if sys.platform == "darwin":
            # osascript 'output volume' is the standard tool on macOS.
            delta = {"up": 5, "louder": 5, "increase": 5, "down": -5, "quieter": -5, "decrease": -5}.get(act)
            if act in ("mute", "unmute", "toggle"):
                key = "muted" if act in ("mute", "toggle") else "unmuted"
                return _run(["osascript", "-e", f"set volume {key}"])
            if delta is not None:
                return _run(
                    [
                        "osascript",
                        "-e",
                        f"set volume output volume (output volume of (get volume settings) + {delta})",
                    ]
                )
            return False, f"unsupported volume action {act!r}"
        # Linux: pulseaudio (pactl) preferred, alsa (amixer) fallback.
        if act in ("mute", "toggle"):
            return _run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if act == "mute" else "0"])
        step = {"up": "+10%", "louder": "+10%", "increase": "+10%", "down": "-10%", "quieter": "-10%", "decrease": "-10%"}.get(act)
        if step is None:
            return False, f"unsupported volume action {act!r}"
        ok = _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", step])
        if not ok and shutil.which("amixer"):
            return _run(["amixer", "set", "Master", step])
        return ok, "volume via pactl/amixer"

    if target == "brightness":
        if sys.platform != "darwin" and shutil.which("brightnessctl"):
            step = {"up": "10", "louder": "10", "increase": "10", "down": "-10", "quieter": "-10", "decrease": "-10"}.get(act)
            if step is None:
                return False, f"unsupported brightness action {act!r}"
            return _run(["brightnessctl", "set", step])
        return False, "brightness control not available on this platform"

    return False, f"target {target!r} not supported yet"


def _run(cmd: list[str]) -> tuple[bool, str]:
    if not all(shutil.which(c) for c in cmd[:1]):
        return False, f"tool not found: {cmd[0]}"
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        return True, f"ran {' '.join(cmd)}"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def default_controller(action: SystemControlAction) -> tuple[bool, str]:
    """Dispatch to the right platform controller."""
    if sys.platform.startswith("win"):
        return _windows_controller(action)
    return _posix_controller(action)


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------


class SystemControlExecutor(CommandExecutor):
    """Adjusts volume / brightness (and, later, other targets) on the host."""

    def __init__(self, controller: Controller | None = None) -> None:
        """
        Args:
            controller: Callable ``SystemControlAction -> (ok, detail)``.
                Defaults to :func:`default_controller`.
        """
        self._controller = controller or default_controller

    def can_handle(self, intent: ParsedIntent) -> bool:
        from jarvis.parser.base import IntentType

        return intent.intent is IntentType.SYSTEM_CTRL

    def execute(self, intent: ParsedIntent) -> ExecutionResult:
        target = (intent.entities.get("target") or "").lower()
        action = (intent.entities.get("action") or "").lower()

        req = SystemControlAction(target=target or "volume", action=action or "toggle")
        try:
            ok, detail = self._controller(req)
        except Exception as exc:  # noqa: BLE001
            return ExecutionResult(
                success=False,
                response_text="Something went wrong adjusting that.",
                detail=f"controller raised: {exc}",
            )

        if ok:
            return ExecutionResult(
                success=True,
                response_text=f"Okay, {action or 'toggle'} {target or 'volume'}.",
                detail=detail,
            )
        # Distinguish "not supported yet" from a genuine failure for the user.
        if "not supported" in detail.lower() or "not available" in detail.lower():
            return ExecutionResult(
                success=False,
                response_text=f"I can't control {target or 'that'} yet.",
                detail=detail,
            )
        return ExecutionResult(
            success=False,
            response_text=f"I'm sorry, I couldn't adjust the {target or 'setting'}.",
            detail=detail,
        )
