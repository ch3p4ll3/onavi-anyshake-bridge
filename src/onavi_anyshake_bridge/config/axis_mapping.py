"""Axis mapping: which sensor axis feeds which AnyShake channel."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class AxisMapping:
    """Maps one sensor axis onto one AnyShake channel."""

    axis: str          # "X" | "Y" | "Z"
    invert: bool = False
