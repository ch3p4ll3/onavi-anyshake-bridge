#!/usr/bin/env python3
"""Generate AnyShake Observer metadata templates from the bridge config.

Reads ``station:`` and ``response:`` from the bridge YAML config and writes the
three files Observer loads from ``hardware.model``: a StationXML 1.2 template
with Z/E/N channel placeholders, a minimal SeisComP template, and an empty
attributes file. The response and channel orientations come from the bridge
config; identity/location fields become Observer template placeholders.

Use ``--format stationxml`` to write a plain FDSN StationXML document instead.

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

from gen_stationxml_lib.constants import (  # noqa: E402,F401
    NS, SCHEMA_VERSION, SOURCE, SENSOR_DESCRIPTION,
)
from gen_stationxml_lib.errors import GenStationXmlError  # noqa: E402,F401
from gen_stationxml_lib.document import build_stationxml  # noqa: E402,F401
from gen_stationxml_lib.templates import (  # noqa: E402,F401
    ObserverTemplates, build_observer_templates, write_observer_templates,
)
from gen_stationxml_lib.cli import (  # noqa: E402,F401
    build_arg_parser, main, resolve_inputs,
)


if __name__ == "__main__":
    sys.exit(main())
