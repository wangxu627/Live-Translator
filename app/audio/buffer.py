"""Audio chunk buffer (T006).

Receives variable-size raw float frames from the capture and emits fixed-duration
:class:`AudioChunk` objects (default 1.0 s) so downstream stages see a uniform stream.
Leftover samples are carried across reads (continuous chunks).
"""

from __future__ import annotations

import time

import numpy as np

from app.models.data import AudioChunk


class AudioBuffer:
    def __init__(self, sample_rate: int = 16000, chunk_duration: float = 1.0, channels: int = 1):
        self.sample_rate = sample_rate
        self.chunk_duration = chunk_duration
        self.channels = channels
        self._chunk_samples = int(round(sample_rate * chunk_duration))
        self._buffer = np.zeros(0, dtype=np.float32)
        self._last_emit = time.time()

    @staticmethod
    def _to_float_mono(frames: np.ndarray) -> np.ndarray:
        arr = np.asarray(frames, dtype=np.float32)
        if arr.ndim == 2:
            # (n, channels) -> mono by averaging
            arr = arr.mean(axis=1)
        return arr

    def feed(self, frames: np.ndarray) -> list[AudioChunk]:
        """Append frames and return any completed 1-second chunks."""
        mono = self._to_float_mono(frames)
        self._buffer = np.concatenate([self._buffer, mono])

        chunks: list[AudioChunk] = []
        while len(self._buffer) >= self._chunk_samples:
            chunk_samples = self._buffer[: self._chunk_samples]
            self._buffer = self._buffer[self._chunk_samples :]
            pcm_int16 = np.clip(chunk_samples * 32768.0, -32768, 32767).astype(np.int16)
            chunks.append(
                AudioChunk(
                    pcm=pcm_int16,
                    sample_rate=self.sample_rate,
                    duration=self.chunk_duration,
                )
            )
        return chunks

    def flush(self) -> list[AudioChunk]:
        """Emit any remaining (< 1 s) buffered audio as a final chunk."""
        if len(self._buffer) == 0:
            return []
        pcm_int16 = np.clip(self._buffer * 32768.0, -32768, 32767).astype(np.int16)
        self._buffer = np.zeros(0, dtype=np.float32)
        return [
            AudioChunk(
                pcm=pcm_int16,
                sample_rate=self.sample_rate,
                duration=len(pcm_int16) / self.sample_rate,
            )
        ]
