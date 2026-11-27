"""ONAVI-B serial protocol: parsing, conversion and the sensor reader."""

from __future__ import annotations

from .constants import CHECKSUM_CANDIDATES, DEFAULT_BAUDRATE, FRAME_LEN, POLL_BYTE, PREFIX_BY_RESOLUTION, PREFIX_START_BYTES, RESOLUTION_BY_PREFIX
from .onavi_error import OnaviError
from .poll_error import PollError
from .counters import Counters
from .raw_frame import RawFrame
from .sample import Sample
from .parse_event import ParseEvent
from .frame_utils import checksum_ok, map_sample, matched_checksum_modes, parse_axis_map_cli, to_signed
from .frame_parser import FrameParser
from .probe_result import ProbeResult
from .rate_check import check_rate
from .sensor_reader import SensorReader

__all__ = [
    "CHECKSUM_CANDIDATES",
    "Counters",
    "DEFAULT_BAUDRATE",
    "FRAME_LEN",
    "FrameParser",
    "OnaviError",
    "ParseEvent",
    "PollError",
    "PREFIX_BY_RESOLUTION",
    "ProbeResult",
    "RawFrame",
    "RESOLUTION_BY_PREFIX",
    "Sample",
    "SensorReader",
    "check_rate",
    "checksum_ok",
    "map_sample",
    "matched_checksum_modes",
    "parse_axis_map_cli",
    "to_signed",
]
