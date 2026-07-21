"""Configuration management (T003).

Loads/saves YAML config and provides typed access via pydantic models.
Configuration persists between runs (FR-011).
"""

from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path
from typing import Any, Dict

import yaml
from pydantic import BaseModel, Field

from app.utils.logging import get_logger

logger = get_logger("config")

# Whisper model sizes exposed in the settings UI (kept here so the UI can list
# them without importing the heavy STT module / torch).
SUPPORTED_MODELS: list[str] = [
    "tiny",
    "tiny.en",
    "base",
    "base.en",
    "small",
    "small.en",
    "models/faster-whisper-small.en",
    "medium",
    "medium.en",
    "large-v3",
]


# --------------------------------------------------------------------------- #
# Typed configuration schema
# --------------------------------------------------------------------------- #
class AudioConfig(BaseModel):
    sample_rate: int = 16000
    chunk_duration: float = 1.0
    device_index: int | None = None
    channels: int = 1


class SttConfig(BaseModel):
    provider: str = "faster-whisper"
    model: str = "large-v3"
    beam_size: int = 5
    language: str = "en"
    compute_type: str = "auto"
    cpu_threads: int = 0
    device: str = "auto"
    # 本地模型根目录(包含 faster-whisper-<size>/ 子目录或直接是 snapshot 扁平目录)。
    # 留空走 HuggingFace 默认缓存 (~/.cache/huggingface/hub/)。
    models_dir: str = "models"
    # 设为 null 表示让 faster-whisper 在 models_dir 下按模型名自行选择子目录;
    # 也可显式指定单个模型路径。
    download_root: str | None = None


class VadConfig(BaseModel):
    enabled: bool = True
    threshold: float = 0.5
    min_speech_ms: int = 250
    max_silence_ms: int = 600
    padding_ms: int = 300
    # 是否启用连续语音的时长上限强制切分。
    # True: 达到 max_segment_ms 后立即切段; False: 仅依赖静音结束切段。
    enforce_max_segment: bool = True
    # 连续语音无停顿时的强制切分上限,避免长时间不产出字幕
    max_segment_ms: int = 8000
    # 调试用:开启后,每段切出来的语音段会被写到 wav 文件,便于人工听检切片效果
    dump_segments: bool = False
    dump_dir: str = "logs/vad_segments"


class SubtitleConfig(BaseModel):
    max_visible: int = 8
    dedup_enabled: bool = True
    dedup_threshold: float = 0.85


class TranslationConfig(BaseModel):
    enabled: bool = True
    provider: str = "openai"
    api_base: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4.1-mini"
    target_language: str = "zh"
    timeout: float = 5.0
    max_retries: int = 3
    retry_backoff: float = 0.5


class OverlayConfig(BaseModel):
    font_size: int = 26
    opacity: int = 90
    max_lines: int = 8
    position_x: int | None = None
    position_y: int | None = None
    width: int = 900
    # 窗口高度(可通过拖拽边缘调整并持久化)。
    height: int = 200
    always_on_top: bool = True
    font_family: str = "Microsoft YaHei"
    # 是否显示原文。False 表示仅显示中文译文(默认),True 表示原文+译文双语。
    show_original: bool = False


class HistoryConfig(BaseModel):
    enabled: bool = True
    db_path: str = "data/subtitles.db"
    max_records: int = 10000


class LoggingConfig(BaseModel):
    level: str = "INFO"
    dir: str = "logs"
    rotation: str = "10 MB"
    retention: int = 5


class ExporterConfig(BaseModel):
    default_format: str = "srt"
    out_dir: str = "exports"


class AppConfig(BaseModel):
    audio: AudioConfig = Field(default_factory=AudioConfig)
    stt: SttConfig = Field(default_factory=SttConfig)
    vad: VadConfig = Field(default_factory=VadConfig)
    subtitle: SubtitleConfig = Field(default_factory=SubtitleConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    overlay: OverlayConfig = Field(default_factory=OverlayConfig)
    history: HistoryConfig = Field(default_factory=HistoryConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    exporter: ExporterConfig = Field(default_factory=ExporterConfig)


# --------------------------------------------------------------------------- #
# Manager
# --------------------------------------------------------------------------- #
class ConfigManager:
    """Loads, holds, and persists application configuration."""

    def __init__(self, path: str | Path = "config/config.yaml"):
        self._path = Path(path)
        self._lock = threading.Lock()
        self._config = AppConfig()
        self.load()

    # ---- loading ---------------------------------------------------------- #
    def load(self) -> AppConfig:
        if self._path.exists():
            try:
                with self._path.open("r", encoding="utf-8") as fh:
                    raw = yaml.safe_load(fh) or {}
                self._config = AppConfig(**raw)
                logger.info(f"Loaded config from {self._path}")
            except Exception as exc:  # noqa: BLE001
                logger.error(f"Failed to load config ({exc}); using defaults")
                self._config = AppConfig()
        else:
            logger.warning(f"Config {self._path} not found; writing defaults")
            self.save()
        return self._config

    # ---- saving ----------------------------------------------------------- #
    def save(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            # keep a backup of the previous config
            if self._path.exists():
                backup = self._path.with_suffix(".yaml.bak")
                shutil.copy(self._path, backup)
            with self._path.open("w", encoding="utf-8") as fh:
                yaml.safe_dump(
                    self._config.model_dump(), fh, sort_keys=False, allow_unicode=True
                )
        logger.info(f"Saved config to {self._path}")

    # ---- access ----------------------------------------------------------- #
    @property
    def config(self) -> AppConfig:
        return self._config

    def update(self, section: str, **kwargs: Any) -> None:
        """Update a top-level section and persist."""
        section_model = getattr(self._config, section)
        for key, value in kwargs.items():
            if hasattr(section_model, key):
                setattr(section_model, key, value)
            else:
                logger.warning(f"Unknown config key {section}.{key}")
        self.save()

    def set_api_key(self, api_key: str) -> None:
        self._config.translation.api_key = api_key
        self.save()

    def to_dict(self) -> Dict[str, Any]:
        return self._config.model_dump()

    @staticmethod
    def default() -> AppConfig:
        return AppConfig()
