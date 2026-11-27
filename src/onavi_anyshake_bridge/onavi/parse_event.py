"""Outcome of parsing one chunk of serial bytes."""

from __future__ import annotations

from dataclasses import dataclass

from .raw_frame import RawFrame

@dataclass(frozen=True)
class ParseEvent:
    """What the parser found while consuming bytes."""

    kind: str                 # frame | bad_checksum | bad_prefix | unsupported_24
                              # | garbage | truncated
    frame: RawFrame | None = None
    matched: tuple[str, ...] = ()   # checksum candidates that verified
    count: int = 1            # bytes (garbage/truncated) or frames
