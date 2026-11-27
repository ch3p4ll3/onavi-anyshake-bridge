"""Paths, rate expectations and test constants."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


SRC = ROOT / "src"


SIM = ROOT / "tools" / "onavi_sim.py"


BRIDGE_ARGS = [sys.executable, "-m", "onavi_anyshake_bridge.cli"]


SAMPLE_RATE = 100


PACKET_INTERVAL = 5.0 / SAMPLE_RATE      # 50 ms per 5-sample packet


RUN_SECONDS = 6.0


RATE_TOLERANCE = 0.12                    # +/-12 % on the packet rate


PASS = "\033[32mPASS\033[0m"


FAIL = "\033[31mFAIL\033[0m"
