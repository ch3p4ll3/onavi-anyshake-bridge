"""Small ElementTree helpers that keep every element in the FDSN namespace."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .constants import NS


def q(tag: str) -> str:
    """Return a namespace-qualified tag name."""
    return f"{{{NS}}}{tag}"


def sub(parent: ET.Element, tag: str, text: object | None = None,
        **attrs: object) -> ET.Element:
    """Append ``<tag attrs>text</tag>`` to ``parent`` and return it."""
    child = ET.SubElement(parent, q(tag), {k: str(v) for k, v in attrs.items()})
    if text is not None:
        child.text = str(text)
    return child


def add_units(parent: ET.Element, tag: str, name: str) -> ET.Element:
    """Append an FDSN ``UnitsType`` element."""
    units = sub(parent, tag)
    sub(units, "Name", name)
    return units
