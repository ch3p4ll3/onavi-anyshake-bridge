"""SAC pole-zero data structure."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class PoleZero:
    """Everything needed for the SAC file and the StationXML summary."""

    poles: tuple[complex, ...]
    zeros: tuple[complex, ...]
    a0: float
    sensitivity: float          # counts per m/s^2 (S)
    constant: float             # A0 * S
    cutoff_hz: float
    order: int
    sensitivity_source: str     # how S was derived (for the summary)

    @property
    def undefined(self) -> bool:
        return False
