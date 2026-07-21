from __future__ import annotations

import threading

from app.stt.manager import WhisperModelManager


class _FakeProvider:
    def transcribe(self, segment):
        return f"transcribed:{segment}"


def test_transcribe_does_not_deadlock_when_provider_exists():
    manager = WhisperModelManager()
    manager._provider = _FakeProvider()

    result = []
    thread = threading.Thread(target=lambda: result.append(manager.transcribe("segment")))
    thread.start()
    thread.join(timeout=1)

    assert not thread.is_alive()
    assert result == ["transcribed:segment"]
