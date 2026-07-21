import numpy as np

from app.models.data import AudioChunk
from app.vad.silero import EnergyVad, create_vad


def _chunk(level: float, sr: int = 16000, dur: float = 1.0) -> AudioChunk:
    pcm = (np.ones(int(sr * dur), dtype=np.int16) * int(level * 30000))
    return AudioChunk(pcm=pcm, sample_rate=sr, duration=dur)


def test_disabled_vad_treats_all_as_speech():
    vad = create_vad(enabled=False, threshold=0.5)
    assert vad.is_speech(_chunk(0.0)) is True


def test_energy_vad_silence_vs_loud():
    vad = EnergyVad(threshold=0.01)
    vad.is_speech(_chunk(0.001))  # establish noise floor
    assert vad.is_speech(_chunk(0.001)) is False
    assert vad.is_speech(_chunk(0.9)) is True


def test_enabled_vad_does_not_crash_without_torch():
    # When torch/silero are unavailable it must fall back, not raise at construction.
    vad = create_vad(enabled=True, threshold=0.5)
    assert vad.is_speech(_chunk(0.9)) in (True, False)
