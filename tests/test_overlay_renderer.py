"""Tests for overlay display-mode rendering and overlay config defaults."""

from app.config.manager import OverlayConfig
from app.models.data import OverlayItem
from app.overlay.renderer import render_items_html


def _item(original="Hello world", translated="你好世界"):
    return OverlayItem(original=original, translated=translated)


def test_default_mode_shows_translation_only():
    html = render_items_html([_item()], show_original=False)
    assert "你好世界" in html
    assert "Hello world" not in html


def test_bilingual_mode_shows_both():
    html = render_items_html([_item()], show_original=True)
    assert "你好世界" in html
    assert "Hello world" in html


def test_translation_only_falls_back_to_original_when_empty():
    html = render_items_html([_item(translated="")], show_original=False)
    # 译文为空时回退显示原文,避免空行
    assert "Hello world" in html


def test_empty_items_produce_empty_html():
    assert render_items_html([], show_original=False) == ""
    assert render_items_html([], show_original=True) == ""


def test_html_special_chars_escaped():
    html = render_items_html([_item(original="a<b>c", translated="x>y")], show_original=True)
    assert "&lt;b&gt;" in html
    assert "<b>" not in html


def test_overlay_config_display_defaults():
    cfg = OverlayConfig()
    # 默认仅中文
    assert cfg.show_original is False
    # 新增高度字段有默认值
    assert cfg.height == 200
