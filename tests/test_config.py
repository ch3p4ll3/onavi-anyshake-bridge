"""Configuration validation, YAML loading and CLI override merging."""

from __future__ import annotations

import pytest

from onavi_anyshake_bridge.config import (
    CHECKSUM_MODES,
    ConfigError,
    LOG_LEVELS,
    UNDERRUN_POLICIES,
    apply_set_overrides,
    load_config,
    parse_set_override,
    validate,
)


def minimal_config(**top_level):
    """A minimal valid raw config; ``top_level`` overrides top-level keys."""
    raw = {
        "sensor": {"port": "/dev/ttyUSB0"},
        "sample_rate": 100,
        "output": {"port": "/dev/ttyUSB1"},
        "on_underrun": "drop_packet",
    }
    raw.update(top_level)
    return raw


def valid(**sensor_overrides):
    sensor = {"port": "/dev/ttyUSB0"}
    sensor.update(sensor_overrides)
    return {
        "sensor": sensor,
        "sample_rate": 100,
        "output": {"port": "/dev/ttyUSB1"},
        "on_underrun": "drop_packet",
    }


# --------------------------------------------------------------------------- #
# Happy path
# --------------------------------------------------------------------------- #

def test_minimal_config_uses_defaults():
    cfg = validate(minimal_config(), check_ports=False)
    assert cfg.sensor.port == "/dev/ttyUSB0"
    assert cfg.sensor.baudrate == 115200
    assert cfg.sensor.resolution == "auto"
    assert cfg.sensor.checksum == "auto"
    assert cfg.output.baudrate == 115200
    assert cfg.output.create_pty is False
    assert cfg.on_underrun == "drop_packet"
    assert cfg.logging.level == "INFO"
    assert cfg.logging.stats_interval == 10.0
    assert cfg.response.pz_file == "response.pz"
    # default axis map: Z->Z, E->X, N->Y
    assert cfg.sensor.axis_map["Z"].axis == "Z"
    assert cfg.sensor.axis_map["E"].axis == "X"
    assert cfg.sensor.axis_map["N"].axis == "Y"
    assert all(not m.invert for m in cfg.sensor.axis_map.values())


def test_allowed_values_are_enforced_for_every_enum_key():
    for value in CHECKSUM_MODES:
        cfg = validate(valid(checksum=value), check_ports=False)
        assert cfg.sensor.checksum == value
    for value in UNDERRUN_POLICIES:
        cfg = validate(minimal_config(on_underrun=value), check_ports=False)
        assert cfg.on_underrun == value
    for value in LOG_LEVELS:
        cfg = validate(valid(), check_ports=False)
        assert cfg.logging.level == "INFO"
        cfg = validate({"sensor": {"port": "/d"}, "sample_rate": 100,
                        "output": {"port": "/d"}, "on_underrun": "drop_packet",
                        "logging": {"level": value}}, check_ports=False)
        assert cfg.logging.level == value

    with pytest.raises(ConfigError, match="on_underrun"):
        validate(minimal_config(on_underrun="repeat"), check_ports=False)
    with pytest.raises(ConfigError, match="sensor.checksum"):
        validate(valid(checksum="crc32"), check_ports=False)
    with pytest.raises(ConfigError, match="logging.level"):
        validate({"sensor": {"port": "/d"}, "sample_rate": 100,
                  "output": {"port": "/d"}, "on_underrun": "drop_packet",
                  "logging": {"level": "LOUD"}}, check_ports=False)


def test_full_example_config_validates():
    """config.example.yml must stay valid -- it is the documented schema."""
    import pathlib
    import yaml
    example = pathlib.Path(__file__).resolve().parent.parent / "config.example.yml"
    raw = yaml.safe_load(example.read_text(encoding="utf-8"))
    cfg = validate(raw, check_ports=False)
    assert cfg.sample_rate == 100
    assert cfg.sensor.checksum == "auto"
    assert cfg.output.create_pty is False
    assert cfg.response.range_g == 2.5
    assert cfg.response.bandwidth_hz == 50
    # The documented response parameters have provenance -> no TODO warnings
    # about range_g / bandwidth_hz may be emitted for the example file.
    assert not any("response.range_g" in w for w in cfg.warnings)
    assert not any("response.bandwidth_hz" in w for w in cfg.warnings)
    assert cfg.station is not None
    assert cfg.station.network == "XX"
    assert cfg.station.channels["Z"].dip == -90.0


