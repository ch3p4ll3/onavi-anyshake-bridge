"""Timing scheduler (fake clock), ring buffer and underrun policies."""

from __future__ import annotations

import logging
import threading
import time

import pytest

from helpers import FakeClock
from onavi_anyshake_bridge.bridge import (
    OutputWriter,
    PacketPacer,
    RateLimitedLog,
    RingBuffer,
    Stats,
)
from onavi_anyshake_bridge.anyshake import PACKET_SIZE, PacketParser
from onavi_anyshake_bridge.config import validate
from onavi_anyshake_bridge.onavi import Counters, Sample

# --------------------------------------------------------------------------- #
# PacketPacer: absolute deadlines, no cumulative drift
# --------------------------------------------------------------------------- #

def test_pacer_has_no_cumulative_drift(fake_clock: FakeClock):
    """Even with a sleep() that always overshoots by 5 ms, 100 slots take
    99 intervals (+ one overshoot), not 100 * (interval + overshoot)."""
    interval = 0.05
    fake_clock.overshoot = 0.005
    stats = Stats(clock=fake_clock)
    pacer = PacketPacer(interval, clock=fake_clock, sleep=fake_clock.sleep,
                        stats=stats)
    pacer.start()

    sends = [pacer.wait() for _ in range(100)]

    expected = 99 * interval + 0.005
    assert fake_clock.now == pytest.approx(expected, abs=1e-9)
    # The cumulative-drift failure mode this guards against:
    assert fake_clock.now != pytest.approx(100 * (interval + 0.005), abs=1e-6)
    # Sends are monotonic and never closer than one interval (no bursts).
    assert all(b - a >= interval - 1e-9 for a, b in zip(sends, sends[1:]))


def test_pacer_slots_advance_by_one_per_wait(fake_clock: FakeClock):
    pacer = PacketPacer(0.1, clock=fake_clock, sleep=fake_clock.sleep)
    pacer.start()
    for _ in range(7):
        pacer.wait()
    assert pacer.slots == 7
    assert fake_clock.now == pytest.approx(6 * 0.1, abs=1e-9)  # slot 0 is due at t0


def test_pacer_skips_missed_slots_instead_of_bursting(fake_clock: FakeClock):
    """After a 1 s stall the schedule resumes on the grid: the next two sends
    are one interval apart (a naive loop would fire the whole backlog at
    once)."""
    stats = Stats(clock=fake_clock)
    pacer = PacketPacer(0.05, clock=fake_clock, sleep=fake_clock.sleep,
                        stats=stats)
    pacer.start()

    t0 = pacer.wait()
    fake_clock.advance(1.0)          # stall: consumer blocked, clock jumps
    t1 = pacer.wait()
    t2 = pacer.wait()
    t3 = pacer.wait()

    assert t0 == 0.0
    assert t1 == pytest.approx(1.0)
    assert t2 - t1 >= 0.05 - 1e-9    # NOT an immediate second send
    assert t3 - t2 >= 0.05 - 1e-9
    assert stats.get("schedule_overruns") >= 15


def test_pacer_uses_injected_sleep_duration(fake_clock: FakeClock):
    fake_clock.now = 100.0
    pacer = PacketPacer(0.02, clock=fake_clock, sleep=fake_clock.sleep)
    pacer.start(at=100.0)
    pacer.wait()
    pacer.wait()
    assert fake_clock.sleeps == [pytest.approx(0.02)]


def test_pacer_rejects_bad_interval():
    with pytest.raises(ValueError, match="interval"):
        PacketPacer(0)


# --------------------------------------------------------------------------- #
# RingBuffer
# --------------------------------------------------------------------------- #

def _sample(i: int) -> Sample:
    return Sample(x=i, y=-i, z=i * 2, resolution=16, timestamp=float(i))


def test_ring_buffer_basics():
    ring = RingBuffer(5)
    ring.put_many([_sample(1), _sample(2)])
    assert len(ring) == 2
    taken = ring.take(3)
    assert [s.x for s in taken] == [1, 2]      # take() returns what is there
    assert len(ring) == 0
    assert ring.take(5) == []


def test_ring_buffer_overflow_drops_oldest_and_counts():
    stats = Stats()
    ring = RingBuffer(5, stats=stats)
    ring.put_many([_sample(i) for i in range(1, 4)])    # 1 2 3
    ring.put_many([_sample(i) for i in range(4, 8)])    # 4 5 6 7 -> drops 1,2
    assert len(ring) == 5
    assert [s.x for s in ring.take(5)] == [3, 4, 5, 6, 7]
    assert stats.get("ring_overruns") == 2
    assert stats.get("samples_in") == 7


def test_ring_buffer_rejects_tiny_capacity():
    with pytest.raises(ValueError, match="at least"):
        RingBuffer(4)


# --------------------------------------------------------------------------- #
# Rate-limited warnings
# --------------------------------------------------------------------------- #

