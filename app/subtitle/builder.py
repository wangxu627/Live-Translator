"""Sentence builder (T017).

Whisper frequently returns word/phrase fragments. This builder accumulates fragments
into a buffer and emits a complete :class:`Subtitle` when a sentence terminator appears
or the buffer grows too large, which substantially improves translation quality.
"""

from __future__ import annotations

import time
from typing import List, Optional, Tuple

from app.models.data import RecognitionResult, Subtitle

_SENTENCE_ENDERS = set(".!?。！？…)\"”’")
_WORD_JOIN = " "


class SentenceBuilder:
    def __init__(self, max_chars: int = 200, max_idle_seconds: float = 4.0):
        self.max_chars = max_chars
        self.max_idle_seconds = max_idle_seconds
        self._parts: List[Tuple[str, float]] = []  # (text, confidence)
        self._last_update: Optional[float] = None

    @staticmethod
    def _join(parts: List[Tuple[str, float]]) -> str:
        texts = [p[0] for p in parts]
        out = texts[0] if texts else ""
        for t in texts[1:]:
            out = out + (_WORD_JOIN if not out.endswith(" ") and not t.startswith(" ") else "") + t
        return out.strip()

    @staticmethod
    def _is_complete(text: str) -> bool:
        if not text:
            return False
        last = text[-1]
        if last in _SENTENCE_ENDERS:
            return True
        if text.endswith(('."', '!"', '?"', '。”', '。”')):
            return True
        return False

    def feed(self, result: RecognitionResult) -> Optional[Subtitle]:
        text = result.text.strip()
        if not text:
            return None
        self._parts.append((text, result.confidence))
        self._last_update = time.time()

        joined = self._join(self._parts)
        if self._is_complete(joined) or len(joined) >= self.max_chars:
            return self._emit()
        return None

    def flush(self) -> Optional[Subtitle]:
        """Emit whatever is buffered (called on shutdown / idle timeout)."""
        if not self._parts:
            return None
        return self._emit()

    def _emit(self) -> Subtitle:
        joined = self._join(self._parts)
        conf = sum(p[1] for p in self._parts) / len(self._parts) if self._parts else 0.0
        self._parts.clear()
        self._last_update = None
        return Subtitle(original=joined, recognition_latency=0.0)

    def maybe_idle_emit(self) -> Optional[Subtitle]:
        """Emit if the buffer has been idle longer than ``max_idle_seconds``."""
        if self._parts and self._last_update is not None:
            if time.time() - self._last_update >= self.max_idle_seconds:
                return self._emit()
        return None
