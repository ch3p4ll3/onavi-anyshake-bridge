"""AnyShake Explorer Protocol v1 (legacy) 66-byte packets and output sinks."""

from __future__ import annotations

from .constants import CHANNEL_SIZE, HEADER, INT32_BYTE_ORDER, PACKET_SIZE
from .packet import build_packet, xor_checksum
from .packet_parser import PacketParser
from .output_error import OutputError
from .sink_base import _Sink
from .serial_output_sink import SerialOutputSink
from .pty_output_sink import PtyOutputSink
from .tcp_output_sink import TcpOutputSink
from .factory import create_output_sink

__all__ = [
    "CHANNEL_SIZE",
    "HEADER",
    "INT32_BYTE_ORDER",
    "OutputError",
    "PACKET_SIZE",
    "PacketParser",
    "PtyOutputSink",
    "SerialOutputSink",
    "TcpOutputSink",
    "build_packet",
    "create_output_sink",
    "xor_checksum",
]
