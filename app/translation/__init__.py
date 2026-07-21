"""Translation provider factory."""

from __future__ import annotations

from typing import Optional

from app.translation.base import TranslationProvider
from app.translation.ollama import OllamaProvider
from app.translation.openai import OpenAIProvider
from app.utils.logging import get_logger

logger = get_logger("translation")

_PROVIDERS = {
    "openai": OpenAIProvider,
    "ollama": OllamaProvider,
}


def create_translation_provider(
    name: str,
    *,
    api_base: str = "https://api.openai.com/v1",
    api_key: str = "",
    model: str = "gpt-4.1-mini",
    target_language: str = "zh",
    timeout: float = 5.0,
    max_retries: int = 3,
    retry_backoff: float = 0.5,
    host: str = "http://localhost:11434",
) -> TranslationProvider:
    """Build a translation provider by name (ADR-004: provider abstraction)."""
    cls = _PROVIDERS.get(name)
    if cls is None:
        logger.warning(f"Unknown translation provider '{name}'; falling back to openai")
        cls = OpenAIProvider
    if name == "ollama":
        return OllamaProvider(host=host, model=model, target_language=target_language, timeout=timeout)
    return OpenAIProvider(
        api_base=api_base,
        api_key=api_key,
        model=model,
        target_language=target_language,
        timeout=timeout,
        max_retries=max_retries,
        retry_backoff=retry_backoff,
    )


__all__ = ["TranslationProvider", "create_translation_provider"]
