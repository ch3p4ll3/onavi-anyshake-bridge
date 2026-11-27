"""Render AnyShake Observer metadata model templates from the bridge config."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

from onavi_anyshake_bridge.config import Config  # type: ignore
from gen_pz_lib.pole_zero import PoleZero  # type: ignore

from .constants import NS
from .document import build_stationxml
from .errors import GenStationXmlError
from .xml_helpers import q

#: Observer numbers channels from 1 in wire order (Z, E, N).
CHANNEL_PLACEHOLDERS: tuple[str, ...] = tuple(
    f"{{{{.ChannelCode{index}}}}}" for index in range(1, 4)
)

SEISCOMP_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<seiscomp>
  <!-- Minimal template: Observer counts ChannelCode placeholders here. -->
  <station code="{{.StationCode}}">
    <channel code="{{.ChannelCode1}}"/>
    <channel code="{{.ChannelCode2}}"/>
    <channel code="{{.ChannelCode3}}"/>
  </station>
</seiscomp>
"""

ATTRIBUTES_YAML = "{}\n"


@dataclass(frozen=True)
class ObserverTemplates:
    """The three files Observer loads from ``hardware.model``."""

    stationxml: str
    seiscomp: str
    attributes: str


def _templatize(xml: bytes) -> str:
    """Replace Observer-owned fields in a generated StationXML document."""
    ET.register_namespace("", NS)
    root = ET.fromstring(xml)

    network = root.find(q("Network"))
    if network is None:
        raise GenStationXmlError("generated StationXML has no Network")
    station = network.find(q("Station"))
    if station is None:
        raise GenStationXmlError("generated StationXML has no Station")

    network.set("code", "{{.NetworkCode}}")
    station.set("code", "{{.StationCode}}")

    created = root.find(q("Created"))
    if created is not None:
        created.text = "{{.StartTime}}"

    description = station.find(q("Description"))
    if description is not None:
        description.text = "{{.StationDescription}}"
    site = station.find(q("Site"))
    if site is not None:
        name = site.find(q("Name"))
        if name is not None:
            name.text = "{{.StationDescription}}"

    for tag, placeholder in (
        ("Latitude", "{{.Latitude}}"),
        ("Longitude", "{{.Longitude}}"),
        ("Elevation", "{{.Elevation}}"),
    ):
        for node in root.iter(q(tag)):
            node.text = placeholder

    channels = station.findall(q("Channel"))
    if len(channels) != len(CHANNEL_PLACEHOLDERS):
        raise GenStationXmlError(
            f"expected {len(CHANNEL_PLACEHOLDERS)} channels, got {len(channels)}"
        )
    for index, channel in enumerate(channels):
        channel.set("code", CHANNEL_PLACEHOLDERS[index])
        channel.set("locationCode", "{{.LocationCode}}")
        sample_rate = channel.find(q("SampleRate"))
        if sample_rate is not None:
            sample_rate.text = "{{.SampleRate}}"

    ET.indent(root, space="  ")
    return (
        ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
        + "\n"
    )


def build_observer_templates(cfg: Config, pz: PoleZero, *, created: str,
                             source: str) -> ObserverTemplates:
    """Build the Observer model files; response/orientation come from config."""
    xml = build_stationxml(cfg, pz, created=created, source=source)
    return ObserverTemplates(
        stationxml=_templatize(xml),
        seiscomp=SEISCOMP_TEMPLATE,
        attributes=ATTRIBUTES_YAML,
    )


def write_observer_templates(target: Path, templates: ObserverTemplates
                             ) -> tuple[Path, Path, Path]:
    """Write the model files into ``target`` and return their paths."""
    target.mkdir(parents=True, exist_ok=True)
    paths = (
        target / "stationxml.tpl",
        target / "seiscomp.tpl",
        target / "attributes.yaml",
    )
    for path, content in zip(paths, (templates.stationxml, templates.seiscomp,
                                     templates.attributes)):
        path.write_text(content, encoding="utf-8")
    return paths
