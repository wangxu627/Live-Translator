from app.subtitle.dedup import is_duplicate, similarity


def test_similarity_basic():
    assert similarity("hello world", "hello world") == 1.0
    assert similarity("hello", "world") < 0.5


def test_duplicate_detection():
    assert is_duplicate("hello world", ["hello world"]) is True
    assert is_duplicate("hello world", ["goodbye"]) is False
    assert is_duplicate("Hello World!", ["hello world"], threshold=0.8) is True
