"""Settings dialog (T041-T043).

Edits Whisper model, translation provider, API key (masked), API base, model name,
target language, and overlay font size / opacity. Applies changes through a callback
that the engine uses to update the live config.
"""

from __future__ import annotations

from typing import Callable, Dict, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
)

from app.config.manager import AppConfig, SUPPORTED_MODELS
from app.utils.logging import get_logger

logger = get_logger("ui")


class SettingsDialog(QDialog):
    _PRESET_LOW_LATENCY = {
        "audio.chunk_duration": 0.2,
        "vad.max_silence_ms": 350,
        "vad.enforce_max_segment": True,
        "vad.max_segment_ms": 5000,
    }
    _PRESET_NATURAL_SENTENCE = {
        "audio.chunk_duration": 0.2,
        "vad.max_silence_ms": 700,
        "vad.enforce_max_segment": False,
        "vad.max_segment_ms": 8000,
    }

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

        # 显示原文(双语)。取消勾选则仅显示中文译文。
        self.show_original = QCheckBox("显示原文(原文 + 译文双语)")
        self.show_original.setChecked(config.overlay.show_original)
        form.addRow("显示模式", self.show_original)

        # Audio chunk duration (seconds): smaller values reduce segmentation granularity.
        self.chunk_duration = QDoubleSpinBox()
        self.chunk_duration.setRange(0.1, 2.0)
        self.chunk_duration.setSingleStep(0.1)
        self.chunk_duration.setDecimals(1)
        self.chunk_duration.setValue(config.audio.chunk_duration)
        form.addRow("Chunk duration (s)", self.chunk_duration)

        # VAD segmentation controls.
        self.max_silence_ms = QSpinBox()
        self.max_silence_ms.setRange(100, 3000)
        self.max_silence_ms.setSingleStep(50)
        self.max_silence_ms.setValue(config.vad.max_silence_ms)
        form.addRow("VAD max silence (ms)", self.max_silence_ms)

        self.enforce_max_segment = QCheckBox("Enable max segment hard cap")
        self.enforce_max_segment.setChecked(config.vad.enforce_max_segment)
        form.addRow("VAD hard cap", self.enforce_max_segment)

        self.max_segment_ms = QSpinBox()
        self.max_segment_ms.setRange(1000, 60000)
        self.max_segment_ms.setSingleStep(500)
        self.max_segment_ms.setValue(config.vad.max_segment_ms)
        form.addRow("VAD max segment (ms)", self.max_segment_ms)

        preset_row = QHBoxLayout()
        btn_low_latency = QPushButton("Preset: Low latency")
        btn_natural = QPushButton("Preset: Natural sentence")
        btn_low_latency.clicked.connect(lambda: self._apply_preset(self._PRESET_LOW_LATENCY))
        btn_natural.clicked.connect(lambda: self._apply_preset(self._PRESET_NATURAL_SENTENCE))
        preset_row.addWidget(btn_low_latency)
        preset_row.addWidget(btn_natural)
        form.addRow("Segmentation presets", preset_row)

        hint = QLabel(
            "Presets only modify chunk duration + VAD segmentation fields. "
            "Click OK to apply at runtime."
        )
        hint.setWordWrap(True)
        form.addRow(hint)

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
            "overlay.show_original": self.show_original.isChecked(),
            "audio.chunk_duration": self.chunk_duration.value(),
            "vad.max_silence_ms": self.max_silence_ms.value(),
            "vad.enforce_max_segment": self.enforce_max_segment.isChecked(),
            "vad.max_segment_ms": self.max_segment_ms.value(),
        }
        if self._apply:
            self._apply(changes)
        self.accept()

    def _apply_preset(self, preset: Dict[str, object]) -> None:
        self.chunk_duration.setValue(float(preset["audio.chunk_duration"]))
        self.max_silence_ms.setValue(int(preset["vad.max_silence_ms"]))
        self.enforce_max_segment.setChecked(bool(preset["vad.enforce_max_segment"]))
        self.max_segment_ms.setValue(int(preset["vad.max_segment_ms"]))
