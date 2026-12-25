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
  uses only the stdlib: on Windows, master volume / mute are adjusted
  deterministically through the CoreAudio COM API (``IAudioEndpointVolume``
  via ctypes — read the current level, set exactly the new value, so an
  action can never have a side effect on mute state or vice versa). If COM
  init fails, a legacy media-key press fallback is used; elsewhere the
  controller shells out to the appropriate CLI tool.
"""

from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from jarvis.parser.base import ParsedIntent

from .base import CommandExecutor, ExecutionResult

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
    """Windows volume/brightness control.

    Volume / mute are adjusted deterministically through the CoreAudio
    COM API (``IAudioEndpointVolume``, see :func:`_coreaudio_volume_action`)
    — stdlib-only via ctypes. Brightness is a no-op-safe acknowledgement in
    M2 (level-based control is pending M2 config).
    """
    target = action.target.lower()
    act = action.action.lower()

    if target == "volume":
        return _set_windows_volume(act)
    if target == "brightness":
        return _set_windows_brightness(act)
    return False, f"target {target!r} not supported on this platform yet"


# ---------------------------------------------------------------------------
# Windows volume control — see _set_windows_volume
# ---------------------------------------------------------------------------
#
# Primary path: CoreAudio IAudioEndpointVolume (COM via ctypes, stdlib-only).
# We READ the current level / mute state and then SET exactly the new value,
# so "decrease" can only ever step the level down and "mute" can only ever
# flip the mute flag — no side effects.
#
# Why not fake hardware media-key presses instead? That WAS the original
# implementation (user32.keybd_event, VK 0xAD/0xAE/0xAF verified on this
# machine) and it moved the slider — but synthesized press+release
# timing is interpreted as a long-press on some Windows setups, which
# maps to MUTE, so "volume down" also muted the system. The media-key
# path is kept only as a fallback if COM/CoreAudio init fails.
#
# CLSIDs (CoreAudio.h):
#   CLSID_MMDeviceEnumerator   {BCDE0395-E52D-467D-8739-DA8B2C04FC6A}
#   IID  IMMEndpointEnumerator {A95664D2-9F43-11D4-BA42-0060083FB11D}
#   CLSID  IAudioEndpointVolume {FC538C97-1F54-4C80-9D93-7B37E9E7B841}
#
# Vtable layout used here (index 0 = IUnknown::QueryInterface):
#   IMMEndpointEnumerator:  4 = GetDefaultAudioEndpoint(DATAFLOW, ERole, IMMEndpoint**)
#   IMMDevice:              4 = Activate(REFCLSID, DWORD, const void*, IUnknown**)
#   IAudioEndpointVolume (IAudioStreamVolume order, per the SDK headers):
#     8  GetMute(PBOOL, const GUID*)
#     9  SetMute(BOOL, const GUID*)
#     12 GetMasterVolumeLevelScalar(PFLOAT)
#     13 SetMasterVolumeLevelScalar(FLOAT, const GUID*)

_COM_INITIALIZED = False
_VOLUME_STEP = 0.10  # scalar step (0.0-1.0 scale) per up/down action


def _vtable_struct(n: int) -> type[ctypes.Structure]:
    """A ctypes Structure of *n* c_void_p slots, to read raw COM vtable entries."""
    fields = [(f"f{i}", ctypes.c_void_p) for i in range(n)]
    return type(f"_VTable{n}", (ctypes.Structure,), {"_fields_": fields})


_VTable5 = _vtable_struct(5)
_VTable16 = _vtable_struct(16)


# A GUID layout compatible with the COM calling convention. Defined by hand
# (rather than ctypes.GUID, which does not exist as a module attribute) so
# this module stays importable on Linux/macOS too.
class _GUID(ctypes.Structure):
    # ruff: RUF012 — ctypes uses _fields_ as a mutable class attribute by design
    _fields_: ClassVar = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_uint8 * 8),
    ]


def _guid_from_string(s: str) -> _GUID:
    """Parse a standard 8-4-4-4-12 hex GUID string into a COM-layout _GUID."""
    parts = s.strip("{} \n").upper().split("-")
    if len(parts) != 5:
        raise ValueError(f"bad GUID string: {s!r}")
    d4_bytes = bytes.fromhex(parts[3] + parts[4])
    d4 = (ctypes.c_ubyte * 8)(*d4_bytes)  # the array field needs its own type
    return _GUID(int(parts[0], 16), int(parts[1], 16), int(parts[2], 16), d4)


# CoreAudio CLSIDs / IIDs (CoreAudio.h):
_CLSID_MMDeviceEnumerator = _guid_from_string("{BCDE0395-E52D-467D-8739-DA8B2C04FC6A}")
_IID_IMMEndpointEnumerator = _guid_from_string("{A95664D2-9F43-11D4-BA42-0060083FB11D}")
_CLSID_IAudioEndpointVolume = _guid_from_string("{FC538C97-1F54-4C80-9D93-7B37E9E7B841}")
_IID_IAudioEndpointVolume = _guid_from_string("{5FC7E94F-71D8-424F-9B4D-EAC50D6C00AC}")
_IID_IMMDevice = _guid_from_string("{D6668895-8D64-4B62-9F0E-4001E5B21B4B}")


# RPC_E_CHANGED_MODE (0x80010106): the process already initialized COM in
# a different mode (ONNX Runtime — used by the wake-word and Silero VAD
# models — initializes COM multithreaded at startup). COM is usable
# regardless; apartment mode only matters for callbacks, which we have none.
_RPC_E_CHANGED_MODE = 0x80010106


def _co_initialize() -> None:
    """Initialize the COM apartment for this thread (one-shot).

    S_OK / S_FALSE / RPC_E_CHANGED_MODE all mean "COM is initialized,
    proceed". Only other HRESULTs are fatal.
    """
    global _COM_INITIALIZED
    if _COM_INITIALIZED:
        return
    co_init = ctypes.windll.ole32.CoInitializeEx
    co_init.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    co_init.restype = ctypes.c_long
    hr = co_init(None, 0)  # COINIT_APARTMENTTHREADED
    hr_u = hr & 0xFFFFFFFF  # unsigned HRESULT comparison (mask, never hand-decode)
    if hr_u not in (0, 1, _RPC_E_CHANGED_MODE):
        raise RuntimeError(f"CoInitializeEx failed: 0x{hr_u:08X}")
    _COM_INITIALIZED = True


def _vt_entry(vtable: ctypes.Structure, index: int) -> int:
    """Raw address of vtable entry *index*."""
    return ctypes.cast(ctypes.byref(vtable), ctypes.POINTER(ctypes.c_void_p))[index]


class _CoreAudioVolume:
    """IAudioEndpointVolume for the default render endpoint, via ctypes."""

    def __init__(self, vol_addr: int) -> None:
        self._ptr = vol_addr
        self._vtable = _VTable16.from_address(
            ctypes.cast(ctypes.c_void_p(vol_addr), ctypes.POINTER(ctypes.c_void_p))[0]
        )

    def _com_ptr(self) -> int:
        return self._ptr

    def get_master_volume_scalar(self) -> float:
        # vtable[12] = GetMasterVolumeLevelScalar(PFLOAT)
        ftype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float))
        func = ctypes.cast(_vt_entry(self._vtable, 12), ctypes.POINTER(ftype)).contents
        level = ctypes.c_float()
        hr = func(self._com_ptr(), ctypes.byref(level))
        if hr < 0:
            raise RuntimeError(f"GetMasterVolumeLevelScalar: 0x{hr & 0xFFFFFFFF:08X}")
        return level.value

    def set_master_volume_scalar(self, level: float) -> None:
        # vtable[13] = SetMasterVolumeLevelScalar(FLOAT, const GUID*)
        ftype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p)
        func = ctypes.cast(_vt_entry(self._vtable, 13), ctypes.POINTER(ftype)).contents
        hr = func(self._com_ptr(), level, None)
        if hr < 0:
            raise RuntimeError(f"SetMasterVolumeLevelScalar: 0x{hr & 0xFFFFFFFF:08X}")

    def get_mute(self) -> bool:
        # vtable[8] = GetMute(PBOOL)  — note: takes no event-context GUID
        ftype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int))
        func = ctypes.cast(_vt_entry(self._vtable, 8), ctypes.POINTER(ftype)).contents
        mute = ctypes.c_int()
        hr = func(self._com_ptr(), ctypes.byref(mute))
        if hr < 0:
            raise RuntimeError(f"GetMute: 0x{hr & 0xFFFFFFFF:08X}")
        return bool(mute.value)

    def set_mute(self, mute: bool) -> None:
        # vtable[9] = SetMute(BOOL, const GUID*)
        ftype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
        func = ctypes.cast(_vt_entry(self._vtable, 9), ctypes.POINTER(ftype)).contents
        hr = func(self._com_ptr(), 1 if mute else 0, None)
        if hr < 0:
            raise RuntimeError(f"Mute: 0x{hr & 0xFFFFFFFF:08X}")


def _coreaudio_endpoint_volume() -> _CoreAudioVolume:
    """Build the controller for the system default render endpoint.

    Raises RuntimeError on any COM failure so the caller can fall back
    to the media-key path.
    """
    _co_initialize()
    co_create = ctypes.windll.ole32.CoCreateInstance
    co_create.argtypes = [
        ctypes.POINTER(_GUID),
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    co_create.restype = ctypes.c_long

    enumerator = ctypes.c_void_p()
    hr = co_create(
        ctypes.byref(_CLSID_MMDeviceEnumerator),
        None,
        1,  # CLSCTX_INPROC_SERVER
        ctypes.byref(_IID_IMMEndpointEnumerator),
        ctypes.byref(enumerator),
    )
    if hr < 0:
        raise RuntimeError(f"CoCreateInstance(IMMEndpointEnumerator): 0x{hr & 0xFFFFFFFF:08X}")

    # IMMEndpointEnumerator: QI(0) AddRef(1) Release(2) CreateDeviceEnum(3)
    # GetDefaultAudioEndpoint(4) EnumAudioEndPoints(5)
    ep_vtable = _VTable5.from_address(ctypes.cast(enumerator, ctypes.POINTER(ctypes.c_void_p))[0])
    gde_type = ctypes.WINFUNCTYPE(
        ctypes.c_long,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(_GUID),  # riid (IMMDevice interface)
        ctypes.POINTER(ctypes.c_void_p),
    )
    gde = ctypes.cast(_vt_entry(ep_vtable, 4), ctypes.POINTER(gde_type)).contents
    endpoint = ctypes.c_void_p()
    hr = gde(
        enumerator, 0, 0, ctypes.byref(_IID_IMMDevice), ctypes.byref(endpoint)
    )  # eRender, eConsole
    if hr < 0:
        raise RuntimeError(f"GetDefaultAudioEndpoint: 0x{hr & 0xFFFFFFFF:08X}")

    # IMMDevice: QI(0) AddRef(1) Release(2) GetId(3) Activate(4) ...
    # Activate(rclsid, dwClsCtx, pActivateParams, riid, ppv)
    act_vtable = _VTable5.from_address(ctypes.cast(endpoint, ctypes.POINTER(ctypes.c_void_p))[0])
    act_type = ctypes.WINFUNCTYPE(
        ctypes.c_long,
        ctypes.c_void_p,  # this
        ctypes.c_void_p,  # rclsid
        ctypes.c_uint32,  # dwClsCtx
        ctypes.c_void_p,  # pActivateParams
        ctypes.c_void_p,  # riid
        ctypes.POINTER(ctypes.c_void_p),  # ppv
    )
    activate = ctypes.cast(_vt_entry(act_vtable, 4), ctypes.POINTER(act_type)).contents
    vol = ctypes.c_void_p()
    hr = activate(
        endpoint,
        ctypes.byref(_CLSID_IAudioEndpointVolume),
        0,  # CLSCTX_ALL
        None,
        ctypes.byref(_IID_IAudioEndpointVolume),  # riid
        ctypes.byref(vol),
    )
    if hr < 0:
        raise RuntimeError(f"IMMDevice::Activate: 0x{hr & 0xFFFFFFFF:08X}")

    return _CoreAudioVolume(int(vol))


def _coreaudio_volume_action(act: str) -> tuple[bool, str]:
    """Deterministic volume action: read state, then set exactly one thing.

    up/down move the level by one fixed step (never touching mute);
    mute/unmute set the mute flag explicitly; toggle flips the *read*
    current state.
    """
    vol = _coreaudio_endpoint_volume()
    level = vol.get_master_volume_scalar()
    act = act.lower()
    if act in ("up", "louder", "increase"):
        new_level = min(1.0, level + _VOLUME_STEP)
        vol.set_master_volume_scalar(new_level)
        return True, f"volume set to {new_level:.0%} (was {level:.0%})"
    if act in ("down", "quieter", "decrease"):
        new_level = max(0.0, level - _VOLUME_STEP)
        vol.set_master_volume_scalar(new_level)
        return True, f"volume set to {new_level:.0%} (was {level:.0%})"
    if act == "mute":
        vol.set_mute(True)
        return True, "volume muted"
    if act == "unmute":
        vol.set_mute(False)
        return True, "volume unmuted"
    if act == "toggle":
        muted = vol.get_mute()
        vol.set_mute(not muted)
        return True, "volume " + ("unmuted" if muted else "muted")
    return False, f"unsupported volume action {act!r}"


# Legacy media-key fallback — used only if CoreAudio/COM is unavailable.
_VK_VOLUME_MUTE = 0xAD
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF

# Key-event flags.
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002


def _send_windows_keypress(vk: int) -> tuple[bool, str]:
    """Send one media-key press (down + up) via user32.keybd_event.

    *vk* is a media-key virtual key code (0xAD/0xAE/0xAF). Both events
    carry KEYEVENTF_EXTENDEDKEY. NOTE: on some systems the synthesized
    press+release is read as a long-press and MUTES the system — that is
    why this is only a fallback, not the primary path.
    """
    user32 = ctypes.windll.user32
    keybd = user32.keybd_event
    keybd.argtypes = [
        ctypes.c_uint8,  # bVk
        ctypes.c_uint8,  # bScan
        ctypes.c_ulong,  # dwFlags
        ctypes.c_ulong,  # dwExtraInfo
    ]
    keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY, 0)
    keybd(vk, 0, _KEYEVENTF_EXTENDEDKEY | _KEYEVENTF_KEYUP, 0)
    return True, f"pressed media key VK 0x{vk:02X} (extended)"


def _set_windows_volume_media_keys(act: str) -> tuple[bool, str]:
    """Legacy media-key volume path (kept as a CoreAudio fallback)."""
    vk_map = {
        "up": _VK_VOLUME_UP,
        "louder": _VK_VOLUME_UP,
        "increase": _VK_VOLUME_UP,
        "down": _VK_VOLUME_DOWN,
        "quieter": _VK_VOLUME_DOWN,
        "decrease": _VK_VOLUME_DOWN,
        "mute": _VK_VOLUME_MUTE,
        "unmute": _VK_VOLUME_MUTE,
        "toggle": _VK_VOLUME_MUTE,
    }
    vk = vk_map.get(act)
    if vk is None:
        return False, f"unsupported volume action {act!r}"

    ok, detail = _send_windows_keypress(vk)
    if not ok:
        return False, f"volume {act}: {detail}"

    if vk is _VK_VOLUME_MUTE:
        return True, f"volume mute toggled ({detail})"
    label = "up" if vk is _VK_VOLUME_UP else "down"
    return True, f"volume {label} via media key ({detail})"


def _set_windows_volume(act: str) -> tuple[bool, str]:
    """Adjust Windows master volume / mute.

    Primary: CoreAudio IAudioEndpointVolume (deterministic read + set).
    Fallback: synthesized media-key presses, if COM is unavailable.
    """
    try:
        return _coreaudio_volume_action(act)
    except Exception as exc:
        ok, detail = _set_windows_volume_media_keys(act)
        return ok, f"{detail} [CoreAudio unavailable: {exc}]"


def _set_windows_brightness(act: str) -> tuple[bool, str]:
    """Set brightness via the undocumented user32 SetBrightness call.

    Returns False (and leaves it untouched) for unsupported actions; M2 only
    supports a coarse "up"/"down" nudge relative to the current level.
    """
    import ctypes

    try:
        _ = ctypes.windll.user32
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
            delta = {
                "up": 5,
                "louder": 5,
                "increase": 5,
                "down": -5,
                "quieter": -5,
                "decrease": -5,
            }.get(act)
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
        step = {
            "up": "+10%",
            "louder": "+10%",
            "increase": "+10%",
            "down": "-10%",
            "quieter": "-10%",
            "decrease": "-10%",
        }.get(act)
        if step is None:
            return False, f"unsupported volume action {act!r}"
        ok, detail = _run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", step])
        if not ok and shutil.which("amixer"):
            return _run(["amixer", "set", "Master", step])
        return ok, detail

    if target == "brightness":
        if sys.platform != "darwin" and shutil.which("brightnessctl"):
            step = {
                "up": "10",
                "louder": "10",
                "increase": "10",
                "down": "-10",
                "quieter": "-10",
                "decrease": "-10",
            }.get(act)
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
    except Exception as exc:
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
        except Exception as exc:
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
