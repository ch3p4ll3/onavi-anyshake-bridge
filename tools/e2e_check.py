#!/usr/bin/env python3
"""End-to-end check: fake ONAVI sensor -> bridge -> AnyShake v1 packets.

Phases (all against a pty-backed fake sensor, no hardware needed):

1. **happy path** -- start ``tools/onavi_sim.py`` on a pty, run the bridge with
   ``output.create_pty: true``, open the output pty as a consumer and verify
   that every 66-byte packet parses as a valid protocol-v1 packet (header,
   XOR checksums, zero padding), that the packet rate matches
   ``5000/sample_rate`` ms, and that the axis mapping (X->E, Y->N, Z->Z with
   distinct DC offsets) survived the round trip with the right signs.
2. **rate check** -- restart the sim with ``--max-rate`` far below
   ``sample_rate`` and assert the bridge *refuses to start* (exit code 2)
   instead of silently emitting a slower stream.
3. **garbage resync** -- bad sensor frames do not corrupt the output.
4. **direct TCP** -- ``output.transport: tcp`` streams the same valid packets
   over a TCP socket with no pty, and shuts down cleanly.

SIGTERM during phases 1 and 4 must produce a clean exit.

Run from the project root:  ``.venv/bin/python tools/e2e_check.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from e2e_lib.cli import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
