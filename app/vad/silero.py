"""Voice Activity Detection (T009).

Primary implementation uses Silero VAD (torch). A lightweight energy-based fallback is
provided so the pipeline still runs when torch/silero is unavailable (e.g. tests, CPU-only
machines). Both expose the same :class:`Vad` interface.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod

import numpy as np

from app.models.data import AudioChunk
from app.utils.logging import get_logger

logger = get_logger("vad")


class Vad(ABC):
    @abstractmethod
    def is_speech(self, chunk: AudioChunk) -> bool:
        """Return True if the chunk contains speech."""


class SileroVad(Vad):
    def __init__(self, threshold: float = 0.5, sample_rate: int = 16000):
        self.threshold = threshold
        self.sample_rate = sample_rate
        self._model = None
        self._torch = None

    def initialize(self) -> None:
        import torch
        from silero_vad import load_silero_vad

        self._torch = torch
        self._model = load_silero_vad()
        logger.info("Silero VAD loaded")

    def is_speech(self, chunk: AudioChunk) -> bool:
        if self._model is None:
            self.initialize()
        # Silero VAD v5 只接受固定窗口:16kHz 需正好 512 采样,8kHz 需 256。
        # 一个 chunk(通常 1 秒 = 16000 采样)必须切成多个窗口逐窗推理,再聚合。
        window = 512 if self.sample_rate == 16000 else 256
        wav = (chunk.pcm.astype(np.float32) / 32768.0).reshape(-1)
        n = int(wav.shape[0])
        if n < window:
            # 不足一个窗口时补零到窗口长度
            wav = np.pad(wav, (0, window - n))
            n = window

        scores = []
        with self._torch.no_grad():
            for start in range(0, n - window + 1, window):
                frame = np.ascontiguousarray(wav[start:start + window])
                tensor = self._torch.from_numpy(frame).float().unsqueeze(0)  # (1, window)
                prob = self._model(tensor, self.sample_rate)
                scores.append(float(prob.item()))

        if not scores:
            return False
        # 各窗口语音概率取均值,得到 chunk 级判定
        speech_score = float(np.mean(scores))
        return speech_score >= self.threshold


class EnergyVad(Vad):
    """RMS-energy fallback VAD. Tunes its threshold from the first few chunks."""

    def __init__(self, threshold: float = 0.012, adaptive: bool = True, sample_rate: int = 16000):
        self.base_threshold = threshold
        self.adaptive = adaptive
        self.sample_rate = sample_rate
        self._floor = None
        self._n = 0

    def is_speech(self, chunk: AudioChunk) -> bool:
        wav = chunk.pcm.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(wav ** 2))) if wav.size else 0.0
        if self.adaptive and self._floor is None and rms > 0:
            self._floor = rms
        if self.adaptive:
            # slowly track background noise level
            self._floor = 0.98 * (self._floor or rms) + 0.02 * rms
            self._n += 1
            eff = max(self.base_threshold, (self._floor or self.base_threshold) * 3.0)
        else:
            eff = self.base_threshold
        return rms >= eff


def create_vad(enabled: bool, threshold: float, sample_rate: int = 16000) -> Vad:
    """Factory: return a VAD instance based on config.

    The heavy Silero model is loaded lazily on first use (see
    :meth:`SileroVad.is_speech`), so constructing the pipeline never triggers a
    torch/model load. Only an import probe decides whether to fall back to the
    lightweight energy VAD.
    """
    if not enabled:
        # Always-speech VAD => the whole stream is treated as one long utterance.
        logger.info("VAD disabled; treating all audio as speech")

        class _AllSpeech(Vad):
            def is_speech(self, chunk: AudioChunk) -> bool:
                return True

        return _AllSpeech()
    try:
        import silero_vad  # noqa: F401  (cheap import probe; model loads lazily later)
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"silero_vad not importable ({exc}); using energy VAD")
        return EnergyVad(threshold=threshold, sample_rate=sample_rate)
    return SileroVad(threshold=threshold, sample_rate=sample_rate)
