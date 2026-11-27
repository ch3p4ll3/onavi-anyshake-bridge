"""Station metadata used by the StationXML generator."""

from __future__ import annotations

from dataclasses import dataclass

from .channel_config import ChannelConfig


@dataclass(frozen=True)
class StationConfig:
    """FDSN station identity, location and channel orientation metadata."""

    network: str
    station: str
    location: str
    name: str
    site: str
    latitude: float
    longitude: float
    elevation: float
    depth: float
    channels: dict[str, ChannelConfig]
    start_date: str | None = None
