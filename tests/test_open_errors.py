"""Port-open failures must surface as PollError/OutputError, not AttributeError.

Regression test for an ``except`` clause that was originally attached to the
``reset_input_buffer()`` call instead of the port-open call: a missing sensor
or output port escaped as ``AttributeError: 'NoneType' ...``.
"""

from __future__ import annotations

import logging

import pytest
import serial

from onavi_anyshake_bridge.anyshake import OutputError, SerialOutputSink
from onavi_anyshake_bridge.config import OutputConfig, SensorConfig
from onavi_anyshake_bridge.onavi import Counters, PollError, SensorReader


def test_sensor_open_failure_raises_poll_error():
    cfg = SensorConfig(port="/dev/does-not-exist")

    def factory(**kwargs):
        raise serial.SerialException("port missing")

    reader = SensorReader(cfg, sample_rate=100, stats=Counters(),
                          log=logging.getLogger("test.open"),
                          serial_factory=factory, on_samples=None)
    with pytest.raises(PollError, match="cannot open sensor port"):
        reader.open()


def test_output_open_failure_raises_output_error(monkeypatch):
    cfg = OutputConfig(port="/dev/does-not-exist")

    def boom(**kwargs):
        raise serial.SerialException("port missing")

    monkeypatch.setattr(
        "onavi_anyshake_bridge.anyshake.serial_output_sink.serial.Serial", boom
    )
    sink = SerialOutputSink(cfg, log=logging.getLogger("test.open"))
    with pytest.raises(OutputError, match="cannot open output port"):
        sink.open()
