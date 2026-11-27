"""Frame-level counters shared by the parser and stats."""

from __future__ import annotations

import threading
from typing import Any, Callable, Mapping

class Counters:
    """Thread-safe monotonic counters.

    ``FrameParser`` and ``SensorReader`` only ever need ``inc``/``get``/
    ``add``/``snapshot``; :class:`onavi_anyshake_bridge.bridge.Stats` extends
    this to add periodic rate reporting.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: dict[str, int] = {}

    def inc(self, key: str, n: int = 1) -> None:
        with self._lock:
            self._counts[key] = self._counts.get(key, 0) + n

    def get(self, key: str) -> int:
        with self._lock:
            return self._counts.get(key, 0)

    def add(self, mapping: Mapping[str, int]) -> None:
        with self._lock:
            for key, n in mapping.items():
                if n:
                    self._counts[key] = self._counts.get(key, 0) + n

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)
