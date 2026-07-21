"""Bilingual subtitle renderer (T027).

Renders the most recent overlay items as an HTML list: the original line on top and the
Chinese translation below, color-coded for readability.
"""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFrame, QTextEdit, QVBoxLayout, QWidget

from app.models.data import OverlayItem

_ORIGINAL_COLOR = "#ffffff"
_TRANSLATED_COLOR = "#ffd866"


class OverlayRenderer(QWidget):
    def __init__(self, font_size: int = 26, font_family: str = "Microsoft YaHei", max_lines: int = 8):
        super().__init__()
        self._font_size = font_size
        self._font_family = font_family
        self._max_lines = max_lines
        self._items: List[OverlayItem] = []

        self._text = QTextEdit()
        self._text.setReadOnly(True)
        self._text.setFrameShape(QFrame.NoFrame)
        self._text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._text.setStyleSheet("background: transparent; border: none;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.addWidget(self._text)
        self._apply_style()

    def _apply_style(self) -> None:
        self._text.setStyleSheet(
            f"background: transparent; border: none; "
            f"font-family: '{self._font_family}'; font-size: {self._font_size}px;"
        )

    def set_font(self, size: int, family: str) -> None:
        self._font_size = size
        self._font_family = family
        self._apply_style()
        self.set_items(self._items)

    def set_items(self, items: List[OverlayItem]) -> None:
        self._items = list(items)[-self._max_lines :]
        html_parts = []
        for it in self._items:
            orig = (it.original or "").replace("<", "&lt;").replace(">", "&gt;")
            trans = (it.translated or "").replace("<", "&lt;").replace(">", "&gt;")
            html_parts.append(
                f'<p style="margin:2px 0;">'
                f'<span style="color:{_ORIGINAL_COLOR};">{orig}</span><br/>'
                f'<span style="color:{_TRANSLATED_COLOR};">{trans}</span></p>'
            )
        self._text.setHtml("".join(html_parts) if html_parts else "")
        self._text.moveCursor(QTextCursor.End)