def station_raw(**overrides):
    raw = {
        "network": "XX",
        "station": "TEST",
        "location": "00",
        "name": "Test station",
        "site": "Test site",
        "latitude": 40.0,
        "longitude": -73.0,
        "elevation": 100.0,
        "depth": 0.0,
        "start_date": "2026-01-01T00:00:00Z",
        "channels": {
            "Z": {"code": "HHZ", "azimuth": 0.0, "dip": -90.0},
            "E": {"code": "HHE", "azimuth": 90.0, "dip": 0.0},
            "N": {"code": "HHN", "azimuth": 0.0, "dip": 0.0},
        },
    }
    raw.update(overrides)
    return raw


def test_station_metadata_is_optional_but_fully_validated_when_present():
    assert validate(minimal_config(), check_ports=False).station is None
    cfg = validate(minimal_config(station=station_raw()), check_ports=False)
    assert cfg.station is not None
    assert cfg.station.location == "00"
    assert cfg.station.start_date == "2026-01-01T00:00:00Z"
    assert cfg.station.channels["E"].azimuth == 90.0


def test_station_metadata_rejects_invented_or_invalid_values():
    with pytest.raises(ConfigError, match="station: missing required key"):
        validate(minimal_config(station={"network": "XX"}), check_ports=False)
    with pytest.raises(ConfigError, match="station.network"):
        validate(minimal_config(station=station_raw(network="TOO-LONG")),
                 check_ports=False)
    with pytest.raises(ConfigError, match="station.latitude"):
        validate(minimal_config(station=station_raw(latitude=91)), check_ports=False)
    with pytest.raises(ConfigError, match="station.start_date"):
        validate(minimal_config(station=station_raw(start_date="2026-01-01")),
                 check_ports=False)
    channels = station_raw()["channels"]
    del channels["N"]
    with pytest.raises(ConfigError, match="station.channels: missing channel"):
        validate(minimal_config(station=station_raw(channels=channels)),
                 check_ports=False)
    channels = station_raw()["channels"]
    channels["E"]["dip"] = 100.0
    with pytest.raises(ConfigError, match="station.channels.E.dip"):
        validate(minimal_config(station=station_raw(channels=channels)),
                 check_ports=False)


# --------------------------------------------------------------------------- #
# Type / value errors name the key
# --------------------------------------------------------------------------- #

def test_missing_required_keys():
    with pytest.raises(ConfigError, match="sample_rate"):
        validate({"sensor": {"port": "/d"}, "output": {"port": "/d"},
                  "on_underrun": "drop_packet"}, check_ports=False)
    with pytest.raises(ConfigError, match="sensor.port"):
        validate({"sensor": {}, "sample_rate": 100,
                  "output": {"port": "/d"}, "on_underrun": "drop_packet"},
                 check_ports=False)
    with pytest.raises(ConfigError, match="output.port"):
        validate({"sensor": {"port": "/d"}, "sample_rate": 100,
                  "output": {}, "on_underrun": "drop_packet"}, check_ports=False)


def test_wrong_types_name_the_key_and_value():
    with pytest.raises(ConfigError, match=r"sample_rate: expected an integer"):
        validate(minimal_config(sample_rate="fast"), check_ports=False)
    with pytest.raises(ConfigError, match=r"sensor.baudrate: expected an integer"):
        validate(valid(baudrate="fast"), check_ports=False)
    with pytest.raises(ConfigError, match=r"sensor.rate_check: expected a boolean"):
        validate(valid(rate_check="yes"), check_ports=False)
    with pytest.raises(ConfigError, match=r"output.create_pty: expected a boolean"):
        validate({"sensor": {"port": "/d"}, "sample_rate": 100,
                  "output": {"port": "/d", "create_pty": "true"},
                  "on_underrun": "drop_packet"}, check_ports=False)
    with pytest.raises(ConfigError, match="top level: expected a mapping"):
        validate([1, 2, 3], check_ports=False)  # type: ignore[arg-type]


def test_sample_rate_bounds():
    with pytest.raises(ConfigError, match="exceeds the ONAVI-B native"):
        validate(minimal_config(sample_rate=400), check_ports=False)
    with pytest.raises(ConfigError, match=">= 1"):
        validate(minimal_config(sample_rate=0), check_ports=False)
    cfg = validate(minimal_config(sample_rate=200), check_ports=False)
    assert cfg.sample_rate == 200


