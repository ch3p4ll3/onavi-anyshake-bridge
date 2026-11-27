"""tools/gen_stationxml.py: FDSN StationXML generation from the bridge config."""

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


def test_cli_writes_requested_output_file(tmp_path, capsys):
    out = tmp_path / "fdsn_station_xml.xml"
    rc = gen_stationxml.main([
        "--config", str(_example()), "--out", str(out),
        "--created", CREATED,
    ])
    assert rc == 0
    assert "wrote FDSN StationXML" in capsys.readouterr().out
    assert out.exists()
    assert ET.fromstring(out.read_bytes()).tag == NS + "FDSNStationXML"


def test_cli_refuses_to_invent_missing_station(tmp_path, capsys):
    raw = yaml.safe_load(_example().read_text(encoding="utf-8"))
    raw.pop("station")
    config = tmp_path / "config.yml"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    out = tmp_path / "out.xml"

    rc = gen_stationxml.main([
        "--config", str(config), "--out", str(out), "--created", CREATED,
    ])
    assert rc == 1
    assert not out.exists()
    assert "station: missing" in capsys.readouterr().err


def test_cli_refuses_incomplete_response_without_writing(tmp_path, capsys):
    raw = yaml.safe_load(_example().read_text(encoding="utf-8"))
    raw["response"]["bandwidth_hz"] = None
    config = tmp_path / "config.yml"
    config.write_text(yaml.safe_dump(raw), encoding="utf-8")
    out = tmp_path / "out.xml"

    rc = gen_stationxml.main([
        "--config", str(config), "--out", str(out), "--created", CREATED,
    ])
    assert rc == 1
    assert not out.exists()
    assert "bandwidth_hz" in capsys.readouterr().err
