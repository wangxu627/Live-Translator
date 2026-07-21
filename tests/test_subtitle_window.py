from app.models.data import OverlayItem
from app.subtitle.window import RollingSubtitleWindow


def test_window_caps_size():
    w = RollingSubtitleWindow(max_items=3)
    for i in range(5):
        w.add(OverlayItem(original=str(i), translated=""))
    snap = w.snapshot()
    assert len(snap) == 3
    assert snap[0].original == "2"  # oldest dropped
    assert snap[-1].original == "4"


def test_window_clear():
    w = RollingSubtitleWindow(max_items=3)
    w.add(OverlayItem(original="x", translated=""))
    w.clear()
    assert len(w) == 0
