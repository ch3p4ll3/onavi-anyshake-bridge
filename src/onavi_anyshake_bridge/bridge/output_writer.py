"""Packet delivery thread with reconnect and backoff."""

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
from .packet_pacer import PacketPacer

class OutputWriter:
    """Turns buffered samples into 66-byte packets on an absolute schedule."""

    def __init__(self, config: Config, ring: RingBuffer, stats: Stats,
                 stop_event: threading.Event, *,
                 logger: logging.Logger | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Any] | None = None,
                 sink: Any = None) -> None:
        self.config = config
        self.ring = ring
        self.stats = stats
        self.stop_event = stop_event
        self.log = logger or log
        self.clock = clock
        self._sleep = sleep
        self.sink = sink if sink is not None else create_output_sink(config.output,
                                                                    log=self.log)
        self._sink_open = False
        self._warn = RateLimitedLog(self.log, clock=clock)

    # -- sink lifecycle ----------------------------------------------------- #

    def open_initial(self) -> None:
        """Fail fast at startup if the output transport cannot be opened."""
        try:
            self.sink.open()
        except OutputError as exc:
            raise OnaviError(str(exc)) from exc
        self._sink_open = True

    def close(self) -> None:
        if self._sink_open:
            self._sink_open = False
            try:
                self.sink.close()
            except Exception:  # noqa: BLE001 - best effort shutdown
                pass

    def _ensure_open(self, backoff: float) -> bool:
        """Re-open with exponential backoff; returns False when stopping."""
        delay = backoff
        while not self.stop_event.is_set():
            try:
                self.sink.open()
                self._sink_open = True
                self.log.info("output %s reconnected", self.sink.description)
                return True
            except OutputError as exc:
                self.stats.inc("output_reconnect_attempts")
                self.log.error("cannot open output %s: %s; retrying in %.1fs",
                               self.sink.description, exc, delay)
                if self.stop_event.wait(delay):
                    return False
                delay = min(delay * 2, 30.0)
        return False

    # -- main loop ---------------------------------------------------------- #

    def run(self) -> None:
        config = self.config
        interval = CHANNEL_SIZE / config.sample_rate
        pacer = PacketPacer(
            interval,
            clock=self.clock,
            sleep=self._sleep if self._sleep is not None
            else (lambda seconds: self.stop_event.wait(seconds)),
            stats=self.stats,
        )

        # Warm up: wait for two packets' worth of fresh samples so the very
        # first slot does not underrun (probe samples are intentionally not
        # reused -- the ring starts empty after the probe).
        while not self.stop_event.is_set() and len(self.ring) < 2 * CHANNEL_SIZE:
            if self.stop_event.wait(0.005):
                return
        pacer.start()

        axis_map = config.sensor.axis_map
        last_sample: Sample | None = None
        backoff = 0.5

        try:
            while not self.stop_event.is_set():
                pacer.wait()
                if self.stop_event.is_set():
                    break

                samples = self.ring.take(CHANNEL_SIZE)
                if len(samples) < CHANNEL_SIZE:
                    self.stats.inc("underruns")
                    missing = CHANNEL_SIZE - len(samples)
                    if (config.on_underrun == "repeat_last"
                            and last_sample is not None):
                        samples = list(samples) + [last_sample] * missing
                        self.stats.inc("samples_repeated", missing)
                        self._warn.warn(
                            "underrun",
                            "underrun: %d of %d samples missing; on_underrun="
                            "repeat_last filled with the last sample",
                            missing, CHANNEL_SIZE,
                        )
                    else:
                        self.stats.inc("packets_dropped")
                        self._warn.warn(
                            "underrun",
                            "underrun: only %d of %d samples buffered; "
                            "on_underrun=drop_packet -- packet skipped "
                            "(Observer will see one long gap)",
                            len(samples), CHANNEL_SIZE,
                        )
                        continue

                mapped = [map_sample(sample, axis_map) for sample in samples]
                packet = build_packet(
                    [m[0] for m in mapped],
                    [m[1] for m in mapped],
                    [m[2] for m in mapped],
                )

                if not self._sink_open and not self._ensure_open(backoff):
                    break
                try:
                    delivered = self.sink.write(packet)
                except OutputError as exc:
                    self.stats.inc("output_disconnects")
                    self.stats.inc("packets_dropped")
                    self._warn.warn(
                        "output_write",
                        "output write failed: %s; reconnecting and dropping "
                        "this packet", exc,
                    )
                    self.close()
                    backoff = 0.5
                    continue

                backoff = 0.5
                # A TCP sink returns False when no client is connected: the
                # packet was produced but nobody received it.
                if delivered is False:
                    self.stats.inc("packets_dropped")
                else:
                    self.stats.inc("packets_sent")
                last_sample = samples[-1]
        finally:
            self.close()
