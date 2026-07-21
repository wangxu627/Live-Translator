"""Rolling subtitle window (T019).

Keeps the most recent N subtitle lines so the overlay can show a scrolling history
without unbounded memory growth (design §16, risk: long subtitle accumulation).
"""

from __future__ import annotations

import threading
from typing import List

from app.models.data import OverlayItem


class RollingSubtitleWindow:
    def __init__(self, max_items: int = 8):
        self.max_items = max(1, max_items)
        self._items: List[OverlayItem] = []
        self._lock = threading.Lock()

    def add(self, item: OverlayItem) -> None:
        with self._lock:
            self._items.append(item)
            while len(self._items) > self.max_items:
                self._items.pop(0)

    def snapshot(self) -> List[OverlayItem]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)
