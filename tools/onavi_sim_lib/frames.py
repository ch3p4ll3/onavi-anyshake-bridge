"""ONAVI frame construction for the simulator."""

from __future__ import annotations

def make_frame(prefix: bytes, x: int, y: int, z: int,
               checksum: str = "sum8_data") -> bytes:
    frame = bytearray(prefix)
    for value in (x, y, z):
        frame += int(value).to_bytes(2, "big")
    if checksum == "sum8_data":
        frame.append(sum(frame[2:8]) & 0xFF)
    elif checksum == "sum8_frame":
        frame.append(sum(frame[0:8]) & 0xFF)
    elif checksum == "none":
        frame.append(0x00)
    else:
        raise ValueError(f"unknown checksum mode {checksum!r}")
    return bytes(frame)
