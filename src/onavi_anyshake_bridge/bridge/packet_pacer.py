"""Drift-free monotonic packet scheduler."""

from __future__ import annotations

import math
import time
from typing import Any, Callable, Sequence

from .stats import Stats

class PacketPacer:
    """Absolute-deadline scheduler: slot *n* fires at ``t0 + n*interval``.

    ``sleep`` and ``clock`` are injectable so tests can drive it with a fake
    clock.  If the caller falls behind by whole intervals (stall, slow
    consumer), those slots are *skipped* -- the schedule never bursts to catch
    up, because a burst would read as a doubled sample rate at the receiver.
    """

    def __init__(self, interval: float, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Any] = time.sleep,
                 stats: Stats | None = None) -> None:
        if interval <= 0:
            raise ValueError("interval must be > 0")
        self.interval = interval
        self._clock = clock
        self._sleep = sleep
        self._stats = stats
        self._t0: float | None = None
        self._n = 0

    def start(self, at: float | None = None) -> None:
        self._t0 = self._clock() if at is None else at
        self._n = 0

    @property
    def slots(self) -> int:
        return self._n

    def wait(self) -> float:
        """Sleep until the next slot; return the (actual) send time."""
        if self._t0 is None:
            self.start()
        target = self._t0 + self._n * self.interval
        now = self._clock()
        if now < target:
            self._sleep(target - now)
            now = self._clock()
        self._n += 1
        # If the *next* slot is already due (stall, long blocking write), jump
        # to the first slot strictly after `now` instead of bursting through
        # the backlog: a burst would read as a doubled sample rate upstream.
        next_target = self._t0 + self._n * self.interval
        if now >= next_target:
            slots = math.ceil((now - self._t0) / self.interval - 1e-9)
            skipped = slots + 1 - self._n
            if skipped > 0:
                self._n += skipped
                if self._stats is not None:
                    self._stats.inc("schedule_overruns", skipped)
        return now
