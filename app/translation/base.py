"""Abstract translation provider interface (T021, design §10).

Supports any OpenAI-compatible API now, and Ollama / DeepSeek / Gemini / OneAPI later,
by implementing this interface only (ADR-004).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from app.models.data import TranslationResult


class TranslationProvider(ABC):
    @abstractmethod
    def initialize(self) -> None:
        """Authenticate / warm up the client."""

    @abstractmethod
    def translate(self, text: str) -> Optional[TranslationResult]:
        """Translate ``text`` to the configured target language.

        Returns a :class:`TranslationResult`, or ``None`` on failure. Must not raise
        on a transient network error — the caller applies retry/timeout policy
        (design §18, T023).
        """

    @abstractmethod
    def shutdown(self) -> None:
        """Release resources."""

    @property
    def name(self) -> str:
        return self.__class__.__name__

    def __enter__(self) -> "TranslationProvider":
        self.initialize()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.shutdown()
