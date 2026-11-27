"""Output sink factory selected from configuration."""

from __future__ import annotations

from typing import Any

from ..config import OutputConfig
from .sink_base import _Sink
from .serial_output_sink import SerialOutputSink
from .pty_output_sink import PtyOutputSink
from .tcp_output_sink import TcpOutputSink

def create_output_sink(cfg: OutputConfig, *, log: Any) -> _Sink:
    """Instantiate (but do not open) the configured output transport."""
    transport = getattr(cfg, "transport", "pty" if cfg.create_pty else "serial")
    if transport == "tcp":
        return TcpOutputSink(cfg, log=log)
    if transport == "pty" or cfg.create_pty:
        return PtyOutputSink(cfg, log=log)
    return SerialOutputSink(cfg, log=log)
