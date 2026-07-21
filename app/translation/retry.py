"""Retry / timeout / backoff strategy (T023).

Wraps a callable with exponential backoff so transient network failures don't crash the
pipeline (design §18). Returns ``None`` after exhausting retries.
"""

from __future__ import annotations

import time
from typing import Callable, Optional, TypeVar

from app.utils.logging import get_logger

logger = get_logger("translation")

T = TypeVar("T")


def retry_call(
    func: Callable[..., T],
    *args,
    max_retries: int = 3,
    backoff: float = 0.5,
    component: str = "translation",
    **kwargs,
) -> Optional[T]:
    """Call ``func`` with retries and exponential backoff. Returns ``None`` on final failure."""
    last_exc: Optional[BaseException] = None
    for attempt in range(1, max_retries + 1):
        try:
            return func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            wait = backoff * (2 ** (attempt - 1))
            logger.warning(f"{component} attempt {attempt}/{max_retries} failed: {exc}; retry in {wait:.1f}s")
            if attempt < max_retries:
                time.sleep(wait)
    logger.error(f"{component} failed after {max_retries} attempts: {last_exc}")
    return None
