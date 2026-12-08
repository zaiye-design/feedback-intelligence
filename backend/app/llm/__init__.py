"""Provider factory. Keeps vendor selection in one place."""

from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMNotConfigured, LLMProvider
from app.llm.mock import MockProvider
from app.llm.openai_compat import OpenAICompatibleProvider


def build_provider(settings: Settings) -> LLMProvider:
    """Create the configured provider or raise ``LLMNotConfigured``.

    ``mock`` must be selected explicitly; it is never used as a silent fallback
    when a key is missing.
    """
    if settings.llm_provider.strip().lower() == "mock":
        return MockProvider()
    if not settings.llm_configured:
        raise LLMNotConfigured("未配置 LLM_API_KEY，无法调用模型服务")
    return OpenAICompatibleProvider.from_settings(settings)


def provider_status(settings: Settings) -> dict:
    """Sanitised, non-secret description of the current configuration."""
    return {
        "configured": settings.llm_configured,
        "provider": settings.llm_provider,
        "model": settings.llm_model if settings.llm_provider != "mock" else "mock-stage2",
        "base_url": settings.llm_base_url if settings.llm_provider != "mock" else "mock://local",
        "api_key_masked": settings.llm_masked_key,
        "timeout_seconds": settings.llm_timeout_seconds,
        "max_retries": settings.llm_max_retries,
        "max_tokens": settings.llm_max_tokens,
        "json_mode": settings.llm_json_mode,
        "prompt_version": settings.prompt_version,
        "batch_limit": settings.analysis_batch_limit,
        "is_mock": settings.llm_provider.strip().lower() == "mock",
    }


__all__ = ["build_provider", "provider_status", "LLMProvider"]
