"""Exception for output delivery failures."""

from __future__ import annotations

class OutputError(Exception):
    """The output transport failed (device gone, consumer gone, I/O error)."""
