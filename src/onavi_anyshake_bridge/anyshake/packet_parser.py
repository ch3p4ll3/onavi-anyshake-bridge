"""Validation/decode of 66-byte v1 packets."""

from __future__ import annotations

import struct

from .constants import HEADER
from .constants import PACKET_SIZE
from .constants import _Z_OFFSET
from .constants import _E_OFFSET
from .constants import _N_OFFSET
from .constants import _CHECKSUM_OFFSET
from .constants import _PADDING_OFFSET
from .constants import _FMT5
from .packet import xor_checksum

class PacketParser:
    """Incremental parser for an AnyShake v1 byte stream (tests / e2e tooling).

    Resyncs on the ``FC 1B`` header, verifies the three XOR checksums and the
    zero padding, and counts everything it rejects.
    """

    def __init__(self) -> None:
        self._buf = bytearray()
        self.packets_ok = 0
        self.bad_checksum = 0
        self.bad_padding = 0
        self.resyncs = 0
        self.garbage_bytes = 0

    @property
    def pending(self) -> int:
        return len(self._buf)

    def feed(self, data: bytes) -> list[bytes]:
        packets: list[bytes] = []
        if not data:
            return packets
        self._buf.extend(data)
        while True:
            index = self._buf.find(HEADER)
            if index < 0:
                # Keep a trailing 0xFC: it may be the first half of a header.
                keep = 1 if self._buf and self._buf[-1] == HEADER[0] else 0
                garbage = len(self._buf) - keep
                if garbage:
                    del self._buf[:garbage]
                    self.garbage_bytes += garbage
                break
            if index:
                del self._buf[:index]
                self.garbage_bytes += index
                self.resyncs += 1
            if len(self._buf) < PACKET_SIZE:
                break
            packet = bytes(self._buf[:PACKET_SIZE])
            if (xor_checksum(packet[_Z_OFFSET:_E_OFFSET]) != packet[_CHECKSUM_OFFSET]
                    or xor_checksum(packet[_E_OFFSET:_N_OFFSET]) != packet[_CHECKSUM_OFFSET + 1]
                    or xor_checksum(packet[_N_OFFSET:_CHECKSUM_OFFSET]) != packet[_CHECKSUM_OFFSET + 2]):
                # Not a packet after all (header bytes inside data): resync by
                # advancing one byte and scanning again.
                del self._buf[:1]
                self.bad_checksum += 1
                self.resyncs += 1
                continue
            if packet[_PADDING_OFFSET] != 0:
                del self._buf[:1]
                self.bad_padding += 1
                self.resyncs += 1
                continue
            del self._buf[:PACKET_SIZE]
            self.packets_ok += 1
            packets.append(packet)
        return packets

    @staticmethod
    def unpack(packet: bytes) -> tuple[list[int], list[int], list[int]]:
        """Return (z, e, n) sample lists from one verified packet."""
        if len(packet) != PACKET_SIZE:
            raise ValueError(f"packet must be {PACKET_SIZE} bytes, got {len(packet)}")
        return (
            list(struct.unpack_from(_FMT5, packet, _Z_OFFSET)),
            list(struct.unpack_from(_FMT5, packet, _E_OFFSET)),
            list(struct.unpack_from(_FMT5, packet, _N_OFFSET)),
        )
