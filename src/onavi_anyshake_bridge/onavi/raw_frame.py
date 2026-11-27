"""A validated raw ONAVI frame."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class RawFrame:
    """One parsed sensor frame, still in raw unsigned axis values."""

    x: int
    y: int
    z: int
    resolution: int
    prefix: bytes
