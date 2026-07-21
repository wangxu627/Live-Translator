"""Whisper model manager (T013) and GPU detection (T014)."""

from __future__ import annotations

import threading
from pathlib import Path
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
    """Owns the active STT provider and supports switching models at runtime.

    支持两种模型来源,按优先级解析:

    1. ``download_root``:用户显式给出的目录(含 ``config.json`` 的扁平目录),直接用
    2. ``models_dir`` 下 ``faster-whisper-{model_name}/``:本地模型仓库
    3. 退回到 HuggingFace Hub 名称 (``Systran/faster-whisper-{model_name}``)

    ``model_name`` 始终保留为 UI 友好的短名(``small`` / ``large-v3`` 等),
    本地解析只影响传给底层 ``WhisperModel`` 的实际加载路径。
    """

    def __init__(
        self,
        model_name: str = "large-v3",
        device: str = "auto",
        compute_type: str = "auto",
        beam_size: int = 5,
        language: str = "en",
        cpu_threads: int = 0,
        download_root: Optional[str] = None,
        models_dir: Optional[str] = None,
    ):
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self.beam_size = beam_size
        self.language = language
        self.cpu_threads = cpu_threads
        self.download_root = download_root
        self.models_dir = models_dir
        self._provider: Optional[FasterWhisperProvider] = None
        # 必须用 RLock:transcribe() 会调用 self.provider property,而 property 内部
        # 也会再次获取这把锁做 lazy-init。普通 Lock 在同一线程第二次 acquire 时
        # 会永久阻塞(实际生产中表现为:Whisper 转写阶段卡死)。
        self._lock = threading.RLock()

    # ---- local model resolution ----------------------------------------- #
    def _resolve_local_path(self, model_name: str) -> Optional[str]:
        """如果本地有该模型目录,返回绝对路径;否则返回 None(走 HF 下载)。

        解析顺序:
        1. ``download_root`` 显式指定
        2. ``model_name`` 本身是已存在的路径(绝对或相对),如
           ``models/faster-whisper-small.en`` 或 ``D:/models/foo``
        3. ``models_dir`` 下 ``faster-whisper-{model_name}/``
        4. 都没有 → None,faster-whisper 走 HF 仓库
        """
        if self.download_root:
            return self.download_root
        # 路径直写:允许 yaml 里写 ``model: models/faster-whisper-small.en``
        try:
            direct = Path(model_name)
            if direct.is_dir() and (direct / "config.json").exists():
                return str(direct.resolve())
        except OSError:  # noqa: BLE001
            pass
        if not self.models_dir:
            return None
        candidate = Path(self.models_dir) / f"faster-whisper-{model_name}"
        try:
            if candidate.is_dir() and (candidate / "config.json").exists():
                return str(candidate.resolve())
        except OSError:  # noqa: BLE001
            return None
        return None

    @property
    def provider(self) -> FasterWhisperProvider:
        with self._lock:
            if self._provider is None:
                self._provider = self._build(self.model_name)
                self._provider.initialize()
            return self._provider

    def _build(self, model_name: str) -> FasterWhisperProvider:
        local_path = self._resolve_local_path(model_name)
        effective = local_path or model_name
        if local_path:
            logger.info(f"Loading Whisper model from local path: {local_path}")
        return FasterWhisperProvider(
            model_name=effective,
            device=self.device,
            compute_type=self.compute_type,
            beam_size=self.beam_size,
            language=self.language,
            cpu_threads=self.cpu_threads,
            download_root=None,  # 已解析到本地路径,不再需要 cache_dir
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
        # 关键:不能在锁内调 self.provider,否则会重入(RLock 已能容忍,
        # 但保持显式窄作用域更安全)。
        provider = self.provider
        return provider.transcribe(segment)

    def shutdown(self) -> None:
        if self._provider is not None:
            self._provider.shutdown()
            self._provider = None
