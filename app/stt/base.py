"""Abstract STT provider interface (T011, design §9).

Business modules depend only on this interface, never on a concrete engine.
A new engine (whisper.cpp, MLX, Sherpa, Azure) only needs to implement these three
methods to be usable by the pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from app.models.data import RecognitionResult, SpeechSegment


class STTProvider(ABC):
    @abstractmethod
    def initialize(self) -> None:
        """Load the model / allocate resources. Called once before transcription."""

    @abstractmethod
    def transcribe(self, segment: SpeechSegment) -> Optional[RecognitionResult]:
        """Transcribe a speech segment.

        Returns ``None`` when no speech is recognized. Must not raise on a
        transient failure (log + return ``None`` instead) so the pipeline keeps
        running (design §18).
        """

    @abstractmethod
    def shutdown(self) -> None:
        """Release resources."""

    @property
    def name(self) -> str:
        return self.__class__.__name__

    def __enter__(self) -> "STTProvider":
        self.initialize()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.shutdown()
