"""Generic ``--set path.to.key=value`` CLI overrides."""

from __future__ import annotations

import copy
from typing import Any, Mapping, Sequence

import yaml

from .config_error import ConfigError

def parse_set_override(item: str) -> tuple[str, Any]:
    """Parse a ``--set key.path=value`` CLI item; the value is read as YAML."""
    if "=" not in item:
        raise ConfigError(f"--set: expected key.path=value, got {item!r}")
    path, _, text = item.partition("=")
    path = path.strip()
    if not path:
        raise ConfigError(f"--set: empty config path in {item!r}")
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"--set {path}: cannot parse value {text!r}: {exc}") from exc
    return path, value


def apply_set_overrides(raw: dict[str, Any],
                        overrides: Sequence[tuple[str, Any]]) -> dict[str, Any]:
    """Deep-merge dotted-path overrides (``("sensor.baudrate", 9600)``) into a copy."""
    merged = copy.deepcopy(raw)
    for path, value in overrides:
        if not path:
            raise ConfigError("--set: empty config path")
        parts = path.split(".")
        node: Any = merged
        for part in parts[:-1]:
            if part not in node:
                node[part] = {}
            if not isinstance(node[part], dict):
                raise ConfigError(
                    f"--set {path}: {part!r} is not a mapping, cannot descend into it"
                )
            node = node[part]
        node[parts[-1]] = value
    return merged
