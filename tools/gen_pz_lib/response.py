"""Pole-zero / sensitivity computation."""

from __future__ import annotations

import cmath
import math
from typing import Any, Sequence

from .constants import G
from .errors import GenPzError
from .pole_zero import PoleZero

def butterworth_poles(fc_hz: float, order: int) -> tuple[complex, ...]:
    """N-pole Butterworth poles at ``2*pi*fc`` (left half plane, k=0..N-1)."""
    if fc_hz <= 0:
        raise GenPzError(f"cutoff frequency must be > 0 Hz, got {fc_hz}")
    if order < 1:
        raise GenPzError(f"Butterworth order must be >= 1, got {order}")
    scale = 2.0 * math.pi * fc_hz
    poles = []
    for k in range(order):
        angle = math.pi * (2 * k + order + 1) / (2 * order)
        poles.append(scale * cmath.exp(1j * angle))
    return tuple(poles)


def normalize_a0(poles: Sequence[complex], zeros: Sequence[complex]) -> float:
    """A0 such that the analog stage has unity DC gain: H(0) = 1.

    H(s) = A0 * prod(s - z_i) / prod(s - p_k)  =>  A0 = prod(-p_k) / prod(-z_i).
    """
    num = 1.0 + 0j
    for p in poles:
        num *= -p
    den = 1.0 + 0j
    for z in zeros:
        den *= -z
    if den == 0:
        raise GenPzError("DC gain is singular (a zero at s=0 with no pole "
                         "compensation); cannot normalize A0")
    value = num / den
    # The Butterworth construction makes this real up to round-off.
    if abs(value.imag) > 1e-6 * abs(value.real):
        raise GenPzError(f"A0 came out complex ({value}); internal error")
    return float(value.real)


def sensitivity_from_range(range_g: float, bits: int) -> float:
    """counts per m/s^2 from +/-range_g full scale and ``bits`` of ADC."""
    if range_g <= 0:
        raise GenPzError(f"response.range_g must be > 0 g, got {range_g}")
    if bits < 1:
        raise GenPzError(f"resolution must be >= 1 bit, got {bits}")
    counts_per_g = 2 ** (bits - 1)      # offset binary: 2**bits counts / 2*range_g g
    return counts_per_g / (range_g * G)


def build_response(*, range_g: float | None, bandwidth_hz: float | None,
                   lp_order: int | None, resolution_bits: int | None,
                   counts_per_ms2: float | None) -> PoleZero:
    """Build the pole-zero model; raises :class:`GenPzError` on unknown inputs."""
    missing: list[str] = []
    if counts_per_ms2 is None and range_g is None:
        missing.append("response.range_g (or response.counts_per_ms2)")
    if counts_per_ms2 is None and resolution_bits is None:
        missing.append("response.resolution_bits (or an explicit "
                       "sensor.resolution of 12/16)")
    if bandwidth_hz is None:
        missing.append("response.bandwidth_hz")
    if missing:
        raise GenPzError(
            "cannot build a response without inventing values; missing: "
            + ", ".join(missing)
            + " -- set them in the config (see config.example.yml, which "
            "documents the datasheet provenance of range_g=2.5 and "
            "bandwidth_hz=50) or pass them on the command line"
        )

    order = lp_order if lp_order is not None else 2
    assert bandwidth_hz is not None
    poles = butterworth_poles(bandwidth_hz, order)
    zeros: tuple[complex, ...] = ()
    a0 = normalize_a0(poles, zeros)

    if counts_per_ms2 is not None:
        if counts_per_ms2 <= 0:
            raise GenPzError(
                f"response.counts_per_ms2 must be > 0, got {counts_per_ms2}")
        sensitivity = float(counts_per_ms2)
        source = "response.counts_per_ms2 (direct)"
    else:
        assert range_g is not None and resolution_bits is not None
        sensitivity = sensitivity_from_range(range_g, resolution_bits)
        source = (f"2**({resolution_bits}-1) / ({range_g} g * {G} m/s^2/g) "
                  f"= {sensitivity:.6g} counts per m/s^2")

    return PoleZero(
        poles=poles, zeros=zeros, a0=a0, sensitivity=sensitivity,
        constant=a0 * sensitivity, cutoff_hz=bandwidth_hz, order=order,
        sensitivity_source=source,
    )
