#!/usr/bin/env python3
"""Fake ONAVI-B sensor on a pty, for tests and the end-to-end check.

Creates a pseudo-terminal, symlinks the slave end at ``--path`` and answers
every ``*`` (0x2A) poll byte with one 9-byte ONAVI frame containing a slow
three-axis sine wave.  The bridge is pointed at ``--path`` exactly like a real
``/dev/ttyUSB0``.

Rate limiting: ``--max-rate HZ`` makes the simulator repeat the last sample
instead of producing a fresh one when polled faster than HZ -- this is how the
"sensor cannot sustain sample_rate" startup failure is exercised without
hardware.

Frame layout follows docs/onavi-protocol.md section 3: 2-char prefix, three
big-endian 16/12-bit axes, 1-byte additive checksum.
"""

from __future__ import annotations

import sys

from onavi_sim_lib.cli import main


if __name__ == "__main__":
    sys.exit(main())
