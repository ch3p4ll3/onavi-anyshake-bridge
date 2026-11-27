#!/usr/bin/env python3
"""Generate a SAC pole-zero file for the ONAVI-B (flat acceleration response).

Reads the ``response:`` section of the bridge YAML configuration and writes a
SAC pole-zero file suitable for attaching to StationXML, plus a printed summary.

Model (docs/onavi-protocol.md section 5):

* Flat acceleration response: ``ZEROS 0``.
* Anti-alias low-pass modelled as an N-pole Butterworth at ``bandwidth_hz``
  (default order ``lp_order`` / 2)::

      poles_k = 2*pi*fc * exp(j*pi*(2k + N + 1) / (2N)),  k = 0..N-1

* ``A0`` normalizes the DC gain of the analog stage to 1.
* Sensitivity (counts per m/s^2)::

      S = 2**(bits-1) / (range_g * 9.80665)

  (offset-binary counts: full digital span is ``2**bits`` counts over the
  ``2*range_g`` g range -- i.e. ``2**(bits-1)`` counts per g; ``counts_per_ms2``
  bypasses this formula entirely.)
* ``CONSTANT = A0 * S``.

Nothing is invented: if ``range_g``/``counts_per_ms2``/``bandwidth_hz`` (or the
ADC bits) are unknown, the tool prints a clearly-marked TODO summary, exits
non-zero and does **not** write a pole-zero file.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Keep both bootstrap paths: ``src`` for the bridge package (when this file is
# imported by path from the test suite) and ``tools`` for gen_pz_lib.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent / "src"))
sys.path.insert(0, str(_HERE))

from gen_pz_lib.constants import G  # noqa: E402,F401  (public API re-export)
from gen_pz_lib.errors import GenPzError  # noqa: E402,F401
from gen_pz_lib.pole_zero import PoleZero  # noqa: E402,F401
from gen_pz_lib.response import (  # noqa: E402,F401
    build_response, butterworth_poles, normalize_a0, sensitivity_from_range,
)
from gen_pz_lib.formatting import (  # noqa: E402,F401
    format_sac_pz, format_summary, format_todo,
)
from gen_pz_lib.cli import build_arg_parser, main, resolve_inputs  # noqa: E402,F401


if __name__ == "__main__":
    sys.exit(main())
