"""pyserial-backed output sink."""

from __future__ import annotations

import termios
from typing import Any, Callable, Sequence

import serial

from ..config import OutputConfig
from .output_error import OutputError
from .sink_base import _Sink

class SerialOutputSink(_Sink):
    """pyserial-backed output (a real second USB serial adapter)."""

    def __init__(self, cfg: OutputConfig, *, log: Any) -> None:
        self.cfg = cfg
        self.log = log
        self.description = f"{cfg.port} @ {cfg.baudrate} baud"
        self._ser: serial.Serial | None = None

    def open(self) -> None:
        if self._ser is not None:
            return
        cfg = self.cfg
        try:
            ser = serial.Serial(
                port=cfg.port,
                baudrate=cfg.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
                timeout=1.0,
                write_timeout=1.0,
            )
        except (termios.error, serial.SerialException, OSError, ValueError) as exc:
            raise OutputError(f"cannot open output port {cfg.port}: {exc}") from exc
        try:
            ser.dtr = True
            ser.rts = True
        except (termios.error, OSError) as exc:
            # Ptys do not implement modem-line ioctls; never fatal.
            self.log.debug("could not set DTR/RTS on %s (%s); continuing",
                           cfg.port, exc)
        try:
            ser.reset_input_buffer()
        except (termios.error, OSError, serial.SerialException) as exc:
            self.log.debug("could not flush input on %s (%s); continuing",
                           cfg.port, exc)
        self._ser = ser
        self.log.info("output port %s opened at %d baud", cfg.port, cfg.baudrate)

    def write(self, data: bytes) -> None:
        ser = self._ser
        if ser is None:
            raise OutputError("output port is not open")
        try:
            written = ser.write(data)
        except (serial.SerialTimeoutException, serial.SerialException, OSError) as exc:
            raise OutputError(f"write to {self.cfg.port} failed: {exc}") from exc
        if written != len(data):
            raise OutputError(
                f"short write to {self.cfg.port}: {written}/{len(data)} bytes"
            )

    def close(self) -> None:
        ser, self._ser = self._ser, None
        if ser is not None:
            try:
                ser.close()
            except Exception:  # noqa: BLE001
                pass
