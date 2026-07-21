"""Main control window (T040 entry point for UI).

A small, non-modal control panel with Start / Stop / Export / Settings / Quit and a
status line. It communicates with the engine purely through callbacks so the UI never
depends on business logic (ADR-006). ``log`` / ``set_status`` are Qt slots invoked from
the background pipeline thread via queued connections, so they are thread-safe.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtCore import Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config.manager import AppConfig
from app.ui.settings import SettingsDialog
from app.utils.logging import get_logger

logger = get_logger("ui")


class ControlWindow(QWidget):
    def __init__(self, config: AppConfig, callbacks: Dict[str, Callable], parent=None):
        super().__init__(parent)
        self._cfg = config
        self._callbacks = callbacks
        self._running = False
        self.setWindowTitle("Live Translator")
        self.setFixedSize(520, 310)

        self._status = QLabel("Idle")
        self._log = QTextEdit()
        self._log.setReadOnly(True)

        btn_start = QPushButton("Start")
        btn_stop = QPushButton("Stop")
        btn_export = QPushButton("Export SRT")
        btn_settings = QPushButton("Settings")
        btn_quit = QPushButton("Quit")
        btn_export.setMinimumWidth(96)
        btn_settings.setMinimumWidth(84)

        btn_start.clicked.connect(self._on_start)
        btn_stop.clicked.connect(self._on_stop)
        btn_export.clicked.connect(self._on_export)
        btn_settings.clicked.connect(self._on_settings)
        btn_quit.clicked.connect(self._on_quit)

        self._btn_start = btn_start
        self._btn_stop = btn_stop
        self._btn_stop.setEnabled(False)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(btn_start)
        row.addWidget(btn_stop)
        row.addWidget(btn_export)
        row.addWidget(btn_settings)
        row.addWidget(btn_quit)

        layout = QVBoxLayout(self)
        layout.addWidget(self._status)
        layout.addLayout(row)
        layout.addWidget(self._log)

        self._append("Ready. Click Start to begin capturing audio.")

    # ---- engine callbacks ------------------------------------------------- #
    def _on_start(self):
        self._running = True
        self._btn_start.setEnabled(False)
        self._btn_stop.setEnabled(True)
        cb = self._callbacks.get("start")
        if cb:
            cb()

    def _on_stop(self):
        self._running = False
        self._btn_start.setEnabled(True)
        self._btn_stop.setEnabled(False)
        cb = self._callbacks.get("stop")
        if cb:
            cb()

    def _on_export(self):
        cb = self._callbacks.get("export")
        if cb:
            cb()

    def _on_quit(self):
        cb = self._callbacks.get("quit")
        if cb:
            cb()

    def _on_settings(self):
        dlg = SettingsDialog(self._cfg, self._callbacks.get("apply_settings"))
        dlg.exec()

    # ---- live updates (thread-safe slots) --------------------------------- #
    @Slot(str)
    def set_status(self, text: str) -> None:
        self._status.setText(text)

    @Slot(bool)
    def set_running(self, running: bool) -> None:
        self._running = running
        self._btn_start.setEnabled(not running)
        self._btn_stop.setEnabled(running)

    @Slot(str)
    def log(self, text: str) -> None:
        self._append(text)

    def _append(self, text: str) -> None:
        self._log.append(text)
