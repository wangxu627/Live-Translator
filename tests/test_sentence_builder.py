from app.models.data import RecognitionResult
from app.subtitle.builder import SentenceBuilder


def _res(text, t=0.0):
    return RecognitionResult(text=text, language="en", confidence=0.9, begin_time=t, end_time=t + 1)


def test_merges_until_sentence_end():
    b = SentenceBuilder()
    assert b.feed(_res("Hello")) is None
    sub = b.feed(_res("everyone."))
    assert sub is not None
    assert sub.original == "Hello everyone."
    # buffer should be empty again
    assert b.feed(_res("Welcome")) is None


def test_idle_emit_and_flush():
    b = SentenceBuilder(max_idle_seconds=0)
    b.feed(_res("partial"))
    sub = b.maybe_idle_emit()
    assert sub is not None
    assert "partial" in sub.original
    assert b.flush() is None  # already emitted


def test_long_buffer_forces_emit():
    b = SentenceBuilder(max_chars=20)
    # a single fragment longer than max_chars is emitted immediately by feed()
    sub = b.feed(_res("this is a fairly long sentence that exceeds the limit"))
    assert sub is not None
    assert len(sub.original) > 20
    # buffer is now empty, so flush() yields nothing
    assert b.flush() is None
