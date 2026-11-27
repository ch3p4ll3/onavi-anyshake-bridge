"""The ``logging:`` configuration section."""

from __future__ import annotations

from dataclasses import dataclass

@dataclass(frozen=True)
class LoggingConfig:
    level: str = "INFO"
    stats_interval: float = 10.0
