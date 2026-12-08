"""Pluggable LLM provider interface.

Only two implementations live in this repository: an OpenAI-compatible HTTP
provider (works with OpenAI, DeepSeek, Moonshot, vLLM, Ollama's OpenAI shim,
etc.) and a deterministic ``mock`` provider for development and tests. Both
implement the same small surface so the analysis pipeline never depends on a
specific vendor.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.llm.schema import ConnectionResult
from app.llm.prompts import SYSTEM_PROMPT


class LLMError(Exception):
    """Base class for provider/parse errors with a stable API error code."""

    code = "llm_error"
    retryable = False

    def __init__(self, message: str, *, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class LLMNotConfigured(LLMError):
    code = "llm_not_configured"


class LLMTimeout(LLMError):
    code = "llm_timeout"
    retryable = True


class LLMHTTPError(LLMError):
    code = "llm_http_error"
    retryable = True


class LLMInvalidJSON(LLMError):
    code = "llm_invalid_json"


class LLMInvalidSchema(LLMError):
    code = "llm_invalid_schema"


class LLMOutputTruncated(LLMError):
    """Model output hit ``max_tokens``; truncated JSON must not be saved."""

    code = "llm_output_truncated"


@dataclass
class LLMResponse:
    raw_text: str
    latency_ms: int
    model: str
    provider: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    finish_reason: str | None = None


class LLMProvider(ABC):
    name: str = "unknown"
    model: str = "unknown"
    is_mock: bool = False

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Return the raw assistant message for a chat completion."""

    @abstractmethod
    def test_connection(self) -> ConnectionResult:
        """Actively verify credentials/connectivity. Never called automatically."""

    def describe(self) -> dict:
        return {"provider": self.name, "model": self.model, "is_mock": self.is_mock}


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


__all__ = [
    "LLMError",
    "LLMNotConfigured",
    "LLMTimeout",
    "LLMHTTPError",
    "LLMInvalidJSON",
    "LLMInvalidSchema",
    "LLMResponse",
    "LLMProvider",
    "SYSTEM_PROMPT",
    "_elapsed_ms",
]
