"""Duplicate detection (T020).

Whisper often re-emits the same phrase. This module detects near-duplicate lines against
recent history so the overlay/history stays clean.
"""

from __future__ import annotations

import difflib
from typing import List


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def is_duplicate(text: str, recent: List[str], threshold: float = 0.85) -> bool:
    """Return True if ``text`` is similar enough to any recent line."""
    text_norm = text.strip().lower()
    if not text_norm:
        return True
    for prev in recent:
        if similarity(text_norm, prev.strip().lower()) >= threshold:
            return True
    return False
