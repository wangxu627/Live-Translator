"""Exporter interface (T037)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from app.models.data import HistoryRecord


class Exporter(ABC):
    @property
    @abstractmethod
    def format(self) -> str:
        """File extension / format name, e.g. 'srt'."""

    @abstractmethod
    def export(self, records: List[HistoryRecord], path: str) -> str:
        """Write ``records`` to ``path`` and return the written path."""
