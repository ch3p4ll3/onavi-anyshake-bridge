"""Build the full FDSN StationXML document from validated config."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from onavi_anyshake_bridge.config import CHANNELS, Config  # type: ignore
from gen_pz_lib.pole_zero import PoleZero  # type: ignore

from .constants import MODULE, NS, SCHEMA_VERSION, SENSOR_DESCRIPTION
from .errors import GenStationXmlError
from .response import add_response
from .xml_helpers import q, sub


def build_stationxml(cfg: Config, pz: PoleZero, *, created: str,
                     source: str) -> bytes:
    """Return a StationXML 1.2 document for the configured station."""
    station = cfg.station
    if station is None:
        raise GenStationXmlError(
            "station: missing from config; StationXML metadata (codes, "
            "coordinates and channel orientation) cannot be invented"
        )

    ET.register_namespace("", NS)
    root = ET.Element(q("FDSNStationXML"), {"schemaVersion": SCHEMA_VERSION})
    sub(root, "Source", source)
    sub(root, "Module", MODULE)
    sub(root, "Created", created)

    attrs = {"code": station.network}
    if station.start_date:
        attrs["startDate"] = station.start_date
    network = sub(root, "Network", **attrs)

    station_attrs = {"code": station.station}
    if station.start_date:
        station_attrs["startDate"] = station.start_date
    node = sub(network, "Station", **station_attrs)
    sub(node, "Description", station.name)
    sub(node, "Latitude", f"{station.latitude:.10g}")
    sub(node, "Longitude", f"{station.longitude:.10g}")
    sub(node, "Elevation", f"{station.elevation:.10g}")
    site = sub(node, "Site")
    sub(site, "Name", station.site)
    if station.start_date:
        sub(node, "CreationDate", station.start_date)

    for name in CHANNELS:
        channel = station.channels[name]
        channel_attrs = {"code": channel.code,
                         "locationCode": station.location}
        if station.start_date:
            channel_attrs["startDate"] = station.start_date
        chan = sub(node, "Channel", **channel_attrs)
        sub(chan, "Latitude", f"{station.latitude:.10g}")
        sub(chan, "Longitude", f"{station.longitude:.10g}")
        sub(chan, "Elevation", f"{station.elevation:.10g}")
        sub(chan, "Depth", f"{station.depth:.10g}")
        sub(chan, "Azimuth", f"{channel.azimuth:.10g}")
        sub(chan, "Dip", f"{channel.dip:.10g}")
        sub(chan, "SampleRate", f"{cfg.sample_rate:g}")
        sensor = sub(chan, "Sensor")
        sub(sensor, "Description", SENSOR_DESCRIPTION)
        add_response(chan, pz)

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
