"""Whisper model manager (T013) and GPU detection (T014)."""

from __future__ import annotations

import threading
from typing import Dict, Optional

from app.config.manager import SUPPORTED_MODELS
from app.stt.whisper import FasterWhisperProvider
from app.utils.logging import get_logger

logger = get_logger("stt")


def detect_cuda() -> bool:
    """Return True if a CUDA-capable GPU is visible to torch."""
    try:
        import torch

        return bool(torch.cuda.is_available())
    except Exception:  # noqa: BLE001
        return False


def gpu_info() -> Dict[str, object]:
    """Best-effort GPU description; empty fields if unavailable."""
    info: Dict[str, object] = {"cuda_available": False, "device_count": 0, "name": None}
    try:
        import torch

        info["cuda_available"] = torch.cuda.is_available()
        if torch.cuda.is_available():
            info["device_count"] = torch.cuda.device_count()
            info["name"] = torch.cuda.get_device_name(0)
    except Exception:  # noqa: BLE001
        pass
    return info


class WhisperModelManager:
    """Owns the active STT provider and supports switching models at runtime."""

    def __init__(
        self,
        model_name: str = "large-v3",
        device: str = "auto",
        compute_type: str = "auto",
        beam_size: int = 5,
        language: str = "en",
        cpu_threads: int = 0,
        download_root: Optional[str] = None,
    ):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.beam_size = beam_size
        self.language = language
        self.cpu_threads = cpu_threads
        self.download_root = download_root
        self._provider: Optional[FasterWhisperProvider] = None
        self._lock = threading.Lock()

    @property
    def provider(self) -> FasterWhisperProvider:
        with self._lock:
            if self._provider is None:
                self._provider = self._build(self.model_name)
                self._provider.initialize()
            return self._provider

    def _build(self, model_name: str) -> FasterWhisperProvider:
        return FasterWhisperProvider(
            model_name=model_name,
            device=self.device,
            compute_type=self.compute_type,
            beam_size=self.beam_size,
            language=self.language,
            cpu_threads=self.cpu_threads,
            download_root=self.download_root,
        )

    def set_model(self, model_name: str) -> None:
        """Switch to a different Whisper model, releasing the old one."""
        if model_name not in SUPPORTED_MODELS:
            raise ValueError(f"Unsupported model '{model_name}'. Choose from {SUPPORTED_MODELS}")
        with self._lock:
            if self._provider is not None and self._provider.model_name == model_name:
                return
            old = self._provider
            self._provider = self._build(model_name)
            self._provider.initialize()
            self.model_name = model_name
            if old is not None:
                old.shutdown()
        logger.info(f"Switched Whisper model to '{model_name}'")

    def transcribe(self, segment):
        with self._lock:
            provider = self.provider
        return provider.transcribe(segment)

    def shutdown(self) -> None:
        if self._provider is not None:
            self._provider.shutdown()
            self._provider = None
