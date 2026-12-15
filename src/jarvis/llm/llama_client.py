"""
Local LLM client for the llama.cpp server.

Jarvis is 100% offline, so free-form questions (``LLM_QUERY`` intents) are
answered by a local model served through ``llama-server`` (llama-cpp-python)
on ``127.0.0.1``. This module is a thin, dependency-free HTTP client for
llama-server's OpenAI-compatible API.

Design notes (mirrors the rest of the execution layer):
- **Stdlib only** -- the HTTP layer uses ``urllib`` so the module imports and
  unit-tests with nothing installed. No new dependencies are added for M3.
- **Injectable transport** -- the actual request is an injected callable
  ``transport(url, payload, timeout) -> (status, text)``. The default uses
  ``urllib``; tests inject a fake so no network (or even a running server)
  is required.
- **Never raises to the pipeline** -- availability checks and completions
  degrade to a clean ``False``/exception-free result the caller can report.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# The llama.cpp / OpenAI-compatible endpoints we talk to.
_HEALTH_PATH = "/health"
_CHAT_PATH = "/v1/chat/completions"

# transport signature: (url, payload-or-None, timeout) -> (status:int, body:str)
Transport = "Callable[[str, dict | None, float], tuple[int, str]]"


class LLMError(RuntimeError):
    """Raised when a completion cannot be produced (bad status, bad JSON)."""


@dataclass(frozen=True)
class LLMConfig:
    """Connection + sampling parameters for a local llama-server.

    Built from the ``llm`` section of ``config.yaml`` (see
    :func:`LlamaClient.from_config`). Values here are the *user-tunable*
    settings; the transport/timeout plumbing lives on :class:`LlamaClient`.
    """

    host: str = "127.0.0.1"
    port: int = 8080
    model: str | None = None
    temperature: float = 0.7
    top_p: float = 0.95
    max_tokens: int = 512
    context_length: int = 2048
    enabled: bool = True


def _default_transport(url: str, payload: dict | None, timeout: float) -> tuple[int, str]:
    """The stdlib transport. GET when *payload* is ``None``, else JSON POST."""
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.getcode(), resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        # A non-2xx from a *running* server: surface its status + body.
        return exc.code, exc.read().decode("utf-8", "replace")
    # URLError / socket.timeout / connection refused propagate; callers that
    # only want a yes/no availability answer wrap us in try/except.


class LlamaClient:
    """A small, injectable client for a local llama-server.

    The object is deliberately stateless apart from its config and transport,
    so it can be shared across threads (the orchestrator may answer several
    ``LLM_QUERY`` intents concurrently).
    """

    def __init__(
        self,
        config: LLMConfig | None = None,
        transport: Transport | None = None,
        timeout: float = 30.0,
        health_timeout: float = 2.0,
    ) -> None:
        self._config = config or LLMConfig()
        self._transport: Transport = transport or _default_transport
        self._timeout = timeout
        self._health_timeout = health_timeout

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def from_config(
        cls, config: Mapping[str, Any], transport: Transport | None = None
    ) -> LlamaClient:
        """Build a client from the ``llm`` section of a Jarvis config dict.

        Args:
            config: The full config dict (``load_config`` output); this reads
                the ``config["llm"]`` sub-dict.
            transport: Optional injected transport (tests).
        """
        llm = config.get("llm", {}) or {}
        # config.yaml carries model_path (the .gguf the server loads at
        # startup); we keep it on the config for reference/telemetry, but the
        # server picks its own model, so it is NOT sent in each request.
        cfg = LLMConfig(
            host="127.0.0.1",
            port=int(llm.get("server_port", 8080)),
            model=llm.get("model_path") or None,
            temperature=float(llm.get("temperature", 0.7)),
            top_p=float(llm.get("top_p", 0.95)),
            max_tokens=int(llm.get("max_tokens", 512)),
            context_length=int(llm.get("context_length", 2048)),
            enabled=bool(llm.get("enabled", True)),
        )
        return cls(cfg, transport=transport)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _url(self, path: str) -> str:
        return f"http://{self._config.host}:{self._config.port}{path}"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_available(self) -> bool:
        """Probe the server; ``True`` only if it answers ``/health`` 200."""
        if not self._config.enabled:
            return False
        try:
            status, text = self._transport(self._url(_HEALTH_PATH), None, self._health_timeout)
        except Exception:  # - any network failure means "not up"
            return False
        return status == 200 and "ok" in text.lower()

    def complete(self, prompt: str, *, system: str | None = None, **overrides: Any) -> str:
        """Send *prompt* (plus an optional *system* note) and return the reply.

        Args:
            prompt: The user message / free-form question.
            system: Optional system prompt prepended to the conversation.
            **overrides: Any of ``temperature``, ``top_p``, ``max_tokens``,
                ``model`` to override the config for this single call.

        Raises:
            LLMError: If the server errors or returns an unexpected shape.
        """
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "messages": messages,
            "temperature": overrides.get("temperature", self._config.temperature),
            "top_p": overrides.get("top_p", self._config.top_p),
            "max_tokens": overrides.get("max_tokens", self._config.max_tokens),
        }
        model = overrides.get("model", self._config.model)
        if model:
            payload["model"] = model

        status, text = self._transport(self._url(_CHAT_PATH), payload, self._timeout)
        if status != 200:
            raise LLMError(f"llama-server returned HTTP {status}: {text[:200]}")

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"llama-server returned non-JSON: {exc}") from exc

        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"unexpected completion shape: {text[:200]}") from exc

    def __call__(self, prompt: str) -> str:
        """Serve as the ``str -> str`` seam the parser's LLM stage expects.

        ``HybridIntentParser`` takes a plain callable it will feed a prompt
        to; this lets the client drop straight into that slot.
        """
        return self.complete(prompt)
