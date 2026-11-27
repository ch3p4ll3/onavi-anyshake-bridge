"""StationXML channel metadata for one AnyShake output channel."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChannelConfig:
    """One N/E/Z channel's FDSN code and orientation."""

    code: str
    azimuth: float
    dip: float
