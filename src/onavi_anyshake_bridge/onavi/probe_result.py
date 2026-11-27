"""Result of the startup rate/resolution probe."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class ProbeResult:
    resolution: int
    checksum_mode: str
    frames: int
    distinct: int
    duplicates: int
    elapsed: float
    garbage_bytes: int
    poll_timeouts: int

    @property
    def frame_rate(self) -> float:
        return self.frames / self.elapsed if self.elapsed > 0 else 0.0

    @property
    def distinct_rate(self) -> float:
        return self.distinct / self.elapsed if self.elapsed > 0 else 0.0
