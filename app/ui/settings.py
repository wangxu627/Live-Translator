"""Settings dialog (T041-T043).

Edits Whisper model, translation provider, API key (masked), API base, model name,
target language, and overlay font size / opacity. Applies changes through a callback
that the engine uses to update the live config.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QSlider,
    QSpinBox,
)

from app.config.manager import AppConfig, SUPPORTED_MODELS
from app.utils.logging import get_logger

logger = get_logger("ui")


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, apply_callback: Optional[Callable[[Dict], None]] = None, parent=None):
        super().__init__(parent)
        self._cfg = config
        self._apply = apply_callback
        self.setWindowTitle("Settings")
        self.setMinimumWidth(420)

        form = QFormLayout(self)

        # Whisper model
        self.model = QComboBox()
        self.model.addItems(SUPPORTED_MODELS)
        self.model.setCurrentText(config.stt.model)
        form.addRow("Whisper model", self.model)

        # Translation provider
        self.provider = QComboBox()
        self.provider.addItems(["openai", "ollama"])
        self.provider.setCurrentText(config.translation.provider)
        form.addRow("Translation provider", self.provider)

        # API key (masked)
        self.api_key = QLineEdit(config.translation.api_key)
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("Required for OpenAI-compatible providers")
        form.addRow("API key", self.api_key)

        # API base
        self.api_base = QLineEdit(config.translation.api_base)
        form.addRow("API base", self.api_base)

        # Translation model
        self.trans_model = QLineEdit(config.translation.model)
        form.addRow("Translation model", self.trans_model)

        # Target language
        self.target = QLineEdit(config.translation.target_language)
        form.addRow("Target language", self.target)

        # Font size
        self.font_size = QSpinBox()
        self.font_size.setRange(12, 72)
        self.font_size.setValue(config.overlay.font_size)
        form.addRow("Font size", self.font_size)

        # Opacity
        self.opacity = QSlider()
        self.opacity.setRange(20, 100)
        self.opacity.setValue(config.overlay.opacity)
        form.addRow("Opacity", self.opacity)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _on_accept(self) -> None:
        changes = {
            "stt.model": self.model.currentText(),
            "translation.provider": self.provider.currentText(),
            "translation.api_key": self.api_key.text(),
            "translation.api_base": self.api_base.text(),
            "translation.model": self.trans_model.text(),
            "translation.target_language": self.target.text(),
            "overlay.font_size": self.font_size.value(),
            "overlay.opacity": self.opacity.value(),
        }
        if self._apply:
            self._apply(changes)
        self.accept()
