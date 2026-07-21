"""Logging setup (T004) using loguru.

Provides rotating, component-separated log files:
  - application.log  (everything)
  - stt.log         (only the "stt" logger)
  - translation.log (only the "translation" logger)
Debug mode is controlled by the configured level.
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger

_INITIALIZED = False

# Component filters: logger name starts with the given prefix.
_COMPONENT_FILTERS = {
    "stt": lambda record: record["extra"].get("component") == "stt",
    "translation": lambda record: record["extra"].get("component") == "translation",
}


def setup_logging(level: str = "INFO", log_dir: str = "logs", rotation: str = "10 MB", retention: int = 5) -> None:
    """Configure loguru sinks. Idempotent."""
    global _INITIALIZED
    if _INITIALIZED:
        return

    logger.remove()  # drop default handler
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    fmt = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{extra[component]}</cyan> | "
        "<level>{message}</level>"
    )

    # Console
    logger.add(
        sys.stderr,
        level=level,
        format=fmt,
        colorize=True,
        backtrace=False,
        diagnose=False,
    )

    # All-purpose application log
    logger.add(
        str(log_path / "application.log"),
        level=level,
        format=fmt,
        rotation=rotation,
        retention=retention,
        encoding="utf-8",
        enqueue=True,
    )

    # Component-specific logs
    for component, filt in _COMPONENT_FILTERS.items():
        logger.add(
            str(log_path / f"{component}.log"),
            level=level,
            format=fmt,
            rotation=rotation,
            retention=retention,
            encoding="utf-8",
            filter=filt,
            enqueue=True,
        )

    _INITIALIZED = True


def get_logger(component: str):
    """Return a logger pre-tagged with a component name for file routing."""
    return logger.bind(component=component)
