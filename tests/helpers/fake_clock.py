"""Monotonic clock stand-in for scheduler tests."""

from __future__ import annotations

class FakeClock:
    """Monotonic clock stand-in whose ``sleep`` may overshoot."""

    def __init__(self, start: float = 0.0, overshoot: float = 0.0) -> None:
        self.now = float(start)
        self.overshoot = float(overshoot)
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += max(0.0, seconds) + self.overshoot

    def advance(self, seconds: float) -> None:
        self.now += seconds
