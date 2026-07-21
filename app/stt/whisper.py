"""faster-whisper STT provider (T012).

Implements :class:`app.stt.base.STTProvider`. Heavy deps (torch, faster_whisper) are
imported lazily inside ``initialize`` so the module is importable without a GPU / ML
runtime (important for tests and UI import).
"""

from __future__ import annotations

import time
from typing import Optional

import numpy as np

from app.models.data import RecognitionResult, SpeechSegment
from app.stt.base import STTProvider
from app.utils.logging import get_logger

logger = get_logger("stt")


class FasterWhisperProvider(STTProvider):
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
        self._model = None

    # ---- lifecycle -------------------------------------------------------- #
    def initialize(self) -> None:
        from faster_whisper import WhisperModel

        device = self._resolve_device()
        compute_type = self._resolve_compute_type(device)
        logger.info(f"Loading Whisper model '{self.model_name}' on {device} ({compute_type})")
        try:
            self._model = WhisperModel(
                self.model_name,
                device=device,
                compute_type=compute_type,
                cpu_threads=self.cpu_threads or 0,
                download_root=self.download_root,
                num_workers=1,
            )
        except ValueError as exc:
            if (
                self.compute_type == "auto"
                and device == "cuda"
                and compute_type == "float16"
                and "float16 compute type" in str(exc)
            ):
                logger.warning(
                    "CUDA backend does not support float16 efficiently; retrying Whisper with int8"
                )
                compute_type = "int8"
                self._model = WhisperModel(
                    self.model_name,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=self.cpu_threads or 0,
                    download_root=self.download_root,
                    num_workers=1,
                )
            else:
                raise
        logger.info(f"Whisper model loaded (device={device})")

    def shutdown(self) -> None:
        self._model = None

    # ---- helpers ---------------------------------------------------------- #
    def _resolve_device(self) -> str:
        if self.device != "auto":
            return self.device
        # 惰性导入,避免与 app.stt.manager 之间的循环导入
        from app.stt.manager import detect_cuda

        return "cuda" if detect_cuda() else "cpu"

    def _resolve_compute_type(self, device: str) -> str:
        if self.compute_type != "auto":
            return self.compute_type
        return "float16" if device == "cuda" else "int8"

    # ---- transcription ---------------------------------------------------- #
    def transcribe(self, segment: SpeechSegment) -> Optional[RecognitionResult]:
        if self._model is None:
            self.initialize()
        audio = segment.pcm.astype(np.float32) / 32768.0
        audio_sec = float(audio.size / segment.sample_rate) if segment.sample_rate else 0.0
        rms = float(np.sqrt(np.mean(audio ** 2))) if audio.size else 0.0
        # 跳过静音/近静音段:异常采集(data discontinuity)或纯静音会让 Whisper 在空内容上
        # 长时间空解码/幻觉,从而卡死整条管线。能量极低直接跳过。
        if audio.size == 0 or rms < 0.005:
            logger.info(f"Skipping near-silent segment audio={audio_sec:.2f}s rms={rms:.5f}")
            return None
        try:
            logger.info(
                f"Transcribing segment audio={audio_sec:.2f}s rms={rms:.5f} "
                f"beam={self.beam_size} language={self.language}"
            )
            started = time.perf_counter()
            segments_gen, info = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=self.beam_size,
                # 外层已经在 SpeechSegmentBuilder 里用 Silero 切好了语音段,
                # 关闭 faster-whisper 的内置 VAD 避免双重切分。
                # 在某些 CUDA/cuDNN 版本组合下,内置 VAD 的预处理会卡住整条转写
                # 路径(参见 docs/diagnose-pipeline.md §4 已知结论)。
                vad_filter=False,
                condition_on_previous_text=False,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Whisper transcription failed: {exc}")
            return None

        parts = [s.text for s in segments_gen if s.text]
        elapsed = time.perf_counter() - started
        rtf = elapsed / audio_sec if audio_sec else 0.0
        text = " ".join(p.strip() for p in parts).strip()
        if not text:
            logger.info(
                f"Whisper returned no text audio={audio_sec:.2f}s elapsed={elapsed:.2f}s rtf={rtf:.2f}"
            )
            return None

        conf = float(getattr(info, "language_probability", 0.0) or 0.0)
        language = getattr(info, "language", self.language) or self.language
        preview = text if len(text) <= 120 else f"{text[:117]}..."
        logger.info(
            f"Transcribed segment audio={audio_sec:.2f}s elapsed={elapsed:.2f}s "
            f"rtf={rtf:.2f} language={language} confidence={conf:.3f} text='{preview}'"
        )
        return RecognitionResult(
            text=text,
            language=language,
            confidence=conf,
            begin_time=segment.start_time,
            end_time=segment.end_time,
        )
