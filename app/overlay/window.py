"""Always-on-top bilingual overlay window (T026, T028-T032).

Features: frameless + always-on-top, draggable, opacity control, font size control,
remembered position, and automatic scrolling of the most recent subtitles. Does not
steal keyboard focus (design §15).
"""

from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget

from app.config.manager import OverlayConfig
from app.models.data import OverlayItem
from app.overlay.bridge import OverlayBridge
from app.overlay.renderer import OverlayRenderer
from app.utils.logging import get_logger

logger = get_logger("overlay")


class OverlayWindow(QWidget):
    def __init__(
        self,
        config: OverlayConfig,
        bridge: OverlayBridge,
        save_position_callback: Optional[Callable[[int, int], None]] = None,
    ):
        super().__init__()
        self._cfg = config
        self._save_position = save_position_callback
        self._items: List[OverlayItem] = []
        self._drag_pos = None

        self._init_window()
        self.renderer = OverlayRenderer(
            font_size=config.font_size,
            font_family=config.font_family,
            max_lines=config.max_lines,
        )
        from PySide6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.renderer)

        bridge.item_received.connect(self._on_item)

    # ---- window setup ----------------------------------------------------- #
    def _init_window(self) -> None:
        flags = (
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("background-color: rgba(12,12,14,0.62); border-radius: 10px;")
        self.setWindowOpacity(max(0.1, self._cfg.opacity / 100.0))

        width = self._cfg.width
        if self._cfg.position_x is not None and self._cfg.position_y is not None:
            self._set_visible_geometry(self._cfg.position_x, self._cfg.position_y, width, 200)
        else:
            # default: bottom-center of the primary screen
            screen = self._available_geometry()
            if screen:
                x = screen.x() + (screen.width() - width) // 2
                y = screen.y() + screen.height() - 220
                self._set_visible_geometry(x, y, width, 200)
            else:
                self.resize(width, 200)
        logger.info(f"Overlay geometry set to {self.geometry().getRect()}")

    def _available_geometry(self, x: int | None = None, y: int | None = None):
        app = QApplication.instance()
        if app is None:
            return None
        screen = QApplication.screenAt(QPoint(x or 0, y or 0)) or QApplication.primaryScreen()
        return screen.availableGeometry() if screen else None

    def _set_visible_geometry(self, x: int, y: int, width: int, height: int) -> None:
        screen = self._available_geometry(x, y)
        if screen is None:
            self.setGeometry(x, y, width, height)
            return

        width = min(width, screen.width())
        height = min(height, screen.height())
        margin = 16
        min_x = screen.x() + margin
        min_y = screen.y() + margin
        max_x = screen.x() + screen.width() - width - margin
        max_y = screen.y() + screen.height() - height - margin
        if max_x < min_x:
            min_x = max_x = screen.x()
        if max_y < min_y:
            min_y = max_y = screen.y()
        clamped_x = max(min_x, min(x, max_x))
        clamped_y = max(min_y, min(y, max_y))
        if (clamped_x, clamped_y) != (x, y):
            logger.warning(
                f"Overlay position ({x}, {y}) was off-screen; clamped to ({clamped_x}, {clamped_y})"
            )
        self.setGeometry(clamped_x, clamped_y, width, height)

    # ---- live updates from settings -------------------------------------- #
    def set_opacity(self, opacity: int) -> None:
        self._cfg.opacity = opacity
        self.setWindowOpacity(max(0.1, opacity / 100.0))

    def set_font(self, size: int, family: str) -> None:
        self._cfg.font_size = size
        self._cfg.font_family = family
        self.renderer.set_font(size, family)

    def set_max_lines(self, n: int) -> None:
        self._cfg.max_lines = n
        self.renderer.set_items(self._items)

    # ---- item handling ---------------------------------------------------- #
    def _on_item(self, item: OverlayItem) -> None:
        if item.original == "" and item.translated == "":
            self._items.clear()
            self.renderer.set_items(self._items)
            return
        self._items.append(item)
        if len(self._items) > self._cfg.max_lines:
            self._items.pop(0)
        self.renderer.set_items(self._items)

    # ---- dragging (T029) -------------------------------------------------- #
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_pos = None
        if self._save_position:
            self._save_position(self.x(), self.y())

    # ---- persistence (T030) ---------------------------------------------- #
    def closeEvent(self, event) -> None:  # noqa: N802
        if self._save_position:
            self._save_position(self.x(), self.y())
        super().closeEvent(event)
