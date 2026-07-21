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


def _escape(text: str) -> str:
    return (text or "").replace("<", "&lt;").replace(">", "&gt;")


def render_items_html(items: List[OverlayItem], show_original: bool = False) -> str:
    """把字幕条目渲染为 HTML(纯函数,便于测试)。

    show_original=False 时仅显示中文译文;若某条译文为空则回退显示原文,避免空行。
    show_original=True 时显示原文(白)+ 译文(黄)双语。
    """
    parts: List[str] = []
    for it in items:
        orig = _escape(it.original)
        trans = _escape(it.translated)
        if show_original:
            lines = []
            if orig:
                lines.append(f'<span style="color:{_ORIGINAL_COLOR};">{orig}</span>')
            if trans:
                lines.append(f'<span style="color:{_TRANSLATED_COLOR};">{trans}</span>')
            body = "<br/>".join(lines)
        else:
            # 仅中文:优先译文,译文为空时回退原文
            text = trans or orig
            color = _TRANSLATED_COLOR if trans else _ORIGINAL_COLOR
            body = f'<span style="color:{color};">{text}</span>' if text else ""
        if body:
            parts.append(f'<p style="margin:2px 0;">{body}</p>')
    return "".join(parts)


class OverlayRenderer(QWidget):
    def __init__(
        self,
        font_size: int = 26,
        font_family: str = "Microsoft YaHei",
        max_lines: int = 8,
        show_original: bool = False,
    ):
        super().__init__()
        self._font_size = font_size
        self._font_family = font_family
        self._max_lines = max_lines
        self._show_original = show_original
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

    def set_show_original(self, show_original: bool) -> None:
        self._show_original = show_original
        self.set_items(self._items)

    def set_items(self, items: List[OverlayItem]) -> None:
        self._items = list(items)[-self._max_lines:]
        self._text.setHtml(render_items_html(self._items, self._show_original))
        self._text.moveCursor(QTextCursor.End)
