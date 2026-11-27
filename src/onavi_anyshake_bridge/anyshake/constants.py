"""AnyShake Explorer v1 legacy packet layout constants."""

from __future__ import annotations

HEADER = bytes((0xFC, 0x1B))


PACKET_SIZE = 66


CHANNEL_SIZE = 5


INT32_BYTE_ORDER = "<"


_Z_OFFSET = 2


_E_OFFSET = 22


_N_OFFSET = 42


_CHECKSUM_OFFSET = 62


_PADDING_OFFSET = 65


_INT32_MIN = -(1 << 31)


_INT32_MAX = (1 << 31) - 1


_FMT_INT32 = INT32_BYTE_ORDER + "i"


_FMT5 = INT32_BYTE_ORDER + f"{CHANNEL_SIZE}i"
