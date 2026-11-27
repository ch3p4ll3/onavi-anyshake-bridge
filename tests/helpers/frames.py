"""Frame and packet byte fixtures shared across tests."""

from __future__ import annotations

def make_frame(prefix: bytes = b"##", *, x: int = 32768, y: int = 32768,
               z: int = 32768, mode: str = "sum8_data",
               corrupt: bool = False) -> bytes:
    """Build a 9-byte ONAVI frame; ``mode`` picks the checksum convention."""
    if len(prefix) != 2 or prefix[0] != prefix[1]:
        raise ValueError("prefix must be two identical bytes (**, ##, $$)")
    frame = bytearray(prefix)
    for value in (x, y, z):
        if not 0 <= value <= 0xFFFF:
            raise ValueError(f"axis value out of range: {value}")
        frame += value.to_bytes(2, "big")
    if mode == "sum8_data":
        frame.append(sum(frame[2:8]) & 0xFF)
    elif mode == "sum8_frame":
        frame.append(sum(frame[0:8]) & 0xFF)
    else:
        raise ValueError(f"unknown checksum mode {mode!r}")
    if corrupt:
        frame[8] ^= 0xFF
    return bytes(frame)


def spec_example_packet_bytes() -> bytes:
    """The spec's own example arrays as a reference packet (little-endian)."""
    z = [10, 20, 30, 40, 50]
    e = [60, 70, 80, 90, 100]
    n = [110, 120, 130, 140, 150]
    out = bytearray(b"\xfc\x1b")
    for values in (z, e, n):
        for value in values:
            out += value.to_bytes(4, "little", signed=True)
    out += bytes((26, 20, 142))     # XOR of each channel's bytes (spec C example)
    out.append(0x00)
    return bytes(out)
