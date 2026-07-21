"""Ollama translation provider skeleton (T025).

Implements the same interface so it can be dropped in without business-logic changes.
Talks to a local Ollama server's ``/api/chat`` endpoint. Marked as a future provider but
already functional for local, offline translation.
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
    "Output ONLY the translation."
)


class OllamaProvider(TranslationProvider):
    def __init__(
        self,
        host: str = "http://localhost:11434",
        model: str = "qwen2.5:7b",
        target_language: str = "zh",
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_backoff: float = 1.0,
    ):
        self.host = host.rstrip("/")
        self.model = model
        self.target_language = target_language
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff = retry_backoff
        self._client = None

    def initialize(self) -> None:
        import httpx

        self._client = httpx.Client(timeout=self.timeout)
        logger.info(f"Ollama provider ready ({self.host}, model={self.model})")

    def shutdown(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _do_translate(self, text: str) -> str:
        if self._client is None:
            self.initialize()
        resp = self._client.post(
            f"{self.host}/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT.format(target=self.target_language)},
                    {"role": "user", "content": text},
                ],
                "stream": False,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"].strip()

    def translate(self, text: str) -> Optional[TranslationResult]:
        if not text or not text.strip():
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
