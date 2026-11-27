"""Allowed configuration values and their provenance.

Every constant here is either dictated by the AnyShake/ONAVI specifications or
by AnyShake Observer's source; see ``docs/onavi-protocol.md`` for citations.
"""

from __future__ import annotations

#: AnyShake channel names, wire order (Z first).
CHANNELS: tuple[str, ...] = ("Z", "E", "N")
#: Sensor axis names.
SENSOR_AXES: tuple[str, ...] = ("X", "Y", "Z")
#: ``sensor.resolution``: auto-detect or force one of the documented prefixes.
VALID_RESOLUTIONS: tuple[object, ...] = ("auto", 12, 16, 24)
#: ``sensor.checksum``.
CHECKSUM_MODES: tuple[str, ...] = ("auto", "none", "sum8_data", "sum8_frame")
#: ``output.transport``: serial device, local pty, or a TCP listener.
OUTPUT_TRANSPORTS: tuple[str, ...] = ("serial", "pty", "tcp")
#: ``on_underrun``.
UNDERRUN_POLICIES: tuple[str, ...] = ("drop_packet", "repeat_last")
#: ``logging.level``.
LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
#: Sample rates AnyShake Observer's legacy-v1 driver recognizes
#: (observer/internal/hardware/explorer/proto_v1.go fixSampleRate()).
OBSERVER_SAMPLE_RATES: tuple[int, ...] = (
    50, 100, 125, 200, 250, 500, 1000, 1250, 2500, 5000,
)
#: ONAVI-B firmware samples at 200 Hz (docs/onavi-protocol.md section 5).
ONAVI_NATIVE_SAMPLE_RATE_HZ = 200
