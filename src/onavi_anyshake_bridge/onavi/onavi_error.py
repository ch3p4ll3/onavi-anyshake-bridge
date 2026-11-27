"""Base exception for ONAVI protocol problems."""

from __future__ import annotations

class OnaviError(Exception):
    """Fatal ONAVI-side problem (no frames, unsupported resolution, ...)."""
