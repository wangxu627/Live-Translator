"""OpenAI-compatible translation provider (T022).

Works with any OpenAI-compatible chat-completions endpoint
(OpenAI, DeepSeek, OpenRouter, OneAPI, …). Heavy dep (httpx) is imported lazily.
"""

from __future__ import annotations

import time
from typing import Optional

from app.models.data import TranslationResult
from app.translation.base import TranslationProvider
from app.translation.retry import retry_call
from app.utils.logging import get_logger

logger = get_logger("translation")

_SYSTEM_PROMPT = (
    "You are a professional translator. Translate the user's text into {target}. "
    "Output ONLY the translation, with no explanations, notes, or quotation marks."
)


class OpenAIProvider(TranslationProvider):
    def __init__(
        self,
        api_base: str = "https://api.openai.com/v1",
        api_key: str = "",
        model: str = "gpt-4.1-mini",
        target_language: str = "zh",
        timeout: float = 5.0,
        max_retries: int = 3,
        retry_backoff: float = 0.5,
    ):
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.target_language = target_language
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self._client = None

    def initialize(self) -> None:
        import httpx

        self._client = httpx.Client(timeout=self.timeout, headers={"Authorization": f"Bearer {self.api_key}"})
        logger.info(f"OpenAI provider ready ({self.api_base}, model={self.model})")

    def shutdown(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _do_translate(self, text: str) -> str:
        if self._client is None:
            self.initialize()
        resp = self._client.post(
            f"{self.api_base}/chat/completions",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT.format(target=self.target_language)},
                    {"role": "user", "content": text},
                ],
                "temperature": 0.3,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()

    def translate(self, text: str) -> Optional[TranslationResult]:
        if not text or not text.strip():
            return None
        if not self.api_key:
            logger.error("Translation API key is empty; cannot translate")
            return None
        start = time.time()
        translated = retry_call(
            self._do_translate,
            text,
            max_retries=self.max_retries,
            backoff=self.retry_backoff,
            component="translation",
        )
        if translated is None:
            return None
        return TranslationResult(
            source_text=text,
            translated_text=translated,
            latency=time.time() - start,
            provider=self.name,
        )
