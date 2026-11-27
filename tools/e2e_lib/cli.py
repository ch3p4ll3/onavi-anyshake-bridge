"""End-to-end check entry point."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .constants import PASS
from .constants import FAIL
from .check import Check
from .phases import phase_happy_path
from .phases import phase_rate_failure
from .phases import phase_garbage_resync
from .phases import phase_tcp_output

def main() -> int:
    check = Check()
    with tempfile.TemporaryDirectory(prefix="onavi-e2e-") as tmp_str:
        tmp = Path(tmp_str)
        phase_happy_path(check, tmp)
        phase_rate_failure(check, tmp)
        phase_garbage_resync(check, tmp)
        phase_tcp_output(check, tmp)

    print(f"\n{check.total - check.failures}/{check.total} checks passed")
    if check.failures:
        print(f"{FAIL}: {check.failures} check(s) failed")
        return 1
    print(f"{PASS}: end-to-end verification complete")
    return 0
