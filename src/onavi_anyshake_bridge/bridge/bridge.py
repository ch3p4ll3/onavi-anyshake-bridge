"""Top-level bridge orchestration and lifecycle."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Sequence

from ..anyshake import (
    CHANNEL_SIZE,
    OutputError,
    build_packet,
    create_output_sink,
)
from ..config import Config
from ..onavi import Counters, OnaviError, Sample, SensorReader, check_rate, map_sample
from .bridge_log import log
from .rate_limited_log import RateLimitedLog
from .stats import Stats
from .ring_buffer import RingBuffer
from .output_writer import OutputWriter

class Bridge:
    """Starts the sensor reader, the packet writer and the stats logger."""

    def __init__(self, config: Config, *,
                 logger: logging.Logger | None = None,
                 stop_event: threading.Event | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Any] = time.sleep,
                 reader: SensorReader | None = None,
                 writer: OutputWriter | None = None) -> None:
        self.config = config
        self.log = logger or log
        self.stop_event = stop_event or threading.Event()
        self.stats = Stats(clock=clock)
        self.ring = RingBuffer(max(2 * config.sample_rate, 4 * CHANNEL_SIZE),
                               stats=self.stats, logger=self.log, clock=clock)
        self.reader = reader if reader is not None else SensorReader(
            config.sensor,
            sample_rate=config.sample_rate,
            stats=self.stats,
            log=self.log,
            clock=clock,
            on_samples=self.ring.put_many,
        )
        self.writer = writer if writer is not None else OutputWriter(
            config, self.ring, self.stats, self.stop_event,
            logger=self.log, clock=clock, sleep=sleep,
        )
        self._threads: list[threading.Thread] = []
        self._warn = RateLimitedLog(self.log, clock=clock)

    # -- startup ------------------------------------------------------------ #

    def _startup(self) -> bool:
        """Open ports, probe the sensor.  Raises OnaviError on failure."""
        config = self.config
        for warning in config.warnings:
            self.log.warning("%s", warning)

        if config.sensor.resolution == 24:
            raise OnaviError(
                "sensor.resolution: 24 is not supported -- the datasheet calls "
                "the '$$' 24-bit sensor 'not-yet-ready' and defines no 24-bit "
                "frame layout (docs/onavi-protocol.md section 3.5); refusing "
                "to guess one. Use 'auto', 12 or 16."
            )

        if not self.reader.open_with_retry(self.stop_event,
                                           timeout=config.sensor.startup_timeout):
            return False

        if config.sensor.probe:
            probe = self.reader.probe(self.stop_event)
            if self.stop_event.is_set():
                return False
            self.log.info(
                "probe: %d-bit frames, checksum mode '%s', %.1f distinct Hz "
                "(%.1f frames/s, %d duplicates, %.2fs, %d garbage bytes)",
                probe.resolution, probe.checksum_mode, probe.distinct_rate,
                probe.frame_rate, probe.duplicates, probe.elapsed,
                probe.garbage_bytes,
            )
            message = check_rate(probe, config.sample_rate,
                                 strict=config.sensor.rate_check)
            if message:
                self.log.warning("%s", message)
        else:
            if config.sensor.resolution == "auto":
                raise OnaviError(
                    "sensor.probe: false requires an explicit sensor.resolution "
                    "of 12 or 16 (auto-detection needs the probe)"
                )
            if config.sensor.checksum == "auto":
                raise OnaviError(
                    "sensor.probe: false requires an explicit sensor.checksum "
                    "(auto-detection needs the probe)"
                )

        self.writer.open_initial()
        return True

    # -- worker wrappers ---------------------------------------------------- #

    def _reader_target(self) -> None:
        try:
            self.reader.run(self.stop_event)
        except Exception:  # noqa: BLE001
            self.log.exception("sensor reader crashed")
            self.stop_event.set()

    def _writer_target(self) -> None:
        try:
            self.writer.run()
        except Exception:  # noqa: BLE001
            self.log.exception("packet writer crashed")
            self.stop_event.set()

    def _stats_target(self) -> None:
        interval = self.config.logging.stats_interval
        self.stats.mark()
        while not self.stop_event.wait(interval):
            try:
                self._log_stats()
            except Exception:  # noqa: BLE001
                self.log.exception("stats logging failed")
        try:
            self._log_stats()   # final line on shutdown
        except Exception:  # noqa: BLE001
            pass

    def _log_stats(self) -> None:
        rates = self.stats.take_rates()
        snap = self.stats.snapshot()
        bad = sum(snap.get(key, 0) for key in
                  ("bad_checksum", "bad_prefix", "bad_length", "unsupported_24",
                   "bad_value"))
        self.log.info(
            "stats: packets_sent=%d (%.1f Hz out) samples_in=%d (%.1f Hz in) "
            "bad_frames=%d [checksum=%d prefix=%d length=%d unsupported24=%d "
            "garbage=%d] underruns=%d dropped=%d repeated=%d "
            "reconnects[sensor=%d output=%d] overruns=%d",
            snap.get("packets_sent", 0), rates.get("packets_sent", 0.0) * CHANNEL_SIZE,
            snap.get("samples_in", 0), rates.get("samples_in", 0.0),
            bad,
            snap.get("bad_checksum", 0), snap.get("bad_prefix", 0),
            snap.get("bad_length", 0), snap.get("unsupported_24", 0),
            snap.get("garbage_bytes", 0),
            snap.get("underruns", 0), snap.get("packets_dropped", 0),
            snap.get("samples_repeated", 0),
            snap.get("sensor_disconnects", 0), snap.get("output_disconnects", 0),
            snap.get("schedule_overruns", 0),
        )

    # -- main --------------------------------------------------------------- #

    def run(self) -> int:
        """Run until SIGINT/SIGTERM (or a worker crash).  Returns an exit code."""
        try:
            if not self._startup():
                return 0      # stopped by signal during startup
        except OnaviError as exc:
            self.log.error("startup failed: %s", exc)
            return 2
        except OutputError as exc:
            self.log.error("startup failed: output: %s", exc)
            return 2

        self._threads = [
            threading.Thread(target=self._reader_target, name="sensor-reader",
                             daemon=True),
            threading.Thread(target=self._writer_target, name="packet-writer",
                             daemon=True),
            threading.Thread(target=self._stats_target, name="stats-logger",
                             daemon=True),
        ]
        for thread in self._threads:
            thread.start()
        self.log.info(
            "bridge running: %s -> %s, %d Hz, packet every %.1f ms "
            "(on_underrun=%s)",
            self.reader.cfg.port, self.writer.sink.description,
            self.config.sample_rate,
            1000.0 * CHANNEL_SIZE / self.config.sample_rate,
            self.config.on_underrun,
        )

        exit_code = 0
        while not self.stop_event.is_set():
            for thread in self._threads:
                if not thread.is_alive():
                    self.log.error("worker thread %s exited unexpectedly", thread.name)
                    exit_code = 1
                    self.stop_event.set()
                    break
            self.stop_event.wait(0.5)

        for thread in self._threads:
            thread.join(timeout=5.0)
        self.writer.close()
        self.log.info("shutdown complete")
        return exit_code

    def request_stop(self) -> None:
        self.stop_event.set()
