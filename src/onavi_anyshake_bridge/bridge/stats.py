"""Running counters and periodic rate statistics."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Sequence

from ..onavi import Counters, OnaviError, Sample, SensorReader, check_rate, map_sample

class Stats(Counters):
    """Counters plus periodic rate computation (for the stats log line)."""

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self._clock = clock
        self._rate_lock = threading.Lock()
        self._marked: dict[str, int] = {}
        self._marked_at = clock()

    def mark(self) -> None:
        with self._rate_lock:
            self._marked = self.snapshot()
            self._marked_at = self._clock()

    def take_rates(self) -> dict[str, float]:
        """Counters per second since the last :meth:`mark` call."""
        with self._rate_lock:
            now = self._clock()
            dt = max(now - self._marked_at, 1e-9)
            snapshot = self.snapshot()
            rates = {
                key: (value - self._marked.get(key, 0)) / dt
                for key, value in snapshot.items()
            }
            self._marked = snapshot
            self._marked_at = now
            return rates
