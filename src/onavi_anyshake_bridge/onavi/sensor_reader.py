"""Serial ONAVI-B reader with reconnect and backoff."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Mapping
import termios

import serial

from ..config import AxisMapping, ONAVI_NATIVE_SAMPLE_RATE_HZ, SensorConfig
from .constants import POLL_BYTE
from .constants import CHECKSUM_CANDIDATES
from .constants import _CKSUM_MATCH_KEY
from .onavi_error import OnaviError
from .poll_error import PollError
from .counters import Counters
from .sample import Sample
from .parse_event import ParseEvent
from .frame_utils import to_signed
from .frame_parser import FrameParser
from .probe_result import ProbeResult

class SensorReader:
    """Owns the sensor serial port: connect, probe, poll, reconnect.

    The bridge calls :meth:`open_with_retry` and :meth:`probe` once at startup,
    then runs :meth:`run` on a worker thread.  Every sample batch is handed to
    the ``on_samples`` callback (the bridge's ring buffer).
    """

    def __init__(self, cfg: SensorConfig, *, sample_rate: int,
                 stats: Counters,
                 log: Any,
                 clock: Callable[[], float] = time.monotonic,
                 serial_factory: Callable[..., serial.Serial] | None = None,
                 on_samples: Callable[[list[Sample]], None] | None = None) -> None:
        self.cfg = cfg
        self.sample_rate = sample_rate
        self.stats = stats
        self.log = log
        self.clock = clock
        self._serial_factory = serial_factory or serial.Serial
        self.on_samples = on_samples
        self.parser = FrameParser(resolution=cfg.resolution,
                                  checksum_mode=cfg.checksum, stats=stats)
        self._ser: serial.Serial | None = None
        self._read_window = min(1.5 / sample_rate, 0.2)
        self.probe_result: ProbeResult | None = None

    # -- connection -------------------------------------------------------- #

    @property
    def connected(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self) -> None:
        """Open the port with the datasheet's link settings (115200 8N1,
        DTR+RTS enabled, no flow control)."""
        if self._ser is not None:
            return
        cfg = self.cfg
        ser: serial.Serial | None = None
        try:
            ser = self._serial_factory(
                port=cfg.port,
                baudrate=cfg.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
                timeout=0.02,
                write_timeout=1.0,
            )
        except (termios.error, serial.SerialException, OSError, ValueError) as exc:
            raise PollError(f"cannot open sensor port {cfg.port}: {exc}") from exc
        try:
            ser.dtr = True
            ser.rts = True
        except (termios.error, OSError) as exc:
            # Ptys (and some cheap adapters) do not implement modem-line
            # ioctls; DTR/RTS are a real-hardware nicety, never a hard error.
            self.log.debug("could not set DTR/RTS on %s (%s); continuing",
                           cfg.port, exc)
        try:
            ser.reset_input_buffer()
        except (termios.error, OSError, serial.SerialException) as exc:
            self.log.debug("could not flush input on %s (%s); continuing",
                           cfg.port, exc)
        self._ser = ser
        self.log.info("sensor port %s opened at %d baud (DTR/RTS on, no flow control)",
                      cfg.port, cfg.baudrate)

    def close(self) -> None:
        ser, self._ser = self._ser, None
        if ser is not None:
            try:
                ser.close()
            except Exception:  # noqa: BLE001 - best effort close
                pass

    def open_with_retry(self, stop_event: threading.Event, *,
                        timeout: float | None = None) -> bool:
        """Retry ``open`` until it succeeds, ``stop_event`` or the timeout."""
        budget = timeout if timeout is not None else self.cfg.startup_timeout
        deadline = self.clock() + budget
        delay = 0.5
        attempt = 0
        while not stop_event.is_set():
            attempt += 1
            try:
                self.open()
                return True
            except PollError as exc:
                if self.clock() >= deadline:
                    raise OnaviError(
                        f"could not open sensor port {self.cfg.port} within "
                        f"{budget:.0f}s: {exc}"
                    ) from exc
                self.stats.inc("sensor_reconnect_attempts")
                self.log.warning("%s (attempt %d, retrying in %.1fs)", exc, attempt, delay)
                if stop_event.wait(delay):
                    return False
                delay = min(delay * 2, 10.0)
        return False

    # -- single poll ------------------------------------------------------- #

    def poll(self, stop_event: threading.Event | None = None) -> list[Sample]:
        """Send one ``*`` poll, read the reply, return any samples parsed.

        Raises :class:`PollError` on serial trouble (the caller reconnects).
        A poll that yields no complete frame counts as ``poll_timeouts`` and
        flushes any partial frame as ``bad_length``.
        """
        ser = self._ser
        if ser is None:
            raise PollError("poll called while port is closed")
        try:
            ser.write(POLL_BYTE)
        except (serial.SerialException, OSError, serial.SerialTimeoutException) as exc:
            raise PollError(f"write to {self.cfg.port} failed: {exc}") from exc

        samples: list[Sample] = []
        deadline = self.clock() + self._read_window
        while True:
            if stop_event is not None and stop_event.is_set():
                break
            remaining = deadline - self.clock()
            if remaining <= 0:
                break
            try:
                ser.timeout = max(0.001, min(remaining, 0.05))
                chunk = ser.read(self.parser.bytes_needed)
            except (serial.SerialException, OSError) as exc:
                raise PollError(f"read from {self.cfg.port} failed: {exc}") from exc
            if chunk:
                for event in self.parser.feed(chunk):
                    sample = self._event_to_sample(event)
                    if sample is not None:
                        samples.append(sample)
                if samples:
                    break
        if not samples:
            self.parser.flush()
            self.stats.inc("poll_timeouts")
        return samples

    def _event_to_sample(self, event: ParseEvent) -> Sample | None:
        if event.kind != "frame" or event.frame is None:
            return None
        raw = event.frame
        try:
            x, y, z = (to_signed(raw.x, raw.resolution),
                       to_signed(raw.y, raw.resolution),
                       to_signed(raw.z, raw.resolution))
        except OnaviError:
            self.stats.inc("bad_value")
            return None
        return Sample(x=x, y=y, z=z, resolution=raw.resolution,
                      timestamp=self.clock())

    # -- startup probe ----------------------------------------------------- #

    def probe(self, stop_event: threading.Event) -> ProbeResult:
        """Detect resolution + checksum mode and measure the deliverable rate.

        Runs for ``sensor.probe_seconds``, polling at the configured
        ``sample_rate``.  Raises :class:`OnaviError` when no valid frames
        arrive or when the 24-bit (undefined layout) prefix shows up.
        """
        cfg = self.cfg
        self.parser = FrameParser(resolution=cfg.resolution,
                                  checksum_mode="auto", stats=self.stats)
        tally_base = {c: self.stats.get(_CKSUM_MATCH_KEY + c)
                      for c in CHECKSUM_CANDIDATES}
        resolutions: dict[int, int] = {}
        frames = 0
        distinct = 0
        duplicates = 0
        prev: tuple[int, int, int] | None = None
        garbage_before = self.stats.get("garbage_bytes")
        timeouts_before = self.stats.get("poll_timeouts")
        unsupported_before = self.stats.get("unsupported_24")

        interval = 1.0 / self.sample_rate
        t0 = self.clock()
        n = 0
        while not stop_event.is_set() and (self.clock() - t0) < cfg.probe_seconds:
            n += 1
            delay = t0 + n * interval - self.clock()
            if delay > 0 and stop_event.wait(delay):
                break
            try:
                samples = self.poll(stop_event)
            except PollError as exc:
                self.close()
                raise OnaviError(str(exc)) from exc
            for sample in samples:
                frames += 1
                resolutions[sample.resolution] = resolutions.get(sample.resolution, 0) + 1
                key = (sample.x, sample.y, sample.z)
                if prev is None or key != prev:
                    distinct += 1
                else:
                    duplicates += 1
                prev = key
        elapsed = max(self.clock() - t0, 1e-9)

        if frames == 0:
            unsupported = self.stats.get("unsupported_24") - unsupported_before
            if unsupported:
                raise OnaviError(
                    "sensor reports the 24-bit prefix '$$'; the datasheet calls "
                    "this 'not-yet-ready' and defines no 24-bit frame layout "
                    "(docs/onavi-protocol.md section 3.5) -- refusing to guess one"
                )
            raise OnaviError(
                f"no valid ONAVI frames from {cfg.port} in {cfg.probe_seconds:.1f}s "
                f"({self.stats.get('garbage_bytes') - garbage_before} garbage bytes, "
                f"{self.stats.get('poll_timeouts') - timeouts_before} poll timeouts); "
                "check sensor.port, sensor.baudrate (115200, 8N1) and cabling"
            )

        resolution = max(resolutions, key=resolutions.get)  # type: ignore[arg-type]
        if resolution == 24:
            raise OnaviError(
                "sensor reports the 24-bit prefix '$$'; the datasheet calls this "
                "'not-yet-ready' and defines no 24-bit frame layout "
                "(docs/onavi-protocol.md section 3.5) -- refusing to guess one"
            )
        if len(resolutions) > 1:
            self.log.warning("mixed resolution prefixes during probe: %s; using %d-bit",
                             resolutions, resolution)

        tally = {c: self.stats.get(_CKSUM_MATCH_KEY + c) - tally_base[c]
                 for c in CHECKSUM_CANDIDATES}
        checksum_mode = self._resolve_checksum_mode(tally, frames)
        self.parser.resolution = resolution
        self.parser.checksum_mode = checksum_mode

        result = ProbeResult(
            resolution=resolution,
            checksum_mode=checksum_mode,
            frames=frames,
            distinct=distinct,
            duplicates=duplicates,
            elapsed=elapsed,
            garbage_bytes=self.stats.get("garbage_bytes") - garbage_before,
            poll_timeouts=self.stats.get("poll_timeouts") - timeouts_before,
        )
        self.probe_result = result
        return result

    def _resolve_checksum_mode(self, tally: Mapping[str, int], frames: int) -> str:
        """Pin the checksum mode after an ``auto`` probe (section 3.4)."""
        if self.cfg.checksum != "auto":
            return self.cfg.checksum
        for candidate in CHECKSUM_CANDIDATES:
            hits = tally.get(candidate, 0)
            if frames and hits >= 0.95 * frames:
                if hits == frames:
                    self.log.info("checksum auto-detect: '%s' matched all %d "
                                  "probe frames", candidate, frames)
                else:
                    self.log.warning("checksum auto-detect: '%s' matched %d/%d "
                                     "probe frames", candidate, hits, frames)
                return candidate
        self.log.warning(
            "checksum auto-detect: neither sum8_data (%d) nor sum8_frame (%d) "
            "matched the %d probe frames; checksum validation disabled -- "
            "set sensor.checksum manually if you know the hardware",
            tally.get("sum8_data", 0), tally.get("sum8_frame", 0), frames,
        )
        return "none"

    # -- steady-state loop -------------------------------------------------- #

    def run(self, stop_event: threading.Event,
            on_samples: Callable[[list[Sample]], None] | None = None) -> None:
        """Poll at ``sample_rate`` until ``stop_event``, reconnecting on errors.

        Polling is paced against absolute monotonic deadlines ``t0 + n*dt`` so
        the average poll rate never drifts; if the thread falls behind by whole
        periods it skips them instead of burst-polling (a burst would mostly
        return duplicate samples).  Serial failures trigger an
        exponential-backoff reconnect loop (0.5 s .. 10 s): this thread never
        terminates on its own and never crash-loops.
        """
        deliver = on_samples or self.on_samples
        if deliver is None:
            raise OnaviError("SensorReader.run() needs an on_samples callback")
        interval = 1.0 / self.sample_rate
        backoff = 0.5
        t0 = self.clock()
        n = 0

        while not stop_event.is_set():
            if not self.connected:
                try:
                    if not self.open_with_retry(stop_event):
                        return
                except OnaviError as exc:
                    self.log.error("%s", exc)
                    if stop_event.wait(backoff):
                        return
                    backoff = min(backoff * 2, 30.0)
                    continue
                backoff = 0.5
                t0 = self.clock()
                n = 0

            # Pace to absolute deadlines (drift-free).
            n += 1
            delay = t0 + n * interval - self.clock()
            if delay > 0:
                if stop_event.wait(delay):
                    break
            else:
                skipped = int((-delay) // interval)
                if skipped > 0:
                    n += skipped
                    self.stats.inc("poll_skips", skipped)

            try:
                samples = self.poll(stop_event)
            except PollError as exc:
                self.stats.inc("sensor_disconnects")
                self.log.warning("sensor connection lost: %s; reconnecting", exc)
                self.close()
                if stop_event.wait(backoff):
                    break
                backoff = min(backoff * 2, 10.0)
                continue

            if samples:
                backoff = 0.5
                deliver(samples)
        self.close()
