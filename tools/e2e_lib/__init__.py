"""Implementation of ``tools/e2e_check.py`` (one class per module)."""

from __future__ import annotations

from .constants import BRIDGE_ARGS, FAIL, PACKET_INTERVAL, PASS, RATE_TOLERANCE, ROOT, RUN_SECONDS, SAMPLE_RATE, SIM, SRC
from .check import Check
from .helpers import collect_packets, start_bridge, start_sim, wait_for_symlink, write_config
from .phases import phase_garbage_resync, phase_happy_path, phase_rate_failure

