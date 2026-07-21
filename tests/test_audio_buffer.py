import numpy as np

from app.audio.buffer import AudioBuffer
from app.models.data import AudioChunk


def _frames(n, channels=1):
    return np.random.rand(n, channels).astype(np.float32)


def test_buffer_emits_one_second_chunks():
    buf = AudioBuffer(sample_rate=16000, chunk_duration=1.0)
    total = int(16000 * 2.5)
    chunks = []
    step = 8000
    for i in range(0, total, step):
        chunks += buf.feed(_frames(step))
    assert len(chunks) == 2
    for c in chunks:
        assert isinstance(c, AudioChunk)
        assert abs(c.duration - 1.0) < 1e-6
        assert c.pcm.dtype == np.int16
    rest = buf.flush()
    assert len(rest) == 1
    assert abs(rest[0].duration - 0.5) < 1e-6


def test_buffer_handles_mono_conversion():
    buf = AudioBuffer(sample_rate=16000, chunk_duration=1.0, channels=2)
    chunks = buf.feed(_frames(16000, channels=2))
    assert len(chunks) == 1
    assert chunks[0].pcm.ndim == 1
