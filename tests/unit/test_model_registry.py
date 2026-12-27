#!/usr/bin/env python3
"""
Standalone tests for src/jarvis/llm/model_registry.py.

Run like the other unit tests: no pytest needed,
    python tests/unit/test_model_registry.py
"""

import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root / "src"))

from jarvis.llm.llama_client import LlamaClient  # noqa: E402
from jarvis.llm.model_registry import ModelRegistry, ModelSpec, UnknownModelError, LEGACY_MODEL_NAME  # noqa: E402


def test_from_config_legacy_single_model():
    """Old-style config (model_path, no models/) → one 'default' entry."""
    cfg = {
        "enabled": True,
        "model_path": "~/.jarvis/models/phi-3-mini-q4_k_m.gguf",
        "context_length": 2048,
    }
    reg = ModelRegistry.from_config(cfg)

    assert reg.names() == [LEGACY_MODEL_NAME]
    assert reg.active_name == LEGACY_MODEL_NAME
    assert reg.active().path == "~/.jarvis/models/phi-3-mini-q4_k_m.gguf"
    assert reg.active().context_length == 2048
    assert reg.legacy_path == "~/.jarvis/models/phi-3-mini-q4_k_m.gguf"
    print("  from_config_legacy_single_model passed")


def test_from_config_multi_model():
    """New-style config with models/ + active_model."""
    cfg = {
        "enabled": True,
        "server_port": 8080,
        "models": {
            "phi-3-mini": {
                "path": "~/.jarvis/models/phi-3-mini-q4_k_m.gguf",
                "context_length": 2048,
            },
            "llama-3-8b": {
                "path": "~/.jarvis/models/llama-3-8b.q4_k_m.gguf",
                "context_length": 4096,
                "temperature": 0.5,
            },
        },
        "active_model": "llama-3-8b",
    }
    reg = ModelRegistry.from_config(cfg)

    assert sorted(reg.names()) == ["llama-3-8b", "phi-3-mini"]
    assert reg.active_name == "llama-3-8b"
    assert reg.active().path == "~/.jarvis/models/llama-3-8b.q4_k_m.gguf"
    assert reg.active().context_length == 4096
    assert reg.active().temperature == 0.5
    assert reg.legacy_path == "~/.jarvis/models/llama-3-8b.q4_k_m.gguf"
    print("  from_config_multi_model passed")


def test_get_and_unknown_model_error():
    reg = ModelRegistry({"phi-3-mini": ModelSpec(name="phi-3-mini", path="a.gguf")}, "phi-3-mini")
    assert reg.get("phi-3-mini").name == "phi-3-mini"
    try:
        reg.get("no-such-model")
        raise AssertionError("expected UnknownModelError")
    except UnknownModelError as exc:
        assert "no-such-model" in str(exc)
    # unknown active at construction
    try:
        ModelRegistry({"phi-3-mini": ModelSpec(name="phi-3-mini", path="a.gguf")}, "ghost")
        raise AssertionError("expected UnknownModelError")
    except UnknownModelError:
        pass
    print("  get_and_unknown_model_error passed")


def test_switch_and_on_switch():
    notified = []

    def callback(spec: ModelSpec):
        notified.append(spec.name)

    reg = ModelRegistry(
        {"a": ModelSpec(name="a", path="a.gguf"), "b": ModelSpec(name="b", path="b.gguf")},
        "a",
        on_switch=callback,
    )
    spec = reg.switch("b")
    assert spec.name == "b"
    assert reg.active_name == "b"
    assert reg.active().path == "b.gguf"
    assert notified == ["b"]
    # unknown name leaves active untouched
    try:
        reg.switch("c")
        raise AssertionError("expected UnknownModelError")
    except UnknownModelError:
        pass
    assert reg.active_name == "b"
    print("  switch_and_on_switch passed")


def test_client_for_builds_llama_client():
    reg = ModelRegistry(
        {"phi": ModelSpec(name="phi", path="model.gguf", context_length=2048, temperature=0.5)},
        "phi",
        base_config={"enabled": True, "server_port": 8080, "max_tokens": 512},
    )
    client = reg.client_for("phi")
    assert isinstance(client, LlamaClient)
    assert client._config.context_length == 2048
    assert client._config.temperature == 0.5
    assert client._config.port == 8080
    assert client._config.max_tokens == 512

    # default client_for (no name) uses the active model
    client2 = reg.client_for()
    assert client2._config.context_length == 2048
    print("  client_for_builds_llama_client passed")


def test_invalid_active_rejected():
    """Non-existent active_model in config raises UnknownModelError."""
    cfg = {"models": {"x": {"path": "x.gguf"}}, "active_model": "nonexistent"}
    try:
        ModelRegistry.from_config(cfg)
        raise AssertionError("expected UnknownModelError")
    except UnknownModelError as exc:
        assert "nonexistent" in str(exc)
    # Valid active_model works
    reg = ModelRegistry({"x": ModelSpec(name="x", path="x.gguf")}, "x")
    assert reg.active_name == "x"
    print("  invalid_active_rejected passed")


def main() -> int:
    tests = [
        test_from_config_legacy_single_model,
        test_from_config_multi_model,
        test_get_and_unknown_model_error,
        test_switch_and_on_switch,
        test_client_for_builds_llama_client,
        test_invalid_active_rejected,
    ]
    for t in tests:
        t()
    print(f"\nAll {len(tests)} model registry tests passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
