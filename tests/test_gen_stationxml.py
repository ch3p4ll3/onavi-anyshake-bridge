"""tools/gen_stationxml.py: Observer model templates and optional StationXML."""

from __future__ import annotations

import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from onavi_anyshake_bridge.config import load_config  # noqa: E402
from gen_pz_lib.response import build_response  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "gen_stationxml", ROOT / "tools" / "gen_stationxml.py")
gen_stationxml = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules["gen_stationxml"] = gen_stationxml
_spec.loader.exec_module(gen_stationxml)

NS = "{http://www.fdsn.org/xml/station/1}"
CREATED = "2026-01-01T00:00:00Z"
MODEL_FILES = ("stationxml.tpl", "seiscomp.tpl", "attributes.yaml")


def _example() -> Path:
    return ROOT / "config.example.yml"


def _cfg(path: Path):
    return load_config(path, check_ports=False)


def _response(cfg):
    return build_response(
        range_g=cfg.response.range_g,
        bandwidth_hz=cfg.response.bandwidth_hz,
        lp_order=cfg.response.lp_order,
        resolution_bits=cfg.response.resolution_bits,
        counts_per_ms2=cfg.response.counts_per_ms2,
    )


def test_build_stationxml_emits_three_oriented_channels_and_response():
    cfg = _cfg(_example())
    pz = _response(cfg)

    xml = gen_stationxml.build_stationxml(
        cfg, pz, created=CREATED, source="test source")
    root = ET.fromstring(xml)

    assert root.tag == NS + "FDSNStationXML"
    assert root.attrib["schemaVersion"] == "1.2"
    assert root.findtext(NS + "Created") == CREATED
    assert root.findtext(NS + "Source") == "test source"

    channels = root.findall(".//" + NS + "Channel")
    assert [c.attrib["code"] for c in channels] == ["HHZ", "HHE", "HHN"]
    assert [c.findtext(NS + "Dip") for c in channels] == ["-90", "0", "0"]
    assert [c.findtext(NS + "Azimuth") for c in channels] == ["0", "90", "0"]
    assert all(c.findtext(NS + "SampleRate") == "100" for c in channels)

    for channel in channels:
        response = channel.find(NS + "Response")
        assert response is not None
        value = float(response.findtext(
            NS + "InstrumentSensitivity/" + NS + "Value"))
        assert value == pytest.approx(pz.sensitivity, rel=1e-10)
        stage = response.find(NS + "Stage")
        assert stage is not None and stage.attrib["number"] == "1"
        assert len(stage.findall(".//" + NS + "Pole")) == len(pz.poles)
        assert len(stage.findall(".//" + NS + "Zero")) == 0


def test_observer_templates_placeholder_identity_but_keep_bridge_response():
    cfg = _cfg(_example())
    pz = _response(cfg)

    templates = gen_stationxml.build_observer_templates(
        cfg, pz, created=CREATED, source="test source")
    root = ET.fromstring(templates.stationxml)

    network = root.find(NS + "Network")
    assert network is not None
    assert network.attrib["code"] == "{{.NetworkCode}}"
    station = network.find(NS + "Station")
    assert station is not None
    assert station.attrib["code"] == "{{.StationCode}}"
    assert station.findtext(NS + "Description") == "{{.StationDescription}}"
    assert root.findtext(NS + "Created") == "{{.StartTime}}"

    channels = root.findall(".//" + NS + "Channel")
    assert [c.attrib["code"] for c in channels] == [
        "{{.ChannelCode1}}", "{{.ChannelCode2}}", "{{.ChannelCode3}}"]
    assert all(c.attrib["locationCode"] == "{{.LocationCode}}"
               for c in channels)
    assert all(c.findtext(NS + "SampleRate") == "{{.SampleRate}}"
               for c in channels)
    # Observer controls these, but the physical response/orientation must not.
    assert channels[0].findtext(NS + "Dip") == "-90"
    assert channels[0].findtext(
        NS + "Sensor/" + NS + "Description") == gen_stationxml.SENSOR_DESCRIPTION

    response = channels[0].find(NS + "Response")
    assert response is not None
    value = float(response.findtext(
        NS + "InstrumentSensitivity/" + NS + "Value"))
    assert value == pytest.approx(pz.sensitivity, rel=1e-10)
    assert len(response.findall(".//" + NS + "Pole")) == len(pz.poles)

    for index in range(1, 4):
        assert f"{{{{.ChannelCode{index}}}}}" in templates.seiscomp
    assert templates.attributes == "{}\n"


def test_cli_writes_observer_model_directory_by_default(tmp_path, capsys):
    out = tmp_path / "model"

    rc = gen_stationxml.main([
        "--config", str(_example()), "--out", str(out),
    ])
    captured = capsys.readouterr().out

    assert rc == 0
    assert "wrote Observer metadata model" in captured
    assert "hardware.model" in captured
    for name in MODEL_FILES:
        assert (out / name).is_file()
    assert ET.fromstring((out / "stationxml.tpl").read_bytes()).tag == (
        NS + "FDSNStationXML")
    assert not (tmp_path / "fdsn_station_xml.xml").exists()


def test_cli_can_still_write_plain_stationxml(tmp_path, capsys):
    out = tmp_path / "fdsn_station_xml.xml"

    rc = gen_stationxml.main([
        "--config", str(_example()), "--format", "stationxml",
        "--out", str(out), "--created", CREATED,
    ])

    assert rc == 0
    assert "wrote FDSN StationXML" in capsys.readouterr().out
    assert ET.fromstring(out.read_bytes()).tag == NS + "FDSNStationXML"


def test_cli_refuses_to_invent_missing_station(tmp_path, capsys):
    raw = yaml.safe_load(_example().read_text(encoding="utf-8"))
    raw.pop("station")
    config = tmp_path / "config.yml"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    out = tmp_path / "model"

    rc = gen_stationxml.main([
        "--config", str(config), "--out", str(out),
    ])
    assert rc == 1
    assert not out.exists()
    assert "station: missing" in capsys.readouterr().err


def test_cli_refuses_incomplete_response_without_writing(tmp_path, capsys):
    raw = yaml.safe_load(_example().read_text(encoding="utf-8"))
    raw["response"]["bandwidth_hz"] = None
    config = tmp_path / "config.yml"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    out = tmp_path / "model"

    rc = gen_stationxml.main([
        "--config", str(config), "--out", str(out),
    ])
    assert rc == 1
    assert not out.exists()
    assert "bandwidth_hz" in capsys.readouterr().err
