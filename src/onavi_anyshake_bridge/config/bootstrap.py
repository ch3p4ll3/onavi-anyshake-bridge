"""Create a missing config file from the bundled example.

Used by the CLI so ``config.yml`` is generated on first run instead of
failing.  ``load_config`` itself stays strict: callers that pass an explicit
path still get a :class:`ConfigError` when it is missing.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Sequence

import yaml

from .config_error import ConfigError
from .loader import load_yaml
from .overrides import apply_set_overrides

EXAMPLE_NAME = "config.example.yml"


def find_example() -> Path | None:
    """Locate the example config, preferring explicit overrides.

    Search order: ``ONAVI_CONFIG_EXAMPLE`` env var, the current working
    directory, then the source checkout next to the package.  The container
    image places the example in ``/app``, which is also the workdir.
    """
    candidates = [
        os.environ.get("ONAVI_CONFIG_EXAMPLE"),
        str(Path.cwd() / EXAMPLE_NAME),
        str(Path(__file__).resolve().parents[3] / EXAMPLE_NAME),
    ]
    for raw in candidates:
        if raw:
            path = Path(raw)
            if path.is_file():
                return path
    return None


def bootstrap_config(path: str | os.PathLike[str], *,
                     overrides: Sequence[tuple[str, Any]] = ()) -> bool:
    """Copy the example config to ``path`` if it does not exist.

    ``overrides`` (dotted ``--set`` paths) are applied only to a newly created
    file, so an existing user config is never modified. Returns ``True`` when
    a file was created, ``False`` when one was already present.
    """
    target = Path(path)
    if target.exists():
        return False
    example = find_example()
    if example is None:
        raise ConfigError(
            f"config file not found: {target} and no {EXAMPLE_NAME} available "
            "(set ONAVI_CONFIG_EXAMPLE to its location)"
        )
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(example, target)
        if overrides:
            merged = apply_set_overrides(load_yaml(target), overrides)
            target.write_text(
                yaml.safe_dump(merged, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(
            f"cannot create {target} from {example}: {exc}"
        ) from exc
    return True
