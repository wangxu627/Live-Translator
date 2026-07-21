from pathlib import Path

from app.config.manager import AppConfig, ConfigManager


def test_default_config_schema():
    c = AppConfig()
    assert c.stt.model == "large-v3"
    assert c.audio.sample_rate == 16000
    assert c.translation.target_language == "zh"
    assert c.overlay.max_lines == 8


def test_load_save_roundtrip(tmp_path):
    p = tmp_path / "config.yaml"
    cm = ConfigManager(p)
    cm.update("stt", model="small")
    assert cm.config.stt.model == "small"

    cm2 = ConfigManager(p)
    assert cm2.config.stt.model == "small"


def test_set_api_key_persists(tmp_path):
    p = tmp_path / "config.yaml"
    cm = ConfigManager(p)
    cm.set_api_key("sk-test-123")
    assert cm.config.translation.api_key == "sk-test-123"
    assert "sk-test-123" in p.read_text(encoding="utf-8")
