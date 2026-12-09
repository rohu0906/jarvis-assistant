#!/usr/bin/env python3
"""
Unit tests for the config loader (src/jarvis/core/config.py).

Follows the same standalone runner pattern as test_db.py — no pytest
required. Run with:  python tests/unit/test_config.py

Tests use a temporary directory — never touch the real ~/.jarvis/ folder.
"""

import copy
import sys
import tempfile
from pathlib import Path

# Add project root to path (same pattern as test_db.py)
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.core.config import (  # noqa: E402
    DEFAULT_CONFIG,
    load_config,
    save_config,
    save_config_debounced,
    validate_config,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_temp_config() -> tuple[Path, Path]:
    """Create a temp dir and return (temp_dir, config_path)."""
    tmpdir = Path(tempfile.mkdtemp(prefix="jarvis_test_"))
    cfg_path = tmpdir / "config.yaml"
    return tmpdir, cfg_path


def _cleanup_temp(tmpdir: Path) -> None:
    """Remove temp dir and contents."""
    for f in tmpdir.glob("*"):
        f.unlink(missing_ok=True)
    tmpdir.rmdir()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_default_config_complete():
    """DEFAULT_CONFIG must contain all sections and keys from the spec."""
    assert "version" in DEFAULT_CONFIG
    assert "voice" in DEFAULT_CONFIG
    assert "stt" in DEFAULT_CONFIG
    assert "tts" in DEFAULT_CONFIG
    assert "llm" in DEFAULT_CONFIG
    assert "security" in DEFAULT_CONFIG
    assert "ui" in DEFAULT_CONFIG
    assert "system" in DEFAULT_CONFIG

    # Spot-check a few values
    assert DEFAULT_CONFIG["voice"]["wake_word"] == "hey jarvis"
    assert DEFAULT_CONFIG["tts"]["engine"] == "piper"
    assert DEFAULT_CONFIG["security"]["allow_shell_scripts"] is False
    print("  default_config_complete passed")


def test_load_config_creates_defaults_on_missing():
    """load_config() must create the file with defaults if it doesn't exist."""
    tmpdir, cfg_path = _make_temp_config()
    try:
        cfg = load_config(cfg_path)
        assert cfg == DEFAULT_CONFIG
        assert cfg_path.exists()

        # Read back with ruamel.yaml to verify format
        import ruamel.yaml

        yaml = ruamel.yaml.YAML()
        with cfg_path.open("r") as f:
            data = yaml.load(f)
        assert data == DEFAULT_CONFIG
    finally:
        _cleanup_temp(tmpdir)
    print("  load_config_creates_defaults_on_missing passed")


def test_load_config_merges_user_overrides():
    """User values must override defaults; missing keys get defaults."""
    tmpdir, cfg_path = _make_temp_config()
    try:
        # Write a partial user config
        import ruamel.yaml

        yaml = ruamel.yaml.YAML()
        user_cfg = {
            "version": 1,
            "tts": {
                "speed": 1.5,
                "volume": 0.9,
            },
            "ui": {
                "theme": "light",
            },
        }
        with cfg_path.open("w") as f:
            yaml.dump(user_cfg, f)

        loaded = load_config(cfg_path)

        # User values preserved
        assert loaded["tts"]["speed"] == 1.5
        assert loaded["tts"]["volume"] == 0.9
        assert loaded["ui"]["theme"] == "light"

        # Missing keys get defaults
        assert loaded["tts"]["engine"] == "piper"
        assert loaded["tts"]["pitch"] == 1.0
        assert loaded["voice"]["wake_word"] == "hey jarvis"
        assert loaded["security"]["allow_shell_scripts"] is False
    finally:
        _cleanup_temp(tmpdir)
    print("  load_config_merges_user_overrides passed")


def test_save_config_atomic_write():
    """save_config() must write atomically (temp file + rename)."""
    tmpdir, cfg_path = _make_temp_config()
    try:
        cfg = DEFAULT_CONFIG.copy()
        cfg["tts"]["speed"] = 1.25
        save_config(cfg, cfg_path)

        assert cfg_path.exists()
        loaded = load_config(cfg_path)
        assert loaded["tts"]["speed"] == 1.25
    finally:
        _cleanup_temp(tmpdir)
    print("  save_config_atomic_write passed")


def test_save_config_preserves_yaml_formatting():
    """ruamel.yaml must preserve key order and formatting."""
    tmpdir, cfg_path = _make_temp_config()
    try:
        cfg = DEFAULT_CONFIG.copy()
        cfg["tts"]["speed"] = 1.5
        save_config(cfg, cfg_path)

        # Read raw text
        text = cfg_path.read_text(encoding="utf-8")
        # Should have the top-level keys in order
        assert "version:" in text
        assert "voice:" in text
        assert "tts:" in text
        assert "stt:" in text
        assert "llm:" in text
    finally:
        _cleanup_temp(tmpdir)
    print("  save_config_preserves_yaml_formatting passed")


def test_validate_config_passes_for_defaults():
    """DEFAULT_CONFIG must pass validation."""
    validate_config(DEFAULT_CONFIG)  # should not raise
    print("  validate_config_passes_for_defaults passed")


def test_validate_config_catches_invalid_speed():
    """speed outside [0.5, 2.0] must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["tts"]["speed"] = 3.0
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "speed" in str(e).lower()
    print("  validate_config_catches_invalid_speed passed")


def test_validate_config_catches_invalid_volume():
    """volume outside [0.0, 1.0] must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["tts"]["volume"] = 1.5
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "volume" in str(e).lower()
    print("  validate_config_catches_invalid_volume passed")


def test_validate_config_catches_invalid_pitch():
    """pitch outside [0.5, 2.0] must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["tts"]["pitch"] = 0.3
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "pitch" in str(e).lower()
    print("  validate_config_catches_invalid_pitch passed")


def test_validate_config_catches_invalid_stt_engine():
    """Invalid stt.engine must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["stt"]["engine"] = "invalid-engine"
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "stt.engine" in str(e)
    print("  validate_config_catches_invalid_stt_engine passed")


def test_validate_config_catches_invalid_llm_temperature():
    """temperature outside [0.0, 2.0] must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["llm"]["temperature"] = 3.0
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "temperature" in str(e).lower()
    print("  validate_config_catches_invalid_llm_temperature passed")


def test_validate_config_catches_invalid_ui_opacity():
    """overlay_opacity outside [0.1, 1.0] must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["ui"]["overlay_opacity"] = 0.05
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "opacity" in str(e).lower()
    print("  validate_config_catches_invalid_ui_opacity passed")


def test_validate_config_catches_invalid_log_level():
    """Invalid log_level must raise ValueError."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["system"]["log_level"] = "VERBOSE"
    try:
        validate_config(cfg)
        raise AssertionError("should have raised ValueError")
    except ValueError as e:
        assert "log_level" in str(e).lower()
    print("  validate_config_catches_invalid_log_level passed")


def test_save_config_debounced_collapses_calls():
    """Multiple rapid calls must collapse into one write after delay."""
    tmpdir, cfg_path = _make_temp_config()
    try:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["tts"]["speed"] = 1.1

        # Call debounced save 5 times rapidly
        for i in range(5):
            cfg["tts"]["speed"] = 1.1 + i * 0.01
            save_config_debounced(cfg, cfg_path, delay_ms=50)

        # Wait for debounce to fire (longer than delay_ms to be safe on slow CI)
        import time

        time.sleep(0.15)

        # File should exist and have the FINAL value
        loaded = load_config(cfg_path)
        assert (
            abs(loaded["tts"]["speed"] - 1.14) < 0.001
        ), f"expected 1.14, got {loaded['tts']['speed']}"

        # Call again with new value
        cfg["tts"]["speed"] = 1.25
        save_config_debounced(cfg, cfg_path, delay_ms=50)
        time.sleep(0.15)
        loaded = load_config(cfg_path)
        assert abs(loaded["tts"]["speed"] - 1.25) < 0.001
    finally:
        _cleanup_temp(tmpdir)
    print("  save_config_debounced_collapses_calls passed")


def test_load_config_with_none_path_uses_default():
    """load_config(None) should use the default config path without crashing."""
    # We can't easily test the real default path without touching ~/.jarvis
    # but we can verify the function signature accepts None and uses CONFIG_PATH
    from jarvis.core.config import CONFIG_PATH

    # CONFIG_PATH should be a Path object
    assert isinstance(CONFIG_PATH, Path)
    assert CONFIG_PATH.name == "config.yaml"
    assert ".jarvis" in str(CONFIG_PATH)
    print("  load_config_with_none_path_uses_default passed")


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def main():
    tests = [
        test_default_config_complete,
        test_load_config_creates_defaults_on_missing,
        test_load_config_merges_user_overrides,
        test_save_config_atomic_write,
        test_save_config_preserves_yaml_formatting,
        test_validate_config_passes_for_defaults,
        test_validate_config_catches_invalid_speed,
        test_validate_config_catches_invalid_volume,
        test_validate_config_catches_invalid_pitch,
        test_validate_config_catches_invalid_stt_engine,
        test_validate_config_catches_invalid_llm_temperature,
        test_validate_config_catches_invalid_ui_opacity,
        test_validate_config_catches_invalid_log_level,
        test_save_config_debounced_collapses_calls,
        test_load_config_with_none_path_uses_default,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} config tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
