"""The top-level validated configuration object."""

from __future__ import annotations

from dataclasses import dataclass

from .logging_config import LoggingConfig
from .output_config import OutputConfig
from .response_config import ResponseConfig
from .sensor_config import SensorConfig
from .station_config import StationConfig

@dataclass(frozen=True)
class Config:
    sensor: SensorConfig
    sample_rate: int
    output: OutputConfig
    on_underrun: str
    response: ResponseConfig
    logging: LoggingConfig
    #: Optional FDSN station metadata, used by tools/gen_stationxml.py.
    station: StationConfig | None = None
    #: Warnings collected during validation; logged at runtime (e.g. TODO
    #: response parameters, sample rates Observer does not recognize).
    warnings: tuple[str, ...] = ()
