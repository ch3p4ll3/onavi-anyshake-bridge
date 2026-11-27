"""Stateless frame conversion and checksum helpers."""

from __future__ import annotations

from typing import Any, Callable, Mapping

from ..config import AxisMapping, ONAVI_NATIVE_SAMPLE_RATE_HZ, SensorConfig
from .constants import FRAME_LEN
from .constants import CHECKSUM_CANDIDATES
from .onavi_error import OnaviError
from .sample import Sample

def to_signed(raw: int, resolution: int) -> int:
    """Convert an offset-binary raw value to a signed count.

    16-bit: ``raw - 32768`` (documented: datasheet conversion formula);
    12-bit analogously ``raw - 2048`` (inference flagged in the docs).
    """
    if resolution not in (12, 16):
        raise OnaviError(f"unsupported resolution {resolution!r} (expected 12 or 16)")
    if resolution == 12 and not 0 <= raw <= 4095:
        raise OnaviError(f"12-bit value out of range: {raw}")
    if resolution == 16 and not 0 <= raw <= 65535:
        raise OnaviError(f"16-bit value out of range: {raw}")
    return raw - (1 << (resolution - 1))


def checksum_ok(frame: bytes, mode: str) -> bool:
    """Validate the trailing checksum byte of a 9-byte frame.

    ``sum8_data``: sum of the six data bytes (what the QCN driver accumulates);
    ``sum8_frame``: sum of everything before the checksum byte; ``none``: skip.
    """
    if len(frame) != FRAME_LEN:
        raise ValueError(f"frame must be {FRAME_LEN} bytes, got {len(frame)}")
    if mode == "none":
        return True
    if mode == "sum8_data":
        return (sum(frame[2:8]) & 0xFF) == frame[8]
    if mode == "sum8_frame":
        return (sum(frame[0:8]) & 0xFF) == frame[8]
    raise ValueError(f"unknown checksum mode {mode!r}")


def matched_checksum_modes(frame: bytes) -> tuple[str, ...]:
    """Return every checksum interpretation that verifies for ``frame``."""
    return tuple(m for m in CHECKSUM_CANDIDATES if checksum_ok(frame, m))


def map_sample(sample: Sample, axis_map: Mapping[str, AxisMapping]) -> tuple[int, int, int]:
    """Return signed (Z, E, N) counts for one signed sensor-axis sample."""
    axes = {"X": sample.x, "Y": sample.y, "Z": sample.z}
    out: list[int] = []
    for channel in ("Z", "E", "N"):
        mapping = axis_map[channel]
        value = axes[mapping.axis]
        if mapping.invert:
            value = -value
        out.append(value)
    return out[0], out[1], out[2]


def parse_axis_map_cli(text: str) -> dict[str, dict[str, Any]]:
    """Parse ``--axis-map 'N=Y,E=X,Z=Z'`` (prefix ``!`` inverts: ``N=!Y``)."""
    result: dict[str, dict[str, Any]] = {}
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"axis map item {item!r} is not CHANNEL=AXIS")
        channel, _, axis = item.partition("=")
        channel, axis = channel.strip().upper(), axis.strip()
        invert = axis.startswith("!")
        if invert:
            axis = axis[1:]
        result[channel] = {"axis": axis.upper(), "invert": invert}
    if not result:
        raise ValueError("axis map is empty")
    return result
