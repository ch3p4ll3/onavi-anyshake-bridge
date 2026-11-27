"""Bounded sample buffer used on underrun."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Any, Callable, Sequence

from ..anyshake import (
    CHANNEL_SIZE,
    OutputError,
    build_packet,
    create_output_sink,
)
from ..onavi import Counters, OnaviError, Sample, SensorReader, check_rate, map_sample
from .bridge_log import log
from .rate_limited_log import RateLimitedLog
from .stats import Stats

class RingBuffer:
    """Bounded sample queue shared by the reader and writer threads.

    On overflow the *oldest* samples are dropped and the event is counted --
    the writer must never see silently missing history.
    """

    def __init__(self, maxlen: int, *, stats: Stats | None = None,
                 logger: logging.Logger | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if maxlen < CHANNEL_SIZE:
            raise ValueError(f"ring buffer must hold at least {CHANNEL_SIZE} samples")
        self._maxlen = maxlen
        self._q: deque[Sample] = deque()
        self._lock = threading.Lock()
        self.stats = stats
        self._warn = RateLimitedLog(logger or log, clock=clock)

    def put_many(self, items: Sequence[Sample]) -> None:
        if not items:
            return
        with self._lock:
            before = len(self._q)
            self._q.extend(items)
            while len(self._q) > self._maxlen:
                self._q.popleft()
            dropped = before + len(items) - len(self._q)
        if self.stats is not None:
            self.stats.inc("samples_in", len(items))
            if dropped:
                self.stats.inc("ring_overruns", dropped)
        if dropped:
            self._warn.warn(
                "ring_overrun",
                "sample ring buffer full (%d slots): dropped %d oldest samples",
                self._maxlen, dropped,
            )

    def take(self, n: int) -> list[Sample]:
        with self._lock:
            out: list[Sample] = []
            for _ in range(n):
                if not self._q:
                    break
                out.append(self._q.popleft())
            return out

    def __len__(self) -> int:
        with self._lock:
            return len(self._q)