def test_unknown_keys_are_rejected_everywhere():
    with pytest.raises(ConfigError, match="top level: unknown key"):
        validate({**minimal_config(), "speed": 1}, check_ports=False)
    with pytest.raises(ConfigError, match="sensor: unknown key"):
        validate(valid(port="/dev/ttyUSB0", speed=1), check_ports=False)
    with pytest.raises(ConfigError, match="output: unknown key"):
        validate({"sensor": {"port": "/d"}, "sample_rate": 100,
                  "output": {"port": "/d", "parity": "none"},
                  "on_underrun": "drop_packet"}, check_ports=False)


def test_resolution_values():
    for value in ("auto", 12, 16):
        cfg = validate(valid(resolution=value), check_ports=False)
        assert cfg.sensor.resolution == value
    cfg = validate(valid(resolution="16"), check_ports=False)
    assert cfg.sensor.resolution == 16          # YAML strings coerced
    with pytest.raises(ConfigError, match="sensor.resolution"):
        validate(valid(resolution=8), check_ports=False)
    # 24 parses as a value (it is refused at *runtime* with a datasheet-cited
    # error, not silently accepted as something else).
    assert validate(valid(resolution=24), check_ports=False).sensor.resolution == 24


# --------------------------------------------------------------------------- #
# Axis map
# --------------------------------------------------------------------------- #

def test_axis_map_validation():
    cfg = validate(valid(axis_map={
        "Z": {"axis": "x", "invert": True},
        "E": {"axis": "y"},
        "N": {"axis": "z", "invert": False},
    }), check_ports=False)
    assert cfg.sensor.axis_map["Z"].axis == "X"     # case-insensitive
    assert cfg.sensor.axis_map["Z"].invert is True
    assert cfg.sensor.axis_map["E"].invert is False

    with pytest.raises(ConfigError, match="missing channel"):
        validate(valid(axis_map={"Z": {"axis": "Z"}}), check_ports=False)
    with pytest.raises(ConfigError, match="unknown channel"):
        validate(valid(axis_map={
            "Z": {"axis": "Z"}, "E": {"axis": "X"}, "N": {"axis": "Y"},
            "Q": {"axis": "X"},
        }), check_ports=False)
    with pytest.raises(ConfigError, match="already mapped"):
        validate(valid(axis_map={
            "Z": {"axis": "X"}, "E": {"axis": "X"}, "N": {"axis": "Y"},
        }), check_ports=False)
    with pytest.raises(ConfigError, match="sensor axis"):
        validate(valid(axis_map={
            "Z": {"axis": "W"}, "E": {"axis": "X"}, "N": {"axis": "Y"},
        }), check_ports=False)
    with pytest.raises(ConfigError, match="missing required key 'axis'"):
        validate(valid(axis_map={
            "Z": {"invert": False}, "E": {"axis": "X"}, "N": {"axis": "Y"},
        }), check_ports=False)
    with pytest.raises(ConfigError, match="unknown key"):
        validate(valid(axis_map={
            "Z": {"axis": "Z", "flip": True}, "E": {"axis": "X"},
            "N": {"axis": "Y"},
        }), check_ports=False)


# --------------------------------------------------------------------------- #
# Port existence
# --------------------------------------------------------------------------- #

def test_port_existence_checks(tmp_path):
    sensor = tmp_path / "ttyS0"
    sensor.write_text("")
    out = tmp_path / "out"
    out.write_text("")

    # sensor.port must exist.
    with pytest.raises(ConfigError, match=r"sensor.port: .* does not exist"):
        validate({"sensor": {"port": str(tmp_path / "nope")},
                  "sample_rate": 100, "output": {"port": str(out)},
                  "on_underrun": "drop_packet"})

    # output.port must exist too when create_pty is false.
    with pytest.raises(ConfigError, match=r"output.port: .* does not exist"):
        validate({"sensor": {"port": str(sensor)}, "sample_rate": 100,
                  "output": {"port": str(tmp_path / "nope")},
                  "on_underrun": "drop_packet"})

    # ... but create_pty: true may use a *free* path.
    cfg = validate({"sensor": {"port": str(sensor)}, "sample_rate": 100,
                    "output": {"port": str(tmp_path / "pty-out"),
                               "create_pty": True},
                    "on_underrun": "drop_packet"})
    assert cfg.output.create_pty is True

    # create_pty must not clobber a real file.
    with pytest.raises(ConfigError, match="not a symlink"):
        validate({"sensor": {"port": str(sensor)}, "sample_rate": 100,
                  "output": {"port": str(out), "create_pty": True},
                  "on_underrun": "drop_packet"})


def test_check_ports_can_be_disabled(tmp_path):
    cfg = validate(minimal_config(), check_ports=False)
    assert cfg.sensor.port == "/dev/ttyUSB0"


