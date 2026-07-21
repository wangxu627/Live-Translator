"""Application entry point.

Builds the configuration, storage, Qt UI (overlay + control window), and the processing
pipeline, then runs the Qt event loop. The pipeline runs on a background thread so the UI
stays responsive.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from app.config.manager import ConfigManager
from app.engine.pipeline import Pipeline
from app.exporter.srt import SrtExporter
from app.overlay.bridge import OverlayBridge
from app.overlay.window import OverlayWindow
from app.storage.database import SQLiteManager
from app.ui.control import ControlWindow
from app.utils.logging import get_logger, setup_logging


def main() -> int:
    # 1. configuration
    cfg_mgr = ConfigManager("config/config.yaml")
    config = cfg_mgr.config

    # 2. logging
    setup_logging(
        level=config.logging.level,
        log_dir=config.logging.dir,
        rotation=config.logging.rotation,
        retention=config.logging.retention,
    )
    log = get_logger("main")
    log.info("Live Translator starting")

    # 3. storage
    storage = SQLiteManager(
        db_path=config.history.db_path,
        max_records=config.history.max_records,
        enabled=config.history.enabled,
    )
    storage.initialize()

    # 4. Qt application + overlay bridge
    from PySide6.QtCore import Q_ARG, QMetaObject, Qt
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    bridge = OverlayBridge()

    def save_position(x: int, y: int) -> None:
        cfg_mgr.update("overlay", position_x=x, position_y=y)

    overlay = OverlayWindow(config.overlay, bridge, save_position_callback=save_position)
    overlay.show()

    # 5. control window (callbacks reference `pipeline` by name; resolved at call time)
    def export_srt() -> None:
        records = storage.load_history(limit=config.history.max_records)
        if not records:
            control.log("Nothing to export yet")
            return
        out_dir = Path(config.exporter.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = str(out_dir / f"subtitles_{stamp}.srt")
        SrtExporter().export(records, path)
        control.log(f"Exported -> {path}")

    def apply_settings(changes: dict) -> None:
        sectioned: dict = {}
        for key, value in changes.items():
            sec, _, name = key.partition(".")
            sectioned.setdefault(sec, {})[name] = value
        for sec, kv in sectioned.items():
            cfg_mgr.update(sec, **kv)
        if "overlay" in sectioned:
            ov = sectioned["overlay"]
            if "font_size" in ov or "font_family" in ov:
                overlay.set_font(config.overlay.font_size, config.overlay.font_family)
            if "opacity" in ov:
                overlay.set_opacity(config.overlay.opacity)
        pipeline.apply_config(changes)
        control.log("Settings saved & applied")

    control = ControlWindow(
        config,
        callbacks={
            "start": lambda: pipeline.start(),
            "stop": lambda: pipeline.stop(),
            "export": export_srt,
            "apply_settings": apply_settings,
            "quit": app.quit,
        },
    )
    control.show()

    # 6. pipeline (on_log/on_status reference `control`, now defined)
    # The pipeline runs on a background thread, so UI updates must be queued to the
    # GUI thread via signals (thread-safe).
    on_log = lambda s: QMetaObject.invokeMethod(control, "log", Qt.QueuedConnection, Q_ARG(str, s))
    on_status = lambda s: QMetaObject.invokeMethod(
        control, "set_status", Qt.QueuedConnection, Q_ARG(str, s)
    )
    pipeline = Pipeline(
        config=config,
        bridge=bridge,
        storage=storage,
        on_log=on_log,
        on_status=on_status,
    )

    # 7. graceful shutdown
    def _shutdown() -> None:
        log.info("Shutting down")
        pipeline.stop()
        storage.shutdown()

    app.aboutToQuit.connect(_shutdown)

    log.info("UI ready")
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
