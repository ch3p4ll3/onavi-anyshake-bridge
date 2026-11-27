"""Generator for AnyShake Observer metadata templates from the bridge config."""

from .constants import NS, SCHEMA_VERSION, SOURCE, MODULE
from .errors import GenStationXmlError
from .response import add_response
from .document import build_stationxml
from .templates import (
    CHANNEL_PLACEHOLDERS,
    ObserverTemplates,
    build_observer_templates,
    write_observer_templates,
)
from .cli import main, build_arg_parser, resolve_inputs

__all__ = [
    "NS",
    "SCHEMA_VERSION",
    "SOURCE",
    "MODULE",
    "GenStationXmlError",
    "add_response",
    "build_stationxml",
    "CHANNEL_PLACEHOLDERS",
    "ObserverTemplates",
    "build_observer_templates",
    "write_observer_templates",
    "main",
    "build_arg_parser",
    "resolve_inputs",
]
