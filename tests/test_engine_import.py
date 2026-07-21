"""Ensure the engine and core modules import without heavy GUI/ML deps (PySide6, torch,
faster-whisper, soundcard, httpx). This guards the SDD principle that business logic is
decoupled from concrete engines/UI (ADR-004, ADR-006)."""


def test_engine_importable_without_gui():
    import app.engine.pipeline as engine

    assert engine.Pipeline is not None
    assert engine._SENTINEL is not None


def test_translation_provider_factory():
    from app.translation import create_translation_provider

    p = create_translation_provider("openai", api_key="x", model="gpt-4.1-mini")
    assert p.name == "OpenAIProvider"
    o = create_translation_provider("ollama", model="qwen2.5:7b")
    assert o.name == "OllamaProvider"
