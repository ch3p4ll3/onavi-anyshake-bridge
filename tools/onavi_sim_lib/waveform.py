"""Three-axis test waveform."""

from __future__ import annotations

import math

class Waveform:
    """Deterministic 3-axis sine wave in raw offset-binary counts.

    The DC offsets are distinct per axis (X=+8000, Y=-6000, Z=0 around the
    32768 midscale) so the E2E check can verify the axis mapping end to end.
    """

    def __init__(self, *, resolution: int = 16, freq_hz: float = 1.0) -> None:
        self.resolution = resolution
        self.freq_hz = freq_hz
        self.mid = 1 << (resolution - 1)
        self.amp = (1 << (resolution - 1)) // 8   # 1/8 of full scale
        self.offsets = {"x": self.amp * 2, "y": -self.amp * 3 // 2, "z": 0}

    def sample(self, n: int, rate: float) -> tuple[int, int, int]:
        t = n / rate
        phase = 2.0 * math.pi * self.freq_hz * t
        out = []
        for axis in ("x", "y", "z"):
            raw = (self.mid + self.offsets[axis]
                   + int(self.amp * math.sin(phase + {"x": 0.0,
                                                      "y": 2.1,
                                                      "z": 4.2}[axis])))
            out.append(max(0, min((1 << self.resolution) - 1, raw)))
        return tuple(out)  # type: ignore[return-value]
