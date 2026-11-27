"""Incremental, resynchronising ONAVI frame parser."""

from __future__ import annotations

from .constants import FRAME_LEN
from .constants import RESOLUTION_BY_PREFIX
from .constants import PREFIX_START_BYTES
from .constants import CHECKSUM_CANDIDATES
from .constants import _CKSUM_MATCH_KEY
from .counters import Counters
from .raw_frame import RawFrame
from .parse_event import ParseEvent
from .frame_utils import matched_checksum_modes

class FrameParser:
    """Incremental ONAVI frame parser with garbage resync.

    ``feed()`` consumes arbitrary chunks and returns the events found;
    ``flush()`` is called when a poll times out with a partial frame pending so
    truncated input is counted and dropped instead of poisoning the next frame.

    Resolution policy: ``resolution="auto"`` adopts the prefix of the first
    frame; an explicit ``12``/``16`` drops frames with a foreign prefix
    (``bad_prefix``).  Checksum policy: ``checksum_mode="auto"`` accepts every
    well-formed frame, reports which candidates matched per frame and counts
    them under ``cksum_match_<mode>`` so the probe can pin the mode; ``none`` /
    ``sum8_*`` validate strictly.
    """

    def __init__(self, *, resolution: int | str = "auto",
                 checksum_mode: str = "auto",
                 stats: Counters | None = None) -> None:
        if resolution not in ("auto", 12, 16, 24):
            raise ValueError(f"invalid resolution {resolution!r}")
        if checksum_mode not in ("auto", "none", *CHECKSUM_CANDIDATES):
            raise ValueError(f"invalid checksum mode {checksum_mode!r}")
        self.resolution: int | str = resolution
        self.checksum_mode: str = checksum_mode
        self.stats: Counters = stats if stats is not None else Counters()
        self._buf = bytearray()
        self.detected_resolution: int | None = None

    # -- buffer helpers ---------------------------------------------------- #

    def _find_start(self) -> int | None:
        buf = self._buf
        # i + 1 must be in range: a frame needs a *pair* of prefix bytes.
        for i in range(len(buf) - 1):
            b = buf[i]
            if b in PREFIX_START_BYTES and buf[i + 1] == b:
                return i
        return None

    @property
    def bytes_needed(self) -> int:
        """How many bytes to read next to make progress (>= 1)."""
        start = self._find_start()
        if start is None:
            return 1
        return max(1, FRAME_LEN - (len(self._buf) - start))

    @property
    def pending(self) -> int:
        return len(self._buf)

    # -- public API -------------------------------------------------------- #

    def feed(self, data: bytes) -> list[ParseEvent]:
        events: list[ParseEvent] = []
        if not data:
            return events
        self._buf.extend(data)
        while True:
            start = self._find_start()
            if start is None:
                # No frame candidate: keep a trailing byte that might be the
                # first half of a prefix, drop the rest as garbage.
                keep = 1 if self._buf and self._buf[-1] in PREFIX_START_BYTES else 0
                garbage = len(self._buf) - keep
                if garbage:
                    del self._buf[:garbage]
                    self.stats.inc("garbage_bytes", garbage)
                    events.append(ParseEvent("garbage", count=garbage))
                break
            if start:
                del self._buf[:start]
                self.stats.inc("garbage_bytes", start)
                events.append(ParseEvent("garbage", count=start))
            if len(self._buf) < FRAME_LEN:
                break

            frame = bytes(self._buf[:FRAME_LEN])
            resolution = RESOLUTION_BY_PREFIX[frame[:2]]

            if resolution == 24:
                # Layout undefined ("not-yet-ready", datasheet line 15):
                # consume the documented 9-byte size, drop, and let the caller
                # decide (startup refusal / rate-limited warning).
                del self._buf[:FRAME_LEN]
                self.stats.inc("unsupported_24")
                events.append(ParseEvent("unsupported_24", count=1))
                continue

            if isinstance(self.resolution, int) and self.resolution != resolution:
                del self._buf[:FRAME_LEN]
                self.stats.inc("bad_prefix")
                events.append(ParseEvent("bad_prefix", count=1))
                continue

            matched = matched_checksum_modes(frame)
            if self.checksum_mode != "auto" and self.checksum_mode not in matched:
                del self._buf[:FRAME_LEN]
                self.stats.inc("bad_checksum")
                events.append(ParseEvent("bad_checksum", count=1, matched=matched))
                continue

            del self._buf[:FRAME_LEN]
            raw = RawFrame(
                x=(frame[2] << 8) | frame[3],
                y=(frame[4] << 8) | frame[5],
                z=(frame[6] << 8) | frame[7],
                resolution=resolution,
                prefix=frame[:2],
            )
            if self.resolution == "auto":
                self.detected_resolution = resolution
            self.stats.inc("frames_ok")
            for mode in matched:
                self.stats.inc(_CKSUM_MATCH_KEY + mode)
            events.append(ParseEvent("frame", frame=raw, matched=matched))
        return events

    def flush(self) -> list[ParseEvent]:
        """Called on poll timeout: drop a partial frame, counting it."""
        if not self._buf:
            return []
        pending = len(self._buf)
        self._buf.clear()
        self.stats.inc("bad_length")
        return [ParseEvent("truncated", count=pending)]

    def reset(self) -> None:
        self._buf.clear()
