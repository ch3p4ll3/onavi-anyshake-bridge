"""Generator for FDSN StationXML from the bridge configuration."""

from .constants import NS, SCHEMA_VERSION, SOURCE, MODULE
from .errors import GenStationXmlError
from .response import add_response
from .document import build_stationxml
from .cli import main, build_arg_parser, resolve_inputs

__all__ = [
    "NS",
    "SCHEMA_VERSION",
    "SOURCE",
    "MODULE",
    "GenStationXmlError",
    "add_response",
    "build_stationxml",
    "main",
    "build_arg_parser",
    "resolve_inputs",
]
