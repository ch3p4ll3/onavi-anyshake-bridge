"""YAML file loading and the public ``load_config`` entry point."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from .validators import validate
from .validators import _type_name
from .overrides import apply_set_overrides
from .config import Config
from .config_error import ConfigError

def load_yaml(path: str | os.PathLike[str]) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise ConfigError(
            f"config file not found: {p} (start from config.example.yml)"
        )
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{p}: invalid YAML: {exc}") from exc
    if data is None:
        raise ConfigError(f"{p}: file is empty")
    if not isinstance(data, dict):
        raise ConfigError(f"{p}: top level must be a mapping, got {_type_name(data)}")
    return data


def load_config(path: str | os.PathLike[str],
                *,
                overrides: Sequence[tuple[str, Any]] = (),
                check_ports: bool = True) -> Config:
    """Load, override and validate the YAML configuration at ``path``."""
    raw = load_yaml(path)
    if overrides:
        raw = apply_set_overrides(raw, overrides)
    return validate(raw, check_ports=check_ports)
