"""AnyShake Explorer v1 packet: checksum, layout (against the spec example),
endianness (confirmed against the Observer source) and stream parsing."""

from __future__ import annotations

import struct

import pytest

from helpers import spec_example_packet_bytes
from onavi_anyshake_bridge.anyshake import (
    CHANNEL_SIZE,
    HEADER,
    INT32_BYTE_ORDER,
    PACKET_SIZE,
    PacketParser,
    build_packet,
    xor_checksum,
)

SPEC_Z = [10, 20, 30, 40, 50]
SPEC_E = [60, 70, 80, 90, 100]
SPEC_N = [110, 120, 130, 140, 150]
# Expected XOR checksums of the spec's own example arrays (computed by hand
# from the C example in the specification; all values < 256 so the high three
# bytes of each little-endian int32 are zero).
SPEC_CHECKSUMS = (26, 20, 142)  # 0x1A, 0x14, 0x8E


def reference_xor(values: list[int]) -> int:
    """Independent re-implementation of the spec's get_checksum() C snippet."""
    checksum = 0
    for value in values:
        for byte in struct.pack("<i", value):
            checksum ^= byte
    return checksum


def test_reference_checksums_match_hand_computed_values():
    assert reference_xor(SPEC_Z) == 26
    assert reference_xor(SPEC_E) == 20
    assert reference_xor(SPEC_N) == 142


def test_spec_example_packet_layout():
    packet = build_packet(SPEC_Z, SPEC_E, SPEC_N)

    # Fixed size, header, padding.
    assert len(packet) == PACKET_SIZE == 66
    assert packet[0:2] == HEADER == b"\xfc\x1b"
    assert packet[65] == 0x00

    # Channels at the byte offsets from the spec table ([2:22], [22:42], [42:62]).
    assert list(struct.unpack("<5i", packet[2:22])) == SPEC_Z
    assert list(struct.unpack("<5i", packet[22:42])) == SPEC_E
    assert list(struct.unpack("<5i", packet[42:62])) == SPEC_N

    # Three independent XOR checksums at [62:65].
    assert tuple(packet[62:65]) == SPEC_CHECKSUMS

    # Byte-for-byte against the reference construction from the spec.
    assert packet == spec_example_packet_bytes()


def test_xor_checksum_is_byte_order_independent_for_spec_example():
    # XOR over the raw channel bytes gives the same value either way for the
    # spec example (high bytes are zero) -- which is exactly why the spec
    # example cannot discriminate endianness; Observer's source settles it.
    assert xor_checksum(packet_channel(SPEC_Z, "<")) == SPEC_CHECKSUMS[0]
    assert xor_checksum(packet_channel(SPEC_Z, ">")) == SPEC_CHECKSUMS[0]


def packet_channel(values: list[int], order: str) -> bytes:
    out = bytearray()
    for value in values:
        out += struct.pack(f"{order}i", value)
    return bytes(out)


def test_int32_wire_order_is_little_endian():
    # The single constant defining the wire order, checked against Observer's
    # binary.LittleEndian reads (proto_v1.go:126-134) and its test helper
    # putInt32Samples (proto_v1_test.go:75-77).
    assert INT32_BYTE_ORDER == "<"

    value = 0x01020304
    packet = build_packet([value, 0, 0, 0, 0], [0] * 5, [0] * 5)
    assert packet[2:6] == bytes((0x04, 0x03, 0x02, 0x01))     # little-endian
    assert packet[2:6] != bytes((0x01, 0x02, 0x03, 0x04))     # not big-endian
    assert packet[62] == xor_checksum(bytes((0x04, 0x03, 0x02, 0x01)))


def test_negative_and_extreme_values_roundtrip():
    values = [-32768, -1, 0, 1, 32767]
    packet = build_packet(values, values, values)
    z, e, n = PacketParser.unpack(packet)
    assert z == e == n == values
    # int32 extremes must be accepted, one beyond must be rejected.
    big = [-(1 << 31), (1 << 31) - 1, 0, 0, 0]
    assert PacketParser.unpack(build_packet(big, big, big))[0] == big
    with pytest.raises(ValueError, match="int32"):
        build_packet([1 << 31, 0, 0, 0, 0], [0] * 5, [0] * 5)


def test_build_packet_rejects_bad_input():
    with pytest.raises(ValueError, match="exactly 5"):
        build_packet([1, 2, 3], [0] * 5, [0] * 5)
    with pytest.raises(TypeError, match="expected int"):
        build_packet(["1", 0, 0, 0, 0], [0] * 5, [0] * 5)  # type: ignore[list-item]
    with pytest.raises(TypeError, match="expected int"):
        build_packet([True, 0, 0, 0, 0], [0] * 5, [0] * 5)  # bool is not an int here


# --------------------------------------------------------------------------- #
# Stream parser (used by the end-to-end check)
# --------------------------------------------------------------------------- #

def test_packet_parser_accepts_clean_stream():
    first = build_packet(SPEC_Z, SPEC_E, SPEC_N)
    second = build_packet([1] * 5, [2] * 5, [3] * 5)
    parser = PacketParser()
    packets = parser.feed(first + second)
    assert len(packets) == 2
    assert parser.packets_ok == 2
    assert parser.resyncs == 0
    assert PacketParser.unpack(packets[0]) == (SPEC_Z, SPEC_E, SPEC_N)


def test_packet_parser_split_feeds():
    packet = build_packet(SPEC_Z, SPEC_E, SPEC_N)
    parser = PacketParser()
    collected = []
    for i in range(0, len(packet), 7):
        collected += parser.feed(packet[i:i + 7])
    assert len(collected) == 1
    assert parser.pending == 0


def test_packet_parser_resyncs_over_leading_garbage():
    packet = build_packet(SPEC_Z, SPEC_E, SPEC_N)
    parser = PacketParser()
    packets = parser.feed(b"\x00\x11\x22\x33" + packet)
    assert len(packets) == 1
    assert parser.garbage_bytes >= 4


def test_packet_parser_rejects_corrupt_checksum_and_finds_next_packet():
    good = build_packet([7] * 5, [8] * 5, [9] * 5)
    bad = bytearray(build_packet(SPEC_Z, SPEC_E, SPEC_N))
    bad[30] ^= 0xFF  # corrupt CHANNEL_E -> checksum[1] no longer matches
    parser = PacketParser()
    packets = parser.feed(bytes(bad) + good)
    assert len(packets) == 1
    assert parser.bad_checksum == 1
    assert PacketParser.unpack(packets[0]) == ([7] * 5, [8] * 5, [9] * 5)


def test_packet_parser_rejects_nonzero_padding():
    bad = bytearray(build_packet(SPEC_Z, SPEC_E, SPEC_N))
    bad[65] = 0x5A
    good = build_packet([1] * 5, [2] * 5, [3] * 5)
    parser = PacketParser()
    packets = parser.feed(bytes(bad) + good)
    assert len(packets) == 1
    assert parser.bad_padding == 1


def test_packet_parser_keeps_trailing_header_fragment():
    packet = build_packet(SPEC_Z, SPEC_E, SPEC_N)
    parser = PacketParser()
    assert parser.feed(packet[:-1]) == []
    assert parser.pending == PACKET_SIZE - 1
    assert len(parser.feed(packet[-1:])) == 1
