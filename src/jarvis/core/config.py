"""
Jarvis configuration loader.

Loads, validates, and saves the user's ~/.jarvis/config.yaml using
ruamel.yaml for comment-preserving round-trips. Includes 500ms debounced
writes to avoid thrashing the config file on rapid settings changes.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import ruamel.yaml

CONFIG_PATH = Path.home() / ".jarvis" / "config.yaml"

# ---------------------------------------------------------------------------
# Default configuration (matches docs/05_Backend_Schema.md Section 4 exactly)
# ---------------------------------------------------------------------------

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "voice": {
        "wake_word": "hey jarvis",
        "wake_word_sensitivity": 0.5,
        "hotkey": "ctrl+ctrl",
        "language": "en",
        "silence_threshold_ms": 250,
        "max_recording_seconds": 30,
    },
    "stt": {
        "engine": "faster-whisper",
        "model": "small",
        "device": "cpu",
        "compute_type": "int8",
        "use_vad": True,
        "vad_model_path": None,
    },
    "tts": {
        "engine": "piper",
        "voice_model": "en_US-lessac-medium.onnx",
        "speed": 1.0,
        "pitch": 1.0,
        "volume": 0.85,
    },
    "llm": {
        "enabled": True,
        "engine": "llama-cpp",
        "model_path": "~/.jarvis/models/phi-3-mini-q4_k_m.gguf",
        "context_length": 2048,
        "max_tokens": 512,
        "temperature": 0.7,
        "top_p": 0.95,
        "server_port": 8080,
        "n_threads": 4,
    },
    "security": {
        "command_blocklist": [
            "rm -rf",
            "format ",
            "del /s /q",
            "DROP TABLE",
            "shutdown -h now",
            ":(){ :|:& };:",
        ],
        "allow_shell_scripts": False,
        "plugin_allowlist": [],
    },
    "ui": {
        "overlay_position": "bottom-right",
        "overlay_opacity": 0.92,
        "theme": "dark",
        "font_size": 14,
        "show_transcript": True,
        "show_response": True,
        "startup_notification": True,
    },
    "system": {
        "start_on_login": False,
        "db_path": "~/.jarvis/jarvis.db",
        "log_level": "INFO",
        "conversation_history_days": 30,
        "session_id_prefix": "jarvis",
    },
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _deep_merge(default: dict, user: dict) -> dict:
    """Recursively merge user config into default, preserving missing keys."""
    result = default.copy()
    for key, value in user.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _validate_config(config: dict[str, Any]) -> None:
    """Raise ValueError for obviously invalid values.

    This is a sanity-check, not a full schema validation. It catches
    common mistakes like out-of-range numbers or invalid enum values.
    """
    # voice
    v = config.get("voice", {})
    if not 0.0 <= v.get("wake_word_sensitivity", 0.5) <= 1.0:
        raise ValueError("voice.wake_word_sensitivity must be in [0.0, 1.0]")
    if not isinstance(v.get("silence_threshold_ms", 250), int) or v["silence_threshold_ms"] < 50:
        raise ValueError("voice.silence_threshold_ms must be an int >= 50")
    if not isinstance(v.get("max_recording_seconds", 30), int) or v["max_recording_seconds"] < 1:
        raise ValueError("voice.max_recording_seconds must be an int >= 1")

    # stt
    s = config.get("stt", {})
    if s.get("engine") not in ("faster-whisper", "vosk"):
        raise ValueError("stt.engine must be 'faster-whisper' or 'vosk'")
    if s.get("model") not in ("tiny", "base", "small", "medium", "large"):
        raise ValueError("stt.model must be one of: tiny, base, small, medium, large")
    if s.get("device") not in ("cpu", "cuda", "mps"):
        raise ValueError("stt.device must be 'cpu', 'cuda', or 'mps'")
    if s.get("compute_type") not in ("int8", "float16", "float32"):
        raise ValueError("stt.compute_type must be 'int8', 'float16', or 'float32'")
    if "use_vad" in s and not isinstance(s.get("use_vad"), bool):
        raise ValueError("stt.use_vad must be a boolean")
    if (
        "vad_model_path" in s
        and s.get("vad_model_path") is not None
        and not isinstance(s.get("vad_model_path"), str)
    ):
        raise ValueError("stt.vad_model_path must be a string or null")

    # tts
    t = config.get("tts", {})
    if t.get("engine") not in ("piper", "coqui"):
        raise ValueError("tts.engine must be 'piper' or 'coqui'")
    if not 0.5 <= t.get("speed", 1.0) <= 2.0:
        raise ValueError("tts.speed must be in [0.5, 2.0]")
    if not 0.5 <= t.get("pitch", 1.0) <= 2.0:
        raise ValueError("tts.pitch must be in [0.5, 2.0]")
    if not 0.0 <= t.get("volume", 0.85) <= 1.0:
        raise ValueError("tts.volume must be in [0.0, 1.0]")

    # llm
    llm_cfg = config.get("llm", {})
    if not isinstance(llm_cfg.get("context_length", 2048), int) or llm_cfg["context_length"] < 512:
        raise ValueError("llm.context_length must be an int >= 512")
    if not isinstance(llm_cfg.get("max_tokens", 512), int) or llm_cfg["max_tokens"] < 1:
        raise ValueError("llm.max_tokens must be an int >= 1")
    if not 0.0 <= llm_cfg.get("temperature", 0.7) <= 2.0:
        raise ValueError("llm.temperature must be in [0.0, 2.0]")
    if not 0.0 <= llm_cfg.get("top_p", 0.95) <= 1.0:
        raise ValueError("llm.top_p must be in [0.0, 1.0]")
    if not isinstance(llm_cfg.get("server_port", 8080), int) or not (
        1 <= llm_cfg["server_port"] <= 65535
    ):
        raise ValueError("llm.server_port must be a valid port (1-65535)")
    if not isinstance(llm_cfg.get("n_threads", 4), int) or not (1 <= llm_cfg["n_threads"] <= 128):
        raise ValueError("llm.n_threads must be an int in [1, 128]")

    # llm models / active model (new in M3)
    models = llm_cfg.get("models")
    if models is not None and not isinstance(models, dict):
        raise ValueError("llm.models must be a mapping of model_name -> spec")
    if models is not None:
        for name, spec in models.items():
            if not isinstance(spec, dict):
                raise ValueError(f"llm.models.{name} must be a mapping of spec fields")
            for key in ("context_length", "max_tokens"):
                val = spec.get(key)
                if val is not None and (not isinstance(val, int) or val < 1):
                    raise ValueError(f"llm.models.{name}.{key} must be an int >= 1")
            for key in ("temperature", "top_p"):
                val = spec.get(key)
                if val is not None and not 0.0 <= val <= 2.0:
                    raise ValueError(f"llm.models.{name}.{key} must be in [0.0, 2.0]")
    active_model = llm_cfg.get("active_model")
    if active_model is not None and not isinstance(active_model, str):
        raise ValueError("llm.active_model must be a string")

    # security
    sec = config.get("security", {})
    if not isinstance(sec.get("command_blocklist", []), list):
        raise ValueError("security.command_blocklist must be a list of strings")
    if not isinstance(sec.get("allow_shell_scripts", False), bool):
        raise ValueError("security.allow_shell_scripts must be a boolean")
    if not isinstance(sec.get("plugin_allowlist", []), list):
        raise ValueError("security.plugin_allowlist must be a list of strings")

    # ui
    u = config.get("ui", {})
    if u.get("overlay_position") not in ("top-left", "top-right", "bottom-left", "bottom-right"):
        raise ValueError(
            "ui.overlay_position must be one of: top-left, top-right, bottom-left, bottom-right"
        )
    if not 0.1 <= u.get("overlay_opacity", 0.92) <= 1.0:
        raise ValueError("ui.overlay_opacity must be in [0.1, 1.0]")
    if u.get("theme") not in ("dark", "light"):
        raise ValueError("ui.theme must be 'dark' or 'light'")
    if not isinstance(u.get("font_size", 14), int) or not (8 <= u["font_size"] <= 48):
        raise ValueError("ui.font_size must be an int in [8, 48]")

    # system
    sys_cfg = config.get("system", {})
    if sys_cfg.get("log_level") not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise ValueError("system.log_level must be DEBUG, INFO, WARNING, or ERROR")
    if (
        not isinstance(sys_cfg.get("conversation_history_days", 30), int)
        or sys_cfg["conversation_history_days"] < 1
    ):
        raise ValueError("system.conversation_history_days must be an int >= 1")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

_yaml = ruamel.yaml.YAML()
_yaml.preserve_quotes = True
_yaml.indent(mapping=2, sequence=4, offset=2)


def load_config(path: Path | str | None = None) -> dict[str, Any]:
    """Load config from *path* (default: ~/.jarvis/config.yaml).

    Merges missing keys with DEFAULT_CONFIG so the returned dict is
    always complete. Creates the file with defaults if it doesn't exist.

    Args:
        path: Optional override path. Defaults to CONFIG_PATH.

    Returns:
        Complete configuration dict with all keys populated.
    """
    cfg_path = Path(path).expanduser() if path else CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    if not cfg_path.exists():
        # First run — write defaults and return them
        save_config(DEFAULT_CONFIG, cfg_path)
        return DEFAULT_CONFIG.copy()

    with cfg_path.open("r", encoding="utf-8") as f:
        user_config = _yaml.load(f) or {}

    # Merge user values over defaults (preserves any future keys we add)
    return _deep_merge(DEFAULT_CONFIG, user_config)


def save_config(config: dict[str, Any], path: Path | str | None = None) -> None:
    """Save *config* to *path* (default: ~/.jarvis/config.yaml).

    Writes are atomic (temp file + rename) and preserve comments/ordering
    via ruamel.yaml.

    Args:
        config: Complete configuration dict to persist.
        path: Optional override path. Defaults to CONFIG_PATH.
    """
    cfg_path = Path(path).expanduser() if path else CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)

    # Write to temp file first, then atomic rename
    tmp_path = cfg_path.with_suffix(cfg_path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        _yaml.dump(config, f)
    tmp_path.replace(cfg_path)


# Debounced write support
_debounce_timer: threading.Timer | None = None
_debounce_lock = threading.Lock()


def save_config_debounced(
    config: dict[str, Any],
    path: Path | str | None = None,
    delay_ms: int = 500,
) -> None:
    """Save *config* after *delay_ms* milliseconds of no further calls.

    Multiple rapid calls (e.g., from a settings slider) will collapse
    into a single write. Thread-safe.

    Args:
        config: Configuration dict to persist.
        path: Optional override path. Defaults to CONFIG_PATH.
        delay_ms: Debounce delay in milliseconds. Default 500ms.
    """
    global _debounce_timer
    with _debounce_lock:
        if _debounce_timer is not None:
            _debounce_timer.cancel()
        _debounce_timer = threading.Timer(delay_ms / 1000.0, lambda: save_config(config, path))
        _debounce_timer.daemon = True
        _debounce_timer.start()


def validate_config(config: dict[str, Any]) -> None:
    """Validate *config* and raise ValueError for invalid values.

    This is a stricter check than load_config — use it in the Settings
    panel before persisting user changes.

    Args:
        config: Configuration dict to validate.

    Raises:
        ValueError: If any value is outside its allowed range/type.
    """
    _validate_config(config)


def get_config_path() -> Path:
    """Return the default config file path (~/.jarvis/config.yaml)."""
    return CONFIG_PATH


# ---------------------------------------------------------------------------
# Module exports
# ---------------------------------------------------------------------------

__all__ = [
    "CONFIG_PATH",
    "DEFAULT_CONFIG",
    "get_config_path",
    "load_config",
    "save_config",
    "save_config_debounced",
    "validate_config",
]