def test_rate_limited_log_reports_suppressed(fake_clock: FakeClock, caplog):
    logger = logging.getLogger("test.ratelimited")
    limiter = RateLimitedLog(logger, interval=5.0, clock=fake_clock)
    with caplog.at_level(logging.WARNING, logger="test.ratelimited"):
        limiter.warn("k", "something broke: %d", 1)
        limiter.warn("k", "something broke: %d", 2)   # suppressed
        limiter.warn("k", "something broke: %d", 3)   # suppressed
        fake_clock.advance(6.0)
        limiter.warn("k", "something broke: %d", 4)
    messages = [r.getMessage() for r in caplog.records]
    assert messages == ["something broke: 1", "something broke: 4 [+2 suppressed]"]


# --------------------------------------------------------------------------- #
# OutputWriter underrun policies (real clock, short interval)
# --------------------------------------------------------------------------- #

class FakeSink:
    description = "fake-sink"

    def __init__(self) -> None:
        self.packets: list[bytes] = []
        self.opened = False
        self.closed = 0

    def open(self) -> None:
        self.opened = True

    def write(self, data: bytes) -> None:
        assert len(data) == PACKET_SIZE
        self.packets.append(bytes(data))

    def close(self) -> None:
        self.closed += 1


def writer_cfg(on_underrun: str):
    return validate({
        "sensor": {"port": "/dev/fake", "baudrate": 115200,
                   "resolution": 16, "checksum": "sum8_data",
                   "axis_map": {"Z": {"axis": "Z"},
                                "E": {"axis": "X"},
                                "N": {"axis": "Y"}}},
        "sample_rate": 100,
        "output": {"port": "/dev/fake-out", "baudrate": 115200},
        "on_underrun": on_underrun,
    }, check_ports=False)


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _start_writer(cfg, prefill):
    stats = Stats()
    ring = RingBuffer(max(2 * cfg.sample_rate, 20), stats=stats)
    ring.put_many(prefill)
    sink = FakeSink()
    stop = threading.Event()
    writer = OutputWriter(cfg, ring, stats, stop, sink=sink)
    thread = threading.Thread(target=writer.run, daemon=True)
    return writer, thread, sink, stats, stop


def test_writer_drop_packet_never_invents_samples():
    cfg = writer_cfg("drop_packet")
    prefill = [_sample(i) for i in range(10)]     # exactly two packets' worth
    writer, thread, sink, stats, stop = _start_writer(cfg, prefill)
    thread.start()

    assert _wait_until(lambda: stats.get("underruns") >= 1)
    time.sleep(0.15)                              # let a few more slots pass
    stop.set()
    thread.join(timeout=3.0)

    # Two full packets from the 10 buffered samples, nothing fabricated.
    assert len(sink.packets) == 2
    assert stats.get("packets_sent") == 2
    assert stats.get("packets_dropped") >= 1
    assert stats.get("samples_repeated") == 0

    first, second = (PacketParser.unpack(p) for p in sink.packets)
    assert first[0] == [s.z for s in prefill[:5]]   # Z channel, in order
    assert second[0] == [s.z for s in prefill[5:]]


def test_writer_repeat_last_keeps_cadence():
    cfg = writer_cfg("repeat_last")
    prefill = [_sample(i) for i in range(10)]     # z values 0,2,...,18
    writer, thread, sink, stats, stop = _start_writer(cfg, prefill)
    thread.start()

    assert _wait_until(lambda: len(sink.packets) >= 4)
    stop.set()
    thread.join(timeout=3.0)

    assert stats.get("underruns") >= 1
    assert stats.get("samples_repeated") >= 1
    assert stats.get("packets_dropped") == 0
    # After the buffer drained, every channel repeats the last real sample.
    last_z = PacketParser.unpack(sink.packets[-1])[0]
    assert last_z == [prefill[-1].z] * 5
    assert sink.opened is True
    assert writer.close is not None


def test_writer_reopens_sink_after_write_failure():
    class FlakySink(FakeSink):
        def __init__(self) -> None:
            super().__init__()
            self.fail_next = 1

        def write(self, data: bytes) -> None:
            if self.fail_next > 0:
                self.fail_next -= 1
                from onavi_anyshake_bridge.anyshake import OutputError
                raise OutputError("device unplugged")
            super().write(data)

    cfg = writer_cfg("drop_packet")
    stats = Stats()
    ring = RingBuffer(50, stats=stats)
    ring.put_many([_sample(i) for i in range(100)])
    sink = FlakySink()
    stop = threading.Event()
    writer = OutputWriter(cfg, ring, stats, stop, sink=sink)
    thread = threading.Thread(target=writer.run, daemon=True)
    thread.start()

    assert _wait_until(lambda: stats.get("output_disconnects") >= 1)
    assert _wait_until(lambda: len(sink.packets) >= 1)
    stop.set()
    thread.join(timeout=3.0)

    assert stats.get("output_disconnects") >= 1
    assert sink.closed >= 1                       # broken sink was closed
    assert len(sink.packets) >= 1                 # data resumed afterwards
