"""The ``output:`` configuration section."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class OutputConfig:
    port: str
    baudrate: int = 115200
    #: Deprecated alias for ``transport: pty``, kept for old configs/CLI flags.
    create_pty: bool = False
    #: serial | pty | tcp. Defaults to serial (pty when create_pty is true,
    #: tcp when port starts with "tcp://").
    transport: str = "serial"
