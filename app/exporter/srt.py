"""SRT subtitle exporter (T038).

Produces a valid SubRip file. Timestamps are derived from each record's ``timestamp``:
the start is the record time and the end is the next record's time (or a sensible default
for the last entry), giving a continuous, non-overlapping subtitle track.
"""

from __future__ import annotations

import os
from typing import List

from app.exporter.base import Exporter
from app.models.data import HistoryRecord
from app.utils.logging import get_logger

logger = get_logger("exporter")


def _fmt_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


class SrtExporter(Exporter):
    @property
    def format(self) -> str:
        return "srt"

    def export(self, records: List[HistoryRecord], path: str) -> str:
        if not records:
            logger.warning("No records to export")
            return path
        ordered = sorted(records, key=lambda r: r.timestamp)
        lines: List[str] = []
        for i, rec in enumerate(ordered):
            start = rec.timestamp
            if i + 1 < len(ordered):
                end = ordered[i + 1].timestamp
            else:
                end = start + max(2.0, 0.06 * max(1, len(rec.original)))
            if end <= start:
                end = start + 2.0
            lines.append(str(i + 1))
            lines.append(f"{_fmt_time(start)} --> {_fmt_time(end)}")
            lines.append(rec.original or "")
            lines.append(rec.translated or "")
            lines.append("")  # blank separator

        content = "\n".join(lines).strip() + "\n"
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        logger.info(f"Exported {len(ordered)} subtitles to {path}")
        return path
