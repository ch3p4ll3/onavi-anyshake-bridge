"""Configuration loading, CLI overrides and validation.

The configuration is plain YAML (see ``config.example.yml``). Every key can
be overridden on the command line with ``--set path.to.key=value``."""

from __future__ import annotations

from .config import Config
from .config_error import ConfigError
from .axis_mapping import AxisMapping
from .sensor_config import SensorConfig
from .output_config import OutputConfig
from .response_config import ResponseConfig
from .logging_config import LoggingConfig
from .station_config import StationConfig
from .channel_config import ChannelConfig
from .constants import CHANNELS, CHECKSUM_MODES, LOG_LEVELS, OBSERVER_SAMPLE_RATES, ONAVI_NATIVE_SAMPLE_RATE_HZ, OUTPUT_TRANSPORTS, SENSOR_AXES, UNDERRUN_POLICIES, VALID_RESOLUTIONS
from .loader import load_config, load_yaml
from .overrides import apply_set_overrides, parse_set_override
from .tcp_address import parse_tcp_address
from .validators import validate
from .bootstrap import bootstrap_config, find_example

__all__ = [
    "Config",
    "ConfigError",
    "AxisMapping",
    "SensorConfig",
    "OutputConfig",
    "ResponseConfig",
    "LoggingConfig",
    "StationConfig",
    "ChannelConfig",
    "CHECKSUM_MODES",
    "CHANNELS",
    "SENSOR_AXES",
    "OBSERVER_SAMPLE_RATES",
    "ONAVI_NATIVE_SAMPLE_RATE_HZ",
    "OUTPUT_TRANSPORTS",
    "VALID_RESOLUTIONS",
    "UNDERRUN_POLICIES",
    "LOG_LEVELS",
    "bootstrap_config",
    "find_example",
    "load_config",
    "load_yaml",
    "parse_set_override",
    "apply_set_overrides",
    "parse_tcp_address",
]
