"""WASAPI loopback audio capture (T005).

Captures all Windows playback audio via the default speaker's loopback device using
the `soundcard` library (which wraps WASAPI on Windows). The capture runs in a
dedicated thread; it only yields raw float frames. Chunking is handled by
:class:`app.audio.buffer.AudioBuffer`.
"""

from __future__ import annotations

from typing import Iterator, Optional

import numpy as np

from app.utils.logging import get_logger

logger = get_logger("audio")


class WasapiLoopbackCapture:
    """Blocking reader of system playback audio."""

    def __init__(self, sample_rate: int = 16000, channels: int = 1, device_index: Optional[int] = None):
        self.sample_rate = sample_rate
        self.channels = channels
        self.device_index = device_index
        self._device = None
        self._stop = False

    # ---- device selection ------------------------------------------------- #
    def _select_device(self):
        import soundcard as sc

        if self.device_index is not None:
            speaker = sc.get_speaker(id=self.device_index)
        else:
            speaker = sc.default_speaker()
        # The loopback "microphone" tied to a speaker captures its output.
        device = sc.get_microphone(id=speaker.id, include_loopback=True)
        logger.info(f"Selected loopback device: {device.name}")
        return device

    def open(self) -> None:
        if self._device is not None:
            return
        self._device = self._select_device()
        self._stop = False

    def close(self) -> None:
        self._stop = True
        self._device = None

    @property
    def is_open(self) -> bool:
        return self._device is not None

    # ---- reading ---------------------------------------------------------- #
    def read_frames(self, num_frames: int) -> np.ndarray:
        """Record ``num_frames`` of audio, returning float32 frames shaped (n, ch)."""
        if self._device is None:
            raise RuntimeError("Capture not opened; call open() first")
        frames = self._device.record(numframes=num_frames, samplerate=self.sample_rate)
        return np.asarray(frames, dtype=np.float32)

    def stream(self, frames_per_read: int) -> Iterator[np.ndarray]:
        """Yield raw float frames until :meth:`close` is called."""
        self.open()
        logger.info("Audio capture started")
        try:
            while not self._stop:
                yield self.read_frames(frames_per_read)
        finally:
            logger.info("Audio capture stopped")
