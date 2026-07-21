"""Speech segment builder (T010).

Consumes :class:`AudioChunk` objects, uses a :class:`Vad` to decide speech/silence, and
emits a :class:`SpeechSegment` once an utterance ends (silence gap >= max_silence_ms).
Very long utterances are force-finalized to bound Whisper input size.
"""

from __future__ import annotations

import time
from typing import List, Optional

import numpy as np

from app.models.data import AudioChunk, SpeechSegment
from app.vad.silero import Vad


class SpeechSegmentBuilder:
    def __init__(
        self,
        vad: Vad,
        sample_rate: int = 16000,
        min_speech_ms: int = 250,
        max_silence_ms: int = 600,
        padding_ms: int = 300,
        enforce_max_segment: bool = True,
        max_segment_ms: int = 20000,
    ):
        self.vad = vad
        self.sample_rate = sample_rate
        self.min_speech_ms = min_speech_ms
        self.max_silence_ms = max_silence_ms
        self.padding_ms = padding_ms
        self.enforce_max_segment = enforce_max_segment
        self.max_segment_ms = max_segment_ms

        self._speech: List[np.ndarray] = []
        self._silence_samples = 0
        self._in_speech = False
        self._speech_samples = 0
        self._seg_start: Optional[float] = None

    def feed(self, chunk: AudioChunk) -> Optional[SpeechSegment]:
        speech = self.vad.is_speech(chunk)
        n = chunk.n_samples

        if speech:
            if not self._in_speech:
                # start a new utterance; prepend a little padding if available
                self._in_speech = True
                self._seg_start = chunk.timestamp
                self._speech_samples = 0
            self._speech.append(chunk.pcm.astype(np.int16))
            self._speech_samples += n
            self._silence_samples = 0
        else:
            if self._in_speech:
                self._silence_samples += n
                # keep trailing context in the segment
                self._speech.append(chunk.pcm.astype(np.int16))
                if self._silence_samples >= int(self.max_silence_ms / 1000.0 * self.sample_rate):
                    return self._finalize()
            # else: ignore pure silence

        # Optional hard cap for continuous speech segments.
        if (
            self.enforce_max_segment
            and self._in_speech
            and self._speech_samples >= int(self.max_segment_ms / 1000.0 * self.sample_rate)
        ):
            return self._finalize()
        return None

    def _finalize(self) -> Optional[SpeechSegment]:
        if not self._speech:
            self._reset()
            return None
        pcm = np.concatenate(self._speech)
        seg = SpeechSegment(
            pcm=pcm.astype(np.int16),
            sample_rate=self.sample_rate,
            start_time=self._seg_start if self._seg_start is not None else time.time(),
            end_time=time.time(),
        )
        self._reset()
        return seg

    def _reset(self) -> None:
        self._speech = []
        self._silence_samples = 0
        self._in_speech = False
        self._speech_samples = 0
        self._seg_start = None

    def flush(self) -> Optional[SpeechSegment]:
        """Force-emit any in-progress utterance (called on shutdown)."""
        if self._in_speech and self._speech:
            return self._finalize()
        return None
