"""Validation of raw YAML mappings into frozen config dataclasses."""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any, Mapping, Sequence

from .config import Config
from .config_error import ConfigError
from .axis_mapping import AxisMapping
from .channel_config import ChannelConfig
from .sensor_config import SensorConfig
from .output_config import OutputConfig
from .response_config import ResponseConfig
from .logging_config import LoggingConfig
from .station_config import StationConfig
from .constants import CHANNELS
from .constants import SENSOR_AXES
from .constants import VALID_RESOLUTIONS
from .constants import CHECKSUM_MODES
from .constants import UNDERRUN_POLICIES
from .constants import LOG_LEVELS
from .constants import OUTPUT_TRANSPORTS
from .constants import OBSERVER_SAMPLE_RATES
from .constants import ONAVI_NATIVE_SAMPLE_RATE_HZ
from .tcp_address import parse_tcp_address

def _type_name(value: Any) -> str:
    return type(value).__name__


def _req_bool(key: str, value: Any) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(
            f"{key}: expected a boolean (true/false), got {value!r} ({_type_name(value)})"
        )
    return value


def _req_int(key: str, value: Any, *, minimum: int | None = None,
             maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and float(value).is_integer():
            value = int(value)
        else:
            raise ConfigError(
                f"{key}: expected an integer, got {value!r} ({_type_name(value)})"
            )
    if minimum is not None and value < minimum:
        raise ConfigError(f"{key}: expected a value >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{key}: expected a value <= {maximum}, got {value}")
    return value


def _req_float(key: str, value: Any, *, minimum: float | None = None,
               maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(
            f"{key}: expected a number, got {value!r} ({_type_name(value)})"
        )
    value = float(value)
    if minimum is not None and value < minimum:
        raise ConfigError(f"{key}: expected a value >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{key}: expected a value <= {maximum}, got {value}")
    return value


def _opt_float(key: str, value: Any, *, minimum: float | None = None) -> float | None:
    if value is None:
        return None
    return _req_float(key, value, minimum=minimum)


def _opt_int(key: str, value: Any, *, minimum: int | None = None,
             maximum: int | None = None) -> int | None:
    if value is None:
        return None
    return _req_int(key, value, minimum=minimum, maximum=maximum)


def _req_str(key: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(
            f"{key}: expected a non-empty string, got {value!r} ({_type_name(value)})"
        )
    return value


def _req_choice(key: str, value: Any, allowed: Sequence[Any],
                *, upper: bool = False) -> Any:
    if upper and isinstance(value, str):
        value = value.upper()
    if value not in allowed:
        choices = ", ".join(repr(item) for item in allowed)
        raise ConfigError(f"{key}: {value!r} is not allowed; pick one of: {choices}")
    return value


def _req_code(key: str, value: Any, pattern: str, *, allow_empty: bool = False) -> str:
    if allow_empty and value in (None, ""):
        return ""
    text = _req_str(key, value)
    if not re.fullmatch(pattern, text):
        raise ConfigError(f"{key}: {text!r} does not match FDSN code pattern {pattern}")
    return text


def _opt_datetime(key: str, value: Any) -> str | None:
    if value is None:
        return None
    text = _req_str(key, value)
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ConfigError(
            f"{key}: expected an ISO-8601 date-time (e.g. 2026-01-01T00:00:00Z), "
            f"got {text!r}"
        ) from exc
    if parsed.tzinfo is None:
        raise ConfigError(f"{key}: must include a UTC offset (use ...Z)")
    return text


def _check_port_path(key: str, port: str, *, required: bool) -> None:
    """Check that a device path exists (or may be created)."""
    if not os.path.exists(port):
        if required:
            available = _list_serial_ports()
            hint = f"; available serial ports: {', '.join(available)}" if available else ""
            raise ConfigError(
                f"{key}: {port} does not exist{hint}"
            )
        return
    # Path exists: only a symlink may be (re)placed by create_pty.
    if not required and not os.path.islink(port):
        raise ConfigError(
            f"{key}: {port} already exists and is not a symlink; refusing to "
            "replace it (choose a free path for output.port when output.create_pty is true)"
        )


def _list_serial_ports() -> list[str]:
    try:
        from serial.tools import list_ports
    except Exception:  # pragma: no cover - pyserial always present in practice
        return []
    return [p.device for p in list_ports.comports()]


def _validate_axis_map(raw: Any) -> dict[str, AxisMapping]:
    key = "sensor.axis_map"
    if not isinstance(raw, Mapping):
        raise ConfigError(
            f"{key}: expected a mapping of channel -> {{axis, invert}}, "
            f"got {raw!r} ({_type_name(raw)})"
        )
    unknown = [name for name in raw if name not in CHANNELS]
    if unknown:
        raise ConfigError(
            f"{key}: unknown channel(s) {', '.join(sorted(map(str, unknown)))}; "
            f"channels are {', '.join(CHANNELS)}"
        )
    missing = [name for name in CHANNELS if name not in raw]
    if missing:
        raise ConfigError(
            f"{key}: missing channel(s) {', '.join(missing)}; all of "
            f"{', '.join(CHANNELS)} must be mapped"
        )

    result: dict[str, AxisMapping] = {}
    owner: dict[str, str] = {}
    for channel in CHANNELS:
        entry = raw[channel]
        entry_key = f"{key}.{channel}"
        if not isinstance(entry, Mapping):
            raise ConfigError(
                f"{entry_key}: expected a mapping {{axis, invert}}, "
                f"got {entry!r} ({_type_name(entry)})"
            )
        bad_keys = [k for k in entry if k not in ("axis", "invert")]
        if bad_keys:
            raise ConfigError(
                f"{entry_key}: unknown key(s) {', '.join(sorted(map(str, bad_keys)))}; "
                "expected 'axis' and optional 'invert'"
            )
        if "axis" not in entry:
            raise ConfigError(f"{entry_key}: missing required key 'axis'")
        axis = _req_str(f"{entry_key}.axis", entry["axis"]).upper()
        if axis not in SENSOR_AXES:
            raise ConfigError(
                f"{entry_key}.axis: {axis!r} is not a sensor axis; "
                f"expected one of {', '.join(SENSOR_AXES)}"
            )
        invert = _req_bool(f"{entry_key}.invert", entry.get("invert", False))
        if axis in owner:
            raise ConfigError(
                f"{entry_key}.axis: sensor axis {axis!r} is already mapped to "
                f"channel {owner[axis]!r}; each sensor axis may be used only once"
            )
        owner[axis] = channel
        result[channel] = AxisMapping(axis=axis, invert=invert)
    return result


def _validate_sensor(raw: Any) -> SensorConfig:
    key = "sensor"
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{key}: expected a mapping, got {raw!r} ({_type_name(raw)})")
    unknown = [k for k in raw if k not in
               ("port", "baudrate", "resolution", "checksum", "axis_map",
                "probe_seconds", "startup_timeout", "rate_check", "probe")]
    if unknown:
        raise ConfigError(
            f"{key}: unknown key(s) {', '.join(sorted(map(str, unknown)))}"
        )

    if "port" not in raw:
        raise ConfigError(f"{key}.port: missing (e.g. /dev/ttyUSB0)")
    port = _req_str(f"{key}.port", raw["port"])
    baudrate = _req_int(f"{key}.baudrate", raw.get("baudrate", 115200),
                        minimum=50, maximum=4_000_000)

    resolution = raw.get("resolution", "auto")
    if isinstance(resolution, str) and resolution.lower() == "auto":
        resolution = "auto"
    elif isinstance(resolution, str) and resolution.isdigit():
        # YAML users may write resolution: "16"; accept it like the int form.
        resolution = _req_choice(f"{key}.resolution", int(resolution),
                                 VALID_RESOLUTIONS)
    else:
        resolution = _req_choice(f"{key}.resolution", resolution, VALID_RESOLUTIONS)
        if resolution not in ("auto", 12, 16, 24):
            raise ConfigError(f"{key}.resolution: {resolution!r} is not a known resolution")

    checksum = _req_choice(f"{key}.checksum", raw.get("checksum", "auto"),
                           CHECKSUM_MODES, upper=False)
    axis_map = _validate_axis_map(raw.get("axis_map", {c: {"axis": a} for c, a in
                                  zip(CHANNELS, ("Z", "X", "Y"))}))
    probe_seconds = _req_float(f"{key}.probe_seconds",
                               raw.get("probe_seconds", 2.0), minimum=0.1)
    startup_timeout = _req_float(f"{key}.startup_timeout",
                                 raw.get("startup_timeout", 30.0), minimum=1.0)
    rate_check = _req_bool(f"{key}.rate_check", raw.get("rate_check", True))
    probe = _req_bool(f"{key}.probe", raw.get("probe", True))

    return SensorConfig(
        port=port, baudrate=baudrate, resolution=resolution, checksum=checksum,
        axis_map=axis_map, probe_seconds=probe_seconds,
        startup_timeout=startup_timeout, rate_check=rate_check, probe=probe,
    )


def _validate_output(raw: Any) -> OutputConfig:
    key = "output"
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{key}: expected a mapping, got {raw!r} ({_type_name(raw)})")
    unknown = [k for k in raw if k not in
               ("port", "baudrate", "create_pty", "transport")]
    if unknown:
        raise ConfigError(
            f"{key}: unknown key(s) {', '.join(sorted(map(str, unknown)))}"
        )
    if "port" not in raw:
        raise ConfigError(
            f"{key}.port: missing (e.g. /dev/ttyUSB1, a free path with "
            "transport: pty, or host:port with transport: tcp)"
        )
    port = _req_str(f"{key}.port", raw["port"])
    baudrate = _req_int(f"{key}.baudrate", raw.get("baudrate", 115200),
                        minimum=50, maximum=4_000_000)
    create_pty = _req_bool(f"{key}.create_pty", raw.get("create_pty", False))

    transport = raw.get("transport")
    if transport is None:
        # Backward compatibility: create_pty: true implied the pty sink, and a
        # tcp:// URL is unambiguous enough to select TCP on its own.
        if create_pty:
            transport = "pty"
        elif port.lower().startswith("tcp://"):
            transport = "tcp"
        else:
            transport = "serial"
    else:
        transport = str(transport).lower()
        _req_choice(f"{key}.transport", transport, OUTPUT_TRANSPORTS)

    if transport == "pty":
        create_pty = True
    elif create_pty:
        raise ConfigError(
            f"{key}.create_pty: true conflicts with {key}.transport: {transport}; "
            "use transport: pty instead"
        )

    if transport == "tcp":
        parse_tcp_address(port, key=f"{key}.port")

    return OutputConfig(port=port, baudrate=baudrate, create_pty=create_pty,
                        transport=transport)


def _validate_response(raw: Any) -> tuple[ResponseConfig, list[str]]:
    key = "response"
    warnings: list[str] = []
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{key}: expected a mapping, got {raw!r} ({_type_name(raw)})")
    unknown = [k for k in raw if k not in
               ("range_g", "bandwidth_hz", "lp_order", "resolution_bits",
                "counts_per_ms2", "pz_file")]
    if unknown:
        raise ConfigError(
            f"{key}: unknown key(s) {', '.join(sorted(map(str, unknown)))}"
        )

    range_g = _opt_float(f"{key}.range_g", raw.get("range_g"), minimum=0.0)
    if range_g is not None and range_g <= 0:
        raise ConfigError(f"{key}.range_g: must be > 0, got {range_g}")
    bandwidth_hz = _opt_float(f"{key}.bandwidth_hz", raw.get("bandwidth_hz"), minimum=0.0)
    if bandwidth_hz is not None and bandwidth_hz <= 0:
        raise ConfigError(f"{key}.bandwidth_hz: must be > 0, got {bandwidth_hz}")
    lp_order = _opt_int(f"{key}.lp_order", raw.get("lp_order"), minimum=1, maximum=8)
    resolution_bits = _opt_int(f"{key}.resolution_bits", raw.get("resolution_bits"),
                               minimum=8, maximum=32)
    counts_per_ms2 = _opt_float(f"{key}.counts_per_ms2", raw.get("counts_per_ms2"),
                                minimum=0.0)
    if counts_per_ms2 is not None and counts_per_ms2 <= 0:
        raise ConfigError(f"{key}.counts_per_ms2: must be > 0, got {counts_per_ms2}")
    pz_file = _req_str(f"{key}.pz_file", raw.get("pz_file", "response.pz"))

    if counts_per_ms2 is None and range_g is None:
        warnings.append(
            "response.range_g is not set (TODO): tools/gen_pz.py cannot compute "
            "a sensitivity from it and will not invent one"
        )
    if bandwidth_hz is None:
        warnings.append(
            "response.bandwidth_hz is not set (TODO): tools/gen_pz.py cannot "
            "model the anti-alias filter and will not invent a corner frequency"
        )

    return ResponseConfig(
        range_g=range_g, bandwidth_hz=bandwidth_hz, lp_order=lp_order,
        resolution_bits=resolution_bits, counts_per_ms2=counts_per_ms2,
        pz_file=pz_file,
    ), warnings


def _validate_logging(raw: Any) -> LoggingConfig:
    key = "logging"
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{key}: expected a mapping, got {raw!r} ({_type_name(raw)})")
    unknown = [k for k in raw if k not in ("level", "stats_interval")]
    if unknown:
        raise ConfigError(
            f"{key}: unknown key(s) {', '.join(sorted(map(str, unknown)))}"
        )
    level = _req_choice(f"{key}.level", raw.get("level", "INFO"), LOG_LEVELS, upper=True)
    stats_interval = _req_float(f"{key}.stats_interval",
                                raw.get("stats_interval", 10.0), minimum=1.0)
    return LoggingConfig(level=level, stats_interval=stats_interval)


def _validate_station(raw: Any) -> StationConfig | None:
    """Validate optional FDSN StationXML metadata (no values are inferred)."""
    key = "station"
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{key}: expected a mapping, got {raw!r} ({_type_name(raw)})")

    allowed = {"network", "station", "location", "name", "site", "latitude",
               "longitude", "elevation", "depth", "start_date", "channels"}
    unknown = [k for k in raw if k not in allowed]
    if unknown:
        raise ConfigError(
            f"{key}: unknown key(s) {', '.join(sorted(map(str, unknown)))}"
        )
    required = ("network", "station", "name", "site", "latitude", "longitude",
                "elevation", "depth", "channels")
    missing = [k for k in required if k not in raw]
    if missing:
        raise ConfigError(f"{key}: missing required key(s) {', '.join(missing)}")

    network = _req_code(f"{key}.network", raw["network"], r"[A-Za-z0-9]{1,2}")
    station = _req_code(f"{key}.station", raw["station"], r"[A-Za-z0-9]{1,5}")
    location = _req_code(f"{key}.location", raw.get("location"),
                         r"[A-Za-z0-9]{0,2}", allow_empty=True)
    name = _req_str(f"{key}.name", raw["name"])
    site = _req_str(f"{key}.site", raw["site"])
    latitude = _req_float(f"{key}.latitude", raw["latitude"],
                          minimum=-90.0, maximum=90.0)
    if latitude >= 90.0:
        raise ConfigError(f"{key}.latitude: must be < 90, got {latitude}")
    longitude = _req_float(f"{key}.longitude", raw["longitude"],
                           minimum=-180.0, maximum=180.0)
    elevation = _req_float(f"{key}.elevation", raw["elevation"])
    depth = _req_float(f"{key}.depth", raw["depth"])
    start_date = _opt_datetime(f"{key}.start_date", raw.get("start_date"))

    channels_raw = raw["channels"]
    channels_key = f"{key}.channels"
    if not isinstance(channels_raw, Mapping):
        raise ConfigError(
            f"{channels_key}: expected a mapping of AnyShake channel -> "
            f"{{code, azimuth, dip}}, got {channels_raw!r} ({_type_name(channels_raw)})"
        )
    unknown_channels = [name for name in channels_raw if name not in CHANNELS]
    if unknown_channels:
        raise ConfigError(
            f"{channels_key}: unknown channel(s) "
            f"{', '.join(sorted(map(str, unknown_channels)))}; expected {', '.join(CHANNELS)}"
        )
    missing_channels = [name for name in CHANNELS if name not in channels_raw]
    if missing_channels:
        raise ConfigError(
            f"{channels_key}: missing channel(s) {', '.join(missing_channels)}; "
            f"all of {', '.join(CHANNELS)} must be configured"
        )

    channels: dict[str, ChannelConfig] = {}
    for channel in CHANNELS:
        entry_key = f"{channels_key}.{channel}"
        entry = channels_raw[channel]
        if not isinstance(entry, Mapping):
            raise ConfigError(
                f"{entry_key}: expected a mapping {{code, azimuth, dip}}, "
                f"got {entry!r} ({_type_name(entry)})"
            )
        bad_keys = [k for k in entry if k not in ("code", "azimuth", "dip")]
        if bad_keys:
            raise ConfigError(
                f"{entry_key}: unknown key(s) {', '.join(sorted(map(str, bad_keys)))}"
            )
        for field in ("code", "azimuth", "dip"):
            if field not in entry:
                raise ConfigError(f"{entry_key}: missing required key {field}")
        channels[channel] = ChannelConfig(
            code=_req_code(f"{entry_key}.code", entry["code"], r"[A-Za-z0-9]{3}"),
            azimuth=_req_float(f"{entry_key}.azimuth", entry["azimuth"],
                               minimum=0.0, maximum=360.0),
            dip=_req_float(f"{entry_key}.dip", entry["dip"],
                           minimum=-90.0, maximum=90.0),
        )

    return StationConfig(
        network=network, station=station, location=location, name=name, site=site,
        latitude=latitude, longitude=longitude, elevation=elevation, depth=depth,
        channels=channels, start_date=start_date,
    )


def validate(raw: Mapping[str, Any], *, check_ports: bool = True) -> Config:
    """Validate a raw (already merged) config mapping and build a :class:`Config`."""
    if not isinstance(raw, Mapping):
        raise ConfigError(f"top level: expected a mapping, got {raw!r} "
                          f"({_type_name(raw)})")
    allowed_top = {"sensor", "sample_rate", "output", "on_underrun",
                   "response", "logging", "station"}
    unknown = [k for k in raw if k not in allowed_top]
    if unknown:
        raise ConfigError(
            f"top level: unknown key(s) {', '.join(sorted(map(str, unknown)))}; "
            f"expected {', '.join(sorted(allowed_top))}"
        )
    for required in ("sensor", "sample_rate", "output", "on_underrun"):
        if required not in raw:
            raise ConfigError(f"{required}: missing required key")

    sensor = _validate_sensor(raw["sensor"])
    output = _validate_output(raw["output"])
    response, warnings = _validate_response(raw.get("response"))
    logging_cfg = _validate_logging(raw.get("logging"))
    station = _validate_station(raw.get("station"))

    sample_rate = _req_int("sample_rate", raw["sample_rate"], minimum=1)
    if sample_rate > ONAVI_NATIVE_SAMPLE_RATE_HZ:
        raise ConfigError(
            f"sample_rate: {sample_rate} Hz exceeds the ONAVI-B native sample "
            f"rate of {ONAVI_NATIVE_SAMPLE_RATE_HZ} Hz "
            "(docs/onavi-protocol.md section 5)"
        )
    if sample_rate not in OBSERVER_SAMPLE_RATES:
        warnings.append(
            f"sample_rate: {sample_rate} Hz is not one of the rates AnyShake "
            f"Observer recognizes ({', '.join(map(str, OBSERVER_SAMPLE_RATES))}); "
            "Observer will snap its measured rate to the nearest one"
        )

    on_underrun = _req_choice("on_underrun", raw["on_underrun"], UNDERRUN_POLICIES)

    if check_ports:
        _check_port_path("sensor.port", sensor.port, required=True)
        # A TCP listener creates no device path; a pty may create a symlink at
        # output.port, while a serial device must already exist.
        if output.transport in ("pty", "serial"):
            _check_port_path("output.port", output.port,
                             required=output.transport == "serial")

    return Config(
        sensor=sensor,
        sample_rate=sample_rate,
        output=output,
        on_underrun=on_underrun,
        response=response,
        logging=logging_cfg,
        station=station,
        warnings=tuple(warnings),
    )
