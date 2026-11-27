"""SAC pole-zero, TODO and summary formatting."""

from __future__ import annotations

from typing import Any, Sequence

from .pole_zero import PoleZero

def format_sac_pz(pz: PoleZero) -> str:
    """SAC pole-zero file text (poles, then zeros, then the constant)."""
    lines = [
        f"    ZEROS   {len(pz.zeros)}",
        f"    POLES   {len(pz.poles)}",
        f"    CONSTANT    {pz.constant:.6E}",
    ]
    for pole in pz.poles:
        lines.append(f"    {pole.real:.6E} {pole.imag:.6E}")
    for zero in pz.zeros:
        lines.append(f"    {zero.real:.6E} {zero.imag:.6E}")
    return "\n".join(lines) + "\n"


def format_todo(*, range_g: float | None, bandwidth_hz: float | None,
                resolution_bits: int | None, counts_per_ms2: float | None,
                missing: Sequence[str]) -> str:
    """Clearly-marked TODO summary -- written instead of a pole-zero file."""
    lines = [
        "TODO: instrument response is INCOMPLETE -- no pole-zero file written.",
        "",
        "Missing (refusing to invent):",
        *[f"  - {item}" for item in missing],
        "",
        "Known so far:",
        f"  response.range_g        = {range_g!r}",
        f"  response.bandwidth_hz   = {bandwidth_hz!r}",
        f"  response.resolution_bits= {resolution_bits!r}",
        f"  response.counts_per_ms2 = {counts_per_ms2!r}",
        "",
        "See config.example.yml for the datasheet provenance of the documented",
        "values and docs/onavi-protocol.md section 5 for the sensor facts.",
    ]
    return "\n".join(lines) + "\n"


def format_summary(pz: PoleZero) -> str:
    """Human summary for pasting into StationXML metadata."""
    lines = [
        "ONAVI-B instrument response (flat acceleration, anti-alias LP model)",
        "=" * 64,
        f"  poles               : {len(pz.poles)} (Butterworth, "
        f"{pz.cutoff_hz:g} Hz, order {pz.order})",
        f"  zeros               : {len(pz.zeros)} (flat)",
        f"  A0 (DC gain = 1)    : {pz.a0:.6E}",
        f"  sensitivity S       : {pz.sensitivity:.6E} counts / (m/s^2)",
        f"                      : {pz.sensitivity_source}",
        f"  CONSTANT (A0 * S)   : {pz.constant:.6E}",
        "",
        "  poles (rad/s):",
    ]
    for i, pole in enumerate(pz.poles):
        lines.append(f"    p{i}: {pole.real:.6E} {pole.imag:+.6E}j")
    if pz.zeros:
        lines.append("  zeros (rad/s):")
        for i, zero in enumerate(pz.zeros):
            lines.append(f"    z{i}: {zero.real:.6E} {zero.imag:+.6E}j")
    lines += [
        "",
        "SAC file content:",
        format_sac_pz(pz).rstrip(),
    ]
    return "\n".join(lines) + "\n"
