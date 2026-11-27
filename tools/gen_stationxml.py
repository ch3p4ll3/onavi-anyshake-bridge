#!/usr/bin/env python3
"""Generate FDSN StationXML (fdsn_station_xml.xml) from the bridge config.

Reads ``station:`` and ``response:`` from the bridge YAML config and writes a
StationXML 1.2 document with Z/E/N channels, their orientations, sample rate
and the same pole-zero acceleration response used by ``gen_pz.py``.

Nothing is invented: if the station metadata or response inputs are missing,
the tool exits non-zero and does not write an output file.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Keep both bootstrap paths: ``src`` for the bridge package (when this file is
# imported by path from the test suite) and ``tools`` for the two *_lib packages.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent / "src"))
sys.path.insert(0, str(_HERE))

from gen_stationxml_lib.constants import NS, SCHEMA_VERSION, SOURCE  # noqa: E402,F401
from gen_stationxml_lib.errors import GenStationXmlError  # noqa: E402,F401
from gen_stationxml_lib.document import build_stationxml  # noqa: E402,F401
from gen_stationxml_lib.cli import (  # noqa: E402,F401
    build_arg_parser, main, resolve_inputs,
)


if __name__ == "__main__":
    sys.exit(main())
