"""Packet construction and XOR checksum helpers."""

from __future__ import annotations

import struct
from typing import Any, Callable, Sequence

from .constants import HEADER
from .constants import PACKET_SIZE
from .constants import CHANNEL_SIZE
from .constants import _Z_OFFSET
from .constants import _E_OFFSET
from .constants import _N_OFFSET
from .constants import _CHECKSUM_OFFSET
from .constants import _PADDING_OFFSET
from .constants import _INT32_MIN
from .constants import _INT32_MAX
from .constants import _FMT_INT32

def xor_checksum(data: bytes | bytearray | memoryview) -> int:
    """XOR-fold a channel's bytes to one checksum byte (spec C example)."""
    acc = 0
    for byte in data:
        acc ^= byte
    return acc


def _pack_channel(values: Sequence[int], name: str) -> bytes:
    if len(values) != CHANNEL_SIZE:
        raise ValueError(
            f"channel {name}: expected exactly {CHANNEL_SIZE} samples, "
            f"got {len(values)}"
        )
    out = bytearray(CHANNEL_SIZE * 4)
    for i, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"channel {name}[{i}]: expected int, got {value!r}")
        if not _INT32_MIN <= value <= _INT32_MAX:
            raise ValueError(
                f"channel {name}[{i}]: {value} does not fit in int32"
            )
        struct.pack_into(_FMT_INT32, out, i * 4, value)
    return bytes(out)


def build_packet(z: Sequence[int], e: Sequence[int], n: Sequence[int]) -> bytes:
    """Build one 66-byte protocol v1 data packet from 5 samples per channel."""
    buf = bytearray(PACKET_SIZE)
    buf[0:2] = HEADER
    buf[_Z_OFFSET:_E_OFFSET] = _pack_channel(z, "Z")
    buf[_E_OFFSET:_N_OFFSET] = _pack_channel(e, "E")
    buf[_N_OFFSET:_CHECKSUM_OFFSET] = _pack_channel(n, "N")
    buf[_CHECKSUM_OFFSET] = xor_checksum(buf[_Z_OFFSET:_E_OFFSET])
    buf[_CHECKSUM_OFFSET + 1] = xor_checksum(buf[_E_OFFSET:_N_OFFSET])
    buf[_CHECKSUM_OFFSET + 2] = xor_checksum(buf[_N_OFFSET:_CHECKSUM_OFFSET])
    buf[_PADDING_OFFSET] = 0x00
    return bytes(buf)
