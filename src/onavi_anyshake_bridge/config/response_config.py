"""The ``response:`` configuration section (inputs for tools/gen_pz.py)."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class ResponseConfig:
    """Instrument-response inputs for ``tools/gen_pz.py``.

    ``None`` means "unknown / TODO" -- the generator then refuses to invent a
    value, warns, and prints a TODO summary instead of writing a response.
    """

    range_g: float | None = None          # +/- full scale range in g
    bandwidth_hz: float | None = None     # anti-alias low-pass corner (Hz)
    lp_order: int | None = None           # Butterworth order (gen_pz default 2)
    resolution_bits: int | None = None    # ADC bits; falls back to sensor.resolution
    counts_per_ms2: float | None = None   # direct sensitivity, overrides range_g/bits
    pz_file: str = "response.pz"