# --------------------------------------------------------------------------- #
# Warnings (non-fatal)
# --------------------------------------------------------------------------- #

def test_unrecognized_sample_rate_warns_but_passes():
    cfg = validate(minimal_config(sample_rate=97), check_ports=False)
    assert any("97 Hz is not one of the rates" in w for w in cfg.warnings)


def test_unknown_response_parameters_warn_as_todo():
    cfg = validate(minimal_config(response={"range_g": None,
                                            "bandwidth_hz": None}),
                   check_ports=False)
    assert cfg.response.range_g is None
    assert any("response.range_g" in w and "TODO" in w for w in cfg.warnings)
    assert any("response.bandwidth_hz" in w and "TODO" in w for w in cfg.warnings)


def test_bad_response_values():
    with pytest.raises(ConfigError, match=r"response.range_g: must be > 0"):
        validate(minimal_config(response={"range_g": 0}), check_ports=False)
    with pytest.raises(ConfigError, match=r"response.bandwidth_hz"):
        validate(minimal_config(response={"bandwidth_hz": -5}), check_ports=False)
    with pytest.raises(ConfigError, match=r"response.lp_order"):
        validate(minimal_config(response={"lp_order": 99}), check_ports=False)
    with pytest.raises(ConfigError, match="response: unknown key"):
        validate(minimal_config(response={"q": 1}), check_ports=False)


# --------------------------------------------------------------------------- #
# --set overrides
# --------------------------------------------------------------------------- #

def test_parse_set_override_reads_yaml_values():
    assert parse_set_override("sample_rate=200") == ("sample_rate", 200)
    assert parse_set_override("sensor.baudrate=9600") == ("sensor.baudrate", 9600)
    assert parse_set_override("sensor.rate_check=false") == ("sensor.rate_check",
                                                            False)
    assert parse_set_override("output.port=/dev/pts/x") == ("output.port",
                                                           "/dev/pts/x")
    assert parse_set_override("on_underrun=repeat_last") == (
        "on_underrun", "repeat_last")
    with pytest.raises(ConfigError, match="key.path=value"):
        parse_set_override("no-equals-sign")
    with pytest.raises(ConfigError, match="empty config path"):
        parse_set_override("=5")


def test_apply_set_overrides_deep_merges():
    raw = minimal_config()
    merged = apply_set_overrides(raw, [
        ("sensor.baudrate", 9600),
        ("sensor.axis_map.N.invert", True),
        ("logging.level", "DEBUG"),
    ])
    assert merged["sensor"]["baudrate"] == 9600
    assert merged["sensor"]["axis_map"]["N"]["invert"] is True
    assert merged["logging"]["level"] == "DEBUG"
    assert merged["sensor"]["port"] == "/dev/ttyUSB0"   # untouched
    assert "baudrate" not in raw["sensor"]              # original untouched

    with pytest.raises(ConfigError, match="not a mapping"):
        apply_set_overrides({"sensor": "oops"}, [("sensor.port", "/x")])


def test_overrides_flow_through_validate():
    raw = minimal_config()
    merged = apply_set_overrides(raw, [("sample_rate", 50),
                                       ("on_underrun", "repeat_last")])
    cfg = validate(merged, check_ports=False)
    assert cfg.sample_rate == 50
    assert cfg.on_underrun == "repeat_last"


# --------------------------------------------------------------------------- #
# YAML loading
# --------------------------------------------------------------------------- #

def test_load_config_missing_file():
    with pytest.raises(ConfigError, match="config file not found"):
        load_config("/nonexistent/config.yml", check_ports=False)


def test_load_config_from_file(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text(
        "sensor:\n"
        "  port: /dev/ttyUSB0\n"
        "sample_rate: 50\n"
        "output:\n"
        "  port: /dev/ttyUSB1\n"
        "on_underrun: repeat_last\n",
        encoding="utf-8",
    )
    cfg = load_config(path, check_ports=False)
    assert cfg.sample_rate == 50
    assert cfg.on_underrun == "repeat_last"

    cfg = load_config(path, overrides=[("sample_rate", 100)],
                      check_ports=False)
    assert cfg.sample_rate == 100                # override wins


def test_load_config_rejects_bad_yaml(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("sensor: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config(path, check_ports=False)

    path.write_text("", encoding="utf-8")
    with pytest.raises(ConfigError, match="empty"):
        load_config(path, check_ports=False)

    path.write_text("- just\n- a\n- list\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="top level must be a mapping"):
        load_config(path, check_ports=False)
