"""
Jarvis local-LLM layer (Milestone 3).

Answers free-form ``LLM_QUERY`` intents against a local ``llama-server``
(llama-cpp-python). The public object is :class:`LlamaClient` — a thin,
stdlib-only, injectable HTTP client.
"""

from .llama_client import LLMConfig, LLMError, LlamaClient

__all__ = [
    "LLMConfig",
    "LLMError",
    "LlamaClient",
]
