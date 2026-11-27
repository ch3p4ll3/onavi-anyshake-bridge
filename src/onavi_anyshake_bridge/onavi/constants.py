"""ONAVI frame constants and checksum conventions."""

from __future__ import annotations

DEFAULT_BAUDRATE = 115200


FRAME_LEN = 9


POLL_BYTE = b"*"


PREFIX_BY_RESOLUTION: dict[int, bytes] = {12: b"**", 16: b"##", 24: b"$$"}


RESOLUTION_BY_PREFIX: dict[bytes, int] = {v: k for k, v in PREFIX_BY_RESOLUTION.items()}


PREFIX_START_BYTES: frozenset[int] = frozenset(prefix[0] for prefix in RESOLUTION_BY_PREFIX)


CHECKSUM_CANDIDATES: tuple[str, ...] = ("sum8_data", "sum8_frame")


_CKSUM_MATCH_KEY = "cksum_match_"
