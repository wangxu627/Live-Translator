"""Immutable data models used across the pipeline.

Design principle (ADR-007): every stage produces immutable objects that are never
modified after creation. We use ``frozen`` dataclasses so accidental mutation is
caught at runtime.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

import numpy as np


def _new_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class AudioChunk:
    """A fixed-duration slice of captured PCM audio."""

    pcm: np.ndarray               # int16 mono samples
    sample_rate: int
    duration: float               # seconds
    timestamp: float = field(default_factory=time.time)
    id: str = field(default_factory=_new_id)

    @property
    def n_samples(self) -> int:
        return int(self.pcm.shape[0]) if self.pcm is not None else 0


@dataclass(frozen=True)
class SpeechSegment:
    """A contiguous span of speech assembled by the VAD + segment builder."""

    pcm: np.ndarray
    sample_rate: int
    start_time: float             # capture clock when speech began
    end_time: float
    id: str = field(default_factory=_new_id)


@dataclass(frozen=True)
class RecognitionResult:
    """Output of the STT provider for one speech segment."""

    text: str
    language: str
    confidence: float
    begin_time: float
    end_time: float
    id: str = field(default_factory=_new_id)


@dataclass(frozen=True)
class Subtitle:
    """A completed (original) subtitle line, pre-translation."""

    original: str
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=_new_id)
    recognition_latency: float = 0.0


@dataclass(frozen=True)
class TranslationResult:
    """Result of translating a subtitle's original text."""

    source_text: str
    translated_text: str
    latency: float                # seconds
    provider: str = ""
    id: str = field(default_factory=_new_id)


@dataclass(frozen=True)
class OverlayItem:
    """What the overlay renders: an original/translated pair."""

    original: str
    translated: str
    created_at: float = field(default_factory=time.time)
    id: str = field(default_factory=_new_id)


@dataclass(frozen=True)
class HistoryRecord:
    """Persisted record combining recognition + translation latency."""

    original: str
    translated: str
    timestamp: float = field(default_factory=time.time)
    recognition_latency: float = 0.0
    translation_latency: float = 0.0
    id: str = field(default_factory=_new_id)
