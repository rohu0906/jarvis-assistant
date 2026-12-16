"""
Model registry for Jarvis: named model specs + active-model switching.

The config's ``llm`` section now looks like::

    llm:
      enabled: true
      server_port: 8080
      n_threads: 4
      temperature: 0.7          # base sampling params (model overrides win)
      top_p: 0.95
      max_tokens: 512
      models:
        phi-3-mini:
          path: ~/.jarvis/models/phi-3-mini-q4_k_m.gguf
          context_length: 2048
        llama-3-8b-instruct:
          path: ~/.jarvis/models/llama-3-8b-instruct-q4_k_m.gguf
          context_length: 4096
          temperature: 0.5     # per-model override (optional)
      active_model: phi-3-mini

Backward-compat rule (important — don't break existing installs):
if ``models``/``active_model`` are absent, a legacy single ``model_path``
becomes one registry entry named ``"default"``. So configs written before
M3 keep working unchanged, and any tooling that reads ``llm.model_path``
keeps its meaning (the registry exposes ``legacy_path`` for that).

:class:`ModelRegistry` is mechanism-agnostic about what "switching" means
at runtime. ``switch(name)`` updates the active name and fires an injected
``on_switch`` callback; ``client_for(name)`` builds a
:class:`~jarvis.llm.llama_client.LlamaClient` by merging the model's
values over the base ``llm`` dict and passing it to
``LlamaClient.from_config`` untouched. Whether Dev A's LLM manager
physically restarts llama-server with the new model or loads it via the
multi-model server is his call — the registry just tells him *which*
model should be live. On an 8 GB RAM box, restart-with-new-model
(one model resident at a time) is the simpler and safer default.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .llama_client import LlamaClient

# Legacy single-model configs expose their one model under this name.
LEGACY_MODEL_NAME = "default"


@dataclass(frozen=True)
class ModelSpec:
    """One registered model: where it lives + how to serve it."""

    name: str
    path: str | None = None
    context_length: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None

    def to_llm_overrides(self) -> dict[str, Any]:
        """Only the fields the caller actually set (non-None).

        Used to build the merged dict ``client_for`` hands to
        ``LlamaClient.from_config`` — unset fields inherit the base ``llm``
        values, set fields override.
        """
        out: dict[str, Any] = {}
        if self.path is not None:
            out["model_path"] = self.path
        if self.context_length is not None:
            out["context_length"] = self.context_length
        if self.temperature is not None:
            out["temperature"] = self.temperature
        if self.top_p is not None:
            out["top_p"] = self.top_p
        if self.max_tokens is not None:
            out["max_tokens"] = self.max_tokens
        return out


class UnknownModelError(ValueError):
    """Raised when a model name is not in the registry."""


class ModelRegistry:
    """Named models + the one currently active."""

    def __init__(
        self,
        models: Mapping[str, ModelSpec],
        active: str,
        *,
        base_config: Mapping[str, Any] | None = None,
        on_switch: Callable[[ModelSpec], None] | None = None,
    ) -> None:
        if not models:
            raise ValueError("model registry needs at least one model")
        if active not in models:
            available = ", ".join(sorted(models))
            raise UnknownModelError(
                f"active model {active!r} not in registry (available: {available})"
            )
        self._models: dict[str, ModelSpec] = dict(models)
        self._active = active
        self._base_config: dict[str, Any] = dict(base_config or {})
        self._on_switch = on_switch

    # ------------------------------------------------------------------
    # Construction from a (possibly legacy) llm config dict
    # ------------------------------------------------------------------

    @classmethod
    def from_config(
        cls,
        llm_config: Mapping[str, Any],
        *,
        on_switch: Callable[[ModelSpec], None] | None = None,
    ) -> ModelRegistry:
        """Build from the ``llm`` section of a Jarvis config dict.

        Legacy path: no ``models`` mapping → one ``"default"`` entry built
        from ``model_path``/``context_length``/sampling knobs, then merged
        over the base dict as usual.
        """
        llm = dict(llm_config)
        raw_models = llm.get("models")

        if isinstance(raw_models, Mapping) and raw_models:
            models: dict[str, ModelSpec] = {}
            for name, spec in raw_models.items():
                spec = dict(spec or {})
                models[str(name)] = ModelSpec(
                    name=str(name),
                    path=spec.get("path"),
                    context_length=spec.get("context_length"),
                    temperature=spec.get("temperature"),
                    top_p=spec.get("top_p"),
                    max_tokens=spec.get("max_tokens"),
                )
            active = str(llm.get("active_model") or next(iter(models)))
        else:
            # Legacy single-model config.
            models = {
                LEGACY_MODEL_NAME: ModelSpec(
                    name=LEGACY_MODEL_NAME,
                    path=llm.get("model_path"),
                    context_length=llm.get("context_length"),
                    temperature=llm.get("temperature"),
                    top_p=llm.get("top_p"),
                    max_tokens=llm.get("max_tokens"),
                )
            }
            active = LEGACY_MODEL_NAME

        return cls(
            models,
            active,
            base_config={**llm, "models": None, "active_model": None},
            on_switch=on_switch,
        )

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def names(self) -> list[str]:
        """All registered model names (sorted, for stable display)."""
        return sorted(self._models)

    def get(self, name: str) -> ModelSpec:
        """The spec for *name*, or raise :class:`UnknownModelError`."""
        try:
            return self._models[name]
        except KeyError:
            available = ", ".join(sorted(self._models))
            raise UnknownModelError(
                f"model {name!r} not in registry (available: {available})"
            ) from None

    def active(self) -> ModelSpec:
        """The currently active model spec."""
        return self._models[self._active]

    @property
    def active_name(self) -> str:
        return self._active

    @property
    def legacy_path(self) -> str | None:
        """``llm.model_path``-equivalent for back-compat tooling.

        Prefers the active model's path; falls back to the legacy
        ``default`` entry's path, then ``None``.
        """
        spec = self._models.get(self._active) or self._models.get(
            LEGACY_MODEL_NAME
        )
        return spec.path if spec is not None else None

    # ------------------------------------------------------------------
    # Switching
    # ------------------------------------------------------------------

    def switch(self, name: str) -> ModelSpec:
        """Make *name* the active model and notify ``on_switch``.

        Returns the newly active spec. Raises :class:`UnknownModelError`
        for an unknown name (active model is left untouched).
        """
        spec = self.get(name)
        self._active = name
        if self._on_switch is not None:
            self._on_switch(spec)
        return spec

    def client_for(
        self,
        name: str | None = None,
        *,
        transport: Any = None,
    ) -> LlamaClient:
        """Build a :class:`LlamaClient` for *name* (default: the active one).

        Merges base ``llm`` values with the model's overrides, then defers
        to :meth:`LlamaClient.from_config` so the wire logic is untouched.
        """
        spec = self.get(name) if name is not None else self.active()
        merged: dict[str, Any] = dict(self._base_config)
        merged.update(spec.to_llm_overrides())
        # Drop registry-only keys so from_config sees a plain llm section.
        merged.pop("models", None)
        merged.pop("active_model", None)
        return LlamaClient.from_config({"llm": merged}, transport=transport)
