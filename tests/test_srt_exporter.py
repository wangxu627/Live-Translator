import os
import tempfile

from app.exporter.srt import SrtExporter, _fmt_time
from app.models.data import HistoryRecord


def test_time_format():
    assert _fmt_time(3661.5) == "01:01:01,500"
    assert _fmt_time(0) == "00:00:00,000"


def test_export_valid_srt():
    recs = [
        HistoryRecord(
            original="Hi there",
            translated="你好",
            timestamp=1.0,
            recognition_latency=0.2,
            translation_latency=0.3,
        ),
        HistoryRecord(
            original="Bye now",
            translated="再见",
            timestamp=3.0,
        ),
    ]
    path = tempfile.mktemp(suffix=".srt")
    try:
        SrtExporter().export(recs, path)
        text = open(path, encoding="utf-8").read()
        assert "1" in text
        assert "Hi there" in text
        assert "你好" in text
        assert "00:00:01,000 --> 00:00:03,000" in text
        assert "Bye now" in text
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_export_empty_is_safe():
    path = tempfile.mktemp(suffix=".srt")
    # empty input should not raise and should return the target path unchanged
    returned = SrtExporter().export([], path)
    assert returned == path
