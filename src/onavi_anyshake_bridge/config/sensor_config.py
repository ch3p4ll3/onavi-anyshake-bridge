"""The ``sensor:`` configuration section."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from .axis_mapping import AxisMapping

@dataclass(frozen=True)
class SensorConfig:
    port: str
    baudrate: int = 115200
    resolution: Any = "auto"              # "auto" | 12 | 16 | 24
    checksum: str = "auto"                # "auto" | "none" | "sum8_data" | "sum8_frame"
    axis_map: Mapping[str, AxisMapping] = field(default_factory=dict)
    probe_seconds: float = 2.0            # startup detection / rate probe window
    startup_timeout: float = 30.0         # how long to keep retrying the port
    rate_check: bool = True               # fail startup when rate is insufficient
    probe: bool = True                    # run the probe at all
