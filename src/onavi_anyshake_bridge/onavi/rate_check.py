"""Startup sample-rate sufficiency check."""

from __future__ import annotations

from ..config import AxisMapping, ONAVI_NATIVE_SAMPLE_RATE_HZ, SensorConfig
from .onavi_error import OnaviError
from .probe_result import ProbeResult

def check_rate(probe: ProbeResult, sample_rate: int, *, strict: bool = True) -> str | None:
    """Verify the sensor can sustain ``sample_rate`` samples/s.

    Returns ``None`` when it can.  With ``strict=True`` (default) raises
    :class:`OnaviError`; otherwise returns the warning message for the caller
    to log.  "Deliverable rate" is the *distinct* sample rate: identical
    data bytes in consecutive frames mean the firmware repeated a sample.
    """
    if probe.distinct_rate >= 0.95 * sample_rate:
        return None
    detail = (
        f"sensor cannot deliver the configured sample rate: measured "
        f"{probe.distinct_rate:.1f} distinct samples/s "
        f"({probe.frame_rate:.1f} frames/s incl. {probe.duplicates} duplicates) "
        f"over {probe.elapsed:.2f}s, need {sample_rate} Hz. The ONAVI-B firmware "
        f"samples at {ONAVI_NATIVE_SAMPLE_RATE_HZ} Hz "
        "(docs/onavi-protocol.md section 5); lower sample_rate, or set "
        "sensor.rate_check: false if you believe this is a measurement artefact"
    )
    if strict:
        raise OnaviError(detail)
    return detail
