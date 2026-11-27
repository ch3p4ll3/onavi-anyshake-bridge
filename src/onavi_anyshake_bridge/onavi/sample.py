"""One converted three-axis sample."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class Sample:
    """One sample in signed counts for the sensor axes X/Y/Z."""

    x: int
    y: int
    z: int
    resolution: int
    timestamp: float          # monotonic clock, seconds
