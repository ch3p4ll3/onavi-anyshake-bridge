"""Rate-limited warning helper."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Sequence

class RateLimitedLog:
    """Warn at most once per interval per key, reporting suppressed repeats."""

    def __init__(self, logger: logging.Logger, *, interval: float = 5.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._log = logger
        self._interval = interval
        self._clock = clock
        self._entries: dict[str, tuple[float | None, int]] = {}
        self._lock = threading.Lock()

    def warn(self, key: str, msg: str, *args: Any) -> None:
        with self._lock:
            now = self._clock()
            last, suppressed = self._entries.get(key, (None, 0))
            if last is None or now - last >= self._interval:
                self._entries[key] = (now, 0)
                if suppressed:
                    self._log.warning(msg + " [+%d suppressed]", *args, suppressed)
                else:
                    self._log.warning(msg, *args)
            else:
                self._entries[key] = (last, suppressed + 1)
