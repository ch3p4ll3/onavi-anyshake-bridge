"""serial.Serial stand-in driven by a responder callback."""

from __future__ import annotations

class FakeSerial:
    """serial.Serial stand-in driven by a responder callback.

    ``responder(poll_byte, fake_serial)`` is called on every ``write`` and may
    push reply bytes with ``fake_serial.feed(bytes)``.
    """

    def __init__(self, responder=None, *, fail_reads_after: int | None = None,
                 **_kwargs) -> None:
        self.responder = responder
        self._rx = bytearray()
        self.is_open = True
        self.timeout = 0.0
        self.writes: list[bytes] = []
        self.closed = False
        self.dtr = False
        self.rts = False
        self._fail_reads_after = fail_reads_after

    def feed(self, data: bytes) -> None:
        self._rx.extend(data)

    def write(self, data: bytes) -> int:
        self.writes.append(bytes(data))
        if self.responder is not None:
            self.responder(bytes(data), self)
        return len(data)

    def read(self, n: int) -> bytes:
        if not self._rx:
            return b""
        chunk = bytes(self._rx[:n])
        del self._rx[:n]
        return chunk

    def reset_input_buffer(self) -> None:
        self._rx.clear()

    def close(self) -> None:
        self.is_open = False
        self.closed = True
