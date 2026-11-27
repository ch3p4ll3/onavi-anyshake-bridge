"""Exception for sensor read/poll failures."""

from __future__ import annotations

from .onavi_error import OnaviError

class PollError(OnaviError):
    """A single poll / serial transaction failed (port trouble)."""
