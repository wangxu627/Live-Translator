"""SQLite storage (T033-T036, design §14, ADR-003).

Zero-dependency (stdlib ``sqlite3``) persistence for subtitle history and key/value
configuration. All writes are serialized behind a lock so multiple pipeline workers can
safely share one connection (design §12: no shared mutable state beyond queues/DB).
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import List, Optional

import sqlite3

from app.models.data import HistoryRecord
from app.utils.logging import get_logger

logger = get_logger("storage")


class SQLiteManager:
    def __init__(self, db_path: str = "data/subtitles.db", max_records: int = 10000, enabled: bool = True):
        self.db_path = db_path
        self.max_records = max_records
        self.enabled = enabled
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = threading.Lock()

    # ---- lifecycle -------------------------------------------------------- #
    def initialize(self) -> None:
        if not self.enabled:
            logger.info("History storage disabled")
            return
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS subtitle_history (
                id TEXT PRIMARY KEY,
                created_at REAL NOT NULL,
                original TEXT NOT NULL,
                translated TEXT NOT NULL,
                recognition_latency REAL,
                translation_latency REAL
            )
            """
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS configuration (key TEXT PRIMARY KEY, value TEXT)"
        )
        self._conn.commit()
        logger.info(f"SQLite initialized at {self.db_path}")

    def shutdown(self) -> None:
        if self._conn is not None:
            try:
                self._conn.commit()
                self._conn.close()
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Error closing DB: {exc}")
            self._conn = None

    # ---- history ---------------------------------------------------------- #
    def save_subtitle(self, record: HistoryRecord) -> None:
        if not self.enabled or self._conn is None:
            return
        with self._lock:
            try:
                self._conn.execute(
                    "INSERT OR REPLACE INTO subtitle_history "
                    "(id, created_at, original, translated, recognition_latency, translation_latency) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        record.id,
                        record.timestamp,
                        record.original,
                        record.translated,
                        record.recognition_latency,
                        record.translation_latency,
                    ),
                )
                self._conn.commit()
                self._maybe_prune()
            except Exception as exc:  # noqa: BLE001
                logger.error(f"Failed to save subtitle: {exc}")

    def _maybe_prune(self) -> None:
        cur = self._conn.execute("SELECT COUNT(*) FROM subtitle_history")
        count = cur.fetchone()[0]
        if count > self.max_records:
            excess = count - self.max_records
            self._conn.execute(
                "DELETE FROM subtitle_history WHERE id IN "
                "(SELECT id FROM subtitle_history ORDER BY created_at ASC LIMIT ?)",
                (excess,),
            )
            self._conn.commit()

    def load_history(self, limit: int = 100) -> List[HistoryRecord]:
        if not self.enabled or self._conn is None:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, created_at, original, translated, recognition_latency, translation_latency "
                "FROM subtitle_history ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            HistoryRecord(
                id=r[0],
                timestamp=r[1],
                original=r[2],
                translated=r[3],
                recognition_latency=r[4] or 0.0,
                translation_latency=r[5] or 0.0,
            )
            for r in rows
        ]

    def clear_history(self) -> None:
        if not self.enabled or self._conn is None:
            return
        with self._lock:
            self._conn.execute("DELETE FROM subtitle_history")
            self._conn.commit()

    # ---- configuration (key/value) --------------------------------------- #
    def save_config(self, key: str, value) -> None:
        if not self.enabled or self._conn is None:
            return
        with self._lock:
            blob = json.dumps(value, ensure_ascii=False)
            self._conn.execute(
                "INSERT OR REPLACE INTO configuration (key, value) VALUES (?, ?)", (key, blob)
            )
            self._conn.commit()

    def get_config(self, key: str, default=None):
        if not self.enabled or self._conn is None:
            return default
        with self._lock:
            row = self._conn.execute("SELECT value FROM configuration WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except Exception:  # noqa: BLE001
            return row[0]
