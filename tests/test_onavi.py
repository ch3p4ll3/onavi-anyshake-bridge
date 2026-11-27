"""ONAVI frame parsing, conversion, axis mapping and the sensor reader."""

from __future__ import annotations

import logging
import threading
import time

import pytest
import serial

from helpers import FakeSerial, make_frame
from onavi_anyshake_bridge.config import AxisMapping, SensorConfig
from onavi_anyshake_bridge.onavi import (
    CHECKSUM_CANDIDATES,
    FRAME_LEN,
    Counters,
    FrameParser,
    OnaviError,
    Sample,
    SensorReader,
    check_rate,
    checksum_ok,
    map_sample,
    matched_checksum_modes,
    parse_axis_map_cli,
    to_signed,
)

AXIS_MAP = {
    "Z": AxisMapping("Z"),
    "E": AxisMapping("X"),
    "N": AxisMapping("Y"),
}

logger = logging.getLogger("test.onavi")
logging.basicConfig(level=logging.DEBUG)


def kinds(events):
    return [event.kind for event in events]


# --------------------------------------------------------------------------- #
# Conversion
# --------------------------------------------------------------------------- #

def test_to_signed_16bit_matches_datasheet_formula():
    # datasheet: (raw - 32768) * factor -- the signed count is raw - 32768.
    assert to_signed(0, 16) == -32768
    assert to_signed(32768, 16) == 0          # 0 g (wire bytes 80 00)
    assert to_signed(45874, 16) == 13106      # +1 g (wire bytes B3 32)
    assert to_signed(65535, 16) == 32767


def test_to_signed_12bit_inferred_midscale():
    assert to_signed(0, 12) == -2048
    assert to_signed(2048, 12) == 0
    assert to_signed(4095, 12) == 2047


def test_to_signed_rejects_bad_input():
    with pytest.raises(OnaviError, match="unsupported resolution"):
        to_signed(100, 24)
    with pytest.raises(OnaviError, match="out of range"):
        to_signed(65536, 16)
    with pytest.raises(OnaviError, match="out of range"):
        to_signed(4096, 12)


# --------------------------------------------------------------------------- #
# Checksums
# --------------------------------------------------------------------------- #

def test_checksum_modes_and_candidates():
    data_frame = make_frame(b"##", x=1, y=2, z=3, mode="sum8_data")
    frame_frame = make_frame(b"##", x=1, y=2, z=3, mode="sum8_frame")
    assert checksum_ok(data_frame, "sum8_data")
    assert not checksum_ok(data_frame, "sum8_frame")   # prefix sum != 0
    assert checksum_ok(frame_frame, "sum8_frame")
    assert matched_checksum_modes(data_frame) == ("sum8_data",)
    assert checksum_ok(data_frame, "none")             # 'none' never rejects
    with pytest.raises(ValueError):
        checksum_ok(data_frame, "md5")
    with pytest.raises(ValueError):
        checksum_ok(b"\x00", "none")


# --------------------------------------------------------------------------- #
# Frame parser
# --------------------------------------------------------------------------- #

def test_parser_valid_frame():
    frame = make_frame(b"##", x=32768, y=45874, z=0)
    events = FrameParser().feed(frame)
    assert kinds(events) == ["frame"]
    raw = events[0].frame
    assert (raw.x, raw.y, raw.z) == (32768, 45874, 0)
    assert raw.resolution == 16 and raw.prefix == b"##"
    assert events[0].matched == ("sum8_data",)


def test_parser_detects_12_bit_prefix():
    events = FrameParser().feed(make_frame(b"**", x=2048, y=10, z=4095))
    assert kinds(events) == ["frame"]
    assert events[0].frame.resolution == 12


def test_parser_bad_checksum_in_fixed_mode():
    frame = make_frame(b"##", x=1, y=2, z=3, corrupt=True)
    parser = FrameParser(checksum_mode="sum8_data")
    events = parser.feed(frame)
    assert kinds(events) == ["bad_checksum"]
    assert parser.stats.get("bad_checksum") == 1
    assert parser.stats.get("frames_ok") == 0


def test_parser_auto_checksum_accepts_but_counts_matches():
    good = make_frame(b"##", mode="sum8_data")
    bad = make_frame(b"##", mode="sum8_data", corrupt=True)
    parser = FrameParser(checksum_mode="auto")
    parser.feed(good + bad)
    assert parser.stats.get("frames_ok") == 2
    assert parser.stats.get("cksum_match_sum8_data") == 1
    assert parser.stats.get("cksum_match_sum8_frame") == 0
    assert parser.stats.get("bad_checksum") == 0


def test_parser_truncated_flush_then_resync():
    frame = make_frame(b"##", x=10, y=20, z=30)
    parser = FrameParser()
    assert parser.feed(frame[:6]) == []          # still waiting for bytes
    assert kinds(parser.flush()) == ["truncated"]
    assert parser.stats.get("bad_length") == 1
    # The truncated attempt must not poison the next (valid) frame.
    events = parser.feed(b"\x00\xff" + frame)
    assert "frame" in kinds(events)
    good = [e for e in events if e.kind == "frame"][0].frame
    assert (good.x, good.y, good.z) == (10, 20, 30)


def test_parser_garbage_resync():
    frame = make_frame(b"##", x=5, y=6, z=7)
    parser = FrameParser()
    events = parser.feed(b"\x00\x01\x02\x99ABC" + frame + b"!")
    assert kinds(events) == ["garbage", "frame", "garbage"]
    assert parser.stats.get("garbage_bytes") == 7 + 1    # leading 7, trailing "!"
    assert parser.stats.get("frames_ok") == 1
    assert parser.pending == 0


def test_parser_garbage_containing_prefix_lookalike():
    # 0x23 followed by something else must not start a frame.
    parser = FrameParser()
    events = parser.feed(b"\x23\x41\x23\x42" + make_frame(b"##"))
    assert "frame" in kinds(events)
    assert parser.stats.get("frames_ok") == 1


def test_parser_byte_by_byte_feed():
    frame = make_frame(b"##", x=1111, y=2222, z=3333)
    parser = FrameParser()
    events = []
    for byte in frame:
        events += parser.feed(bytes([byte]))
    assert kinds(events) == ["frame"]
    assert events[0].frame.x == 1111


def test_parser_24_bit_prefix_is_refused_not_guessed():
    parser = FrameParser()
    events = parser.feed(make_frame(b"$$", x=1, y=2, z=3))
    assert kinds(events) == ["unsupported_24"]
    assert parser.stats.get("unsupported_24") == 1


def test_parser_fixed_resolution_drops_foreign_prefix():
    parser = FrameParser(resolution=16, checksum_mode="auto")
    events = parser.feed(make_frame(b"**"))
    assert kinds(events) == ["bad_prefix"]
    assert parser.stats.get("bad_prefix") == 1
    assert kinds(parser.feed(make_frame(b"##"))) == ["frame"]


def test_parser_rejects_invalid_constructor_args():
    with pytest.raises(ValueError, match="resolution"):
        FrameParser(resolution=8)
    with pytest.raises(ValueError, match="checksum"):
        FrameParser(checksum_mode="crc32")


def test_parser_bytes_needed_progresses():
    parser = FrameParser()
    assert parser.bytes_needed == 1
    parser.feed(b"#")
    assert parser.bytes_needed == 1              # no prefix pair yet
    parser.feed(b"#")
    assert parser.bytes_needed == FRAME_LEN - 2  # waiting for 7 more


# --------------------------------------------------------------------------- #
# Axis mapping
# --------------------------------------------------------------------------- #

def test_map_sample_default_mapping():
    sample = Sample(x=100, y=-200, z=13106, resolution=16, timestamp=0.0)
    assert map_sample(sample, AXIS_MAP) == (13106, 100, -200)  # (Z, E, N)


def test_map_sample_invert():
    inverted = {
        "Z": AxisMapping("Z", invert=True),
        "E": AxisMapping("X", invert=True),
        "N": AxisMapping("Y", invert=False),
    }
    sample = Sample(x=100, y=-200, z=13106, resolution=16, timestamp=0.0)
    assert map_sample(sample, inverted) == (-13106, -100, -200)


def test_parse_axis_map_cli():
    assert parse_axis_map_cli("N=Y,E=X,Z=Z") == {
        "N": {"axis": "Y", "invert": False},
        "E": {"axis": "X", "invert": False},
        "Z": {"axis": "Z", "invert": False},
    }
    assert parse_axis_map_cli("N=!y, E = x , Z=z")["N"] == {"axis": "Y",
                                                            "invert": True}
    with pytest.raises(ValueError):
        parse_axis_map_cli("N->Y")
    with pytest.raises(ValueError):
        parse_axis_map_cli(" , ")


# --------------------------------------------------------------------------- #
# SensorReader against a fake serial port
# --------------------------------------------------------------------------- #

def make_reader(responder, *, sample_rate=100, probe_seconds=0.25,
                resolution="auto", checksum="auto", factory=None,
                on_samples=None, stats=None) -> SensorReader:
    cfg = SensorConfig(port="/dev/fake0", baudrate=115200,
                       resolution=resolution, checksum=checksum,
                       axis_map=AXIS_MAP, probe_seconds=probe_seconds,
                       startup_timeout=2.0)
    if factory is None:
        def factory(**kwargs):  # noqa: F811 - rebuilt per call on purpose
            return FakeSerial(responder, **kwargs)
    return SensorReader(cfg, sample_rate=sample_rate,
                        stats=stats or Counters(), log=logger,
                        serial_factory=factory, on_samples=on_samples)


def test_reader_probe_detects_resolution_and_checksum():
    counter = {"n": 0}

    def responder(_write, fake):
        counter["n"] += 1
        n = counter["n"]
        fake.feed(make_frame(b"##", x=32768 + n, y=32768, z=45874))

    stop = threading.Event()
    reader = make_reader(responder)
    reader.open_with_retry(stop, timeout=2.0)
    try:
        probe = reader.probe(stop)
    finally:
        reader.close()

    assert probe.resolution == 16
    assert probe.checksum_mode == "sum8_data"
    assert probe.frames > 10
    assert probe.duplicates == 0
    assert probe.distinct_rate == pytest.approx(probe.frame_rate, rel=0.05)


def test_reader_probe_picks_sum8_frame_convention():
    def responder(_write, fake):
        fake.feed(make_frame(b"##", x=1, y=2, z=3, mode="sum8_frame"))

    stop = threading.Event()
    reader = make_reader(responder)
    reader.open_with_retry(stop, timeout=2.0)
    try:
        probe = reader.probe(stop)
    finally:
        reader.close()
    assert probe.checksum_mode == "sum8_frame"


def test_reader_probe_falls_back_to_none_when_checksum_never_matches():
    def responder(_write, fake):
        fake.feed(make_frame(b"##", x=1, y=2, z=3, corrupt=True))

    stop = threading.Event()
    reader = make_reader(responder)
    reader.open_with_retry(stop, timeout=2.0)
    try:
        probe = reader.probe(stop)
    finally:
        reader.close()
    assert probe.checksum_mode == "none"


def test_reader_probe_fails_clearly_without_frames():
    stop = threading.Event()
    reader = make_reader(lambda _w, f: f.feed(b"\x00\x01\x02\x03"))
    reader.open_with_retry(stop, timeout=2.0)
    try:
        with pytest.raises(OnaviError, match="no valid ONAVI frames"):
            reader.probe(stop)
    finally:
        reader.close()


def test_reader_probe_rejects_24_bit_sensor():
    def responder(_write, fake):
        fake.feed(make_frame(b"$$", x=1, y=2, z=3))

    stop = threading.Event()
    reader = make_reader(responder)
    reader.open_with_retry(stop, timeout=2.0)
    try:
        with pytest.raises(OnaviError, match="24-bit"):
            reader.probe(stop)
    finally:
        reader.close()


def test_reader_probe_rejects_repeated_duplicates_as_too_slow():
    # Sensor "answers" every poll with the same sample: deliverable distinct
    # rate ~0 Hz, far below the requested 100 Hz.
    def responder(_write, fake):
        fake.feed(make_frame(b"##", x=32768, y=32768, z=45874))

    stop = threading.Event()
    reader = make_reader(responder, probe_seconds=0.3)
    reader.open_with_retry(stop, timeout=2.0)
    try:
        probe = reader.probe(stop)
        with pytest.raises(OnaviError, match="cannot deliver the configured sample rate"):
            check_rate(probe, 100, strict=True)
        assert check_rate(probe, 100, strict=False) is not None
    finally:
        reader.close()


def test_reader_run_delivers_samples_and_stops_cleanly():
    counter = {"n": 0}
    received: list[Sample] = []

    def responder(_write, fake):
        counter["n"] += 1
        fake.feed(make_frame(b"##", x=32768 + counter["n"], y=1, z=2))

    stop = threading.Event()
    reader = make_reader(responder, sample_rate=200, on_samples=received.extend)
    reader.open_with_retry(stop, timeout=2.0)
    thread = threading.Thread(target=reader.run, args=(stop,), daemon=True)
    thread.start()
    deadline = time.monotonic() + 3.0
    while len(received) < 10 and time.monotonic() < deadline:
        time.sleep(0.01)
    stop.set()
    thread.join(timeout=3.0)

    assert len(received) >= 10
    assert all(s.resolution == 16 for s in received)
    assert reader.connected is False      # closed on shutdown


def test_reader_run_reconnects_after_disconnect():
    counter = {"writes": 0}
    made: list[FakeSerial] = []

    def responder(_write, fake):
        counter["writes"] += 1
        if counter["writes"] >= 3:
            raise serial.SerialException("cable yanked")
        fake.feed(make_frame(b"##", x=32768 + counter["writes"], y=0, z=0))

    def factory(**kwargs):
        fake = FakeSerial(responder, **kwargs)
        made.append(fake)
        return fake

    stop = threading.Event()
    received: list[Sample] = []
    reader = make_reader(responder, sample_rate=100,
                         on_samples=received.extend, factory=factory)
    reader.open_with_retry(stop, timeout=2.0)
    thread = threading.Thread(target=reader.run, args=(stop,), daemon=True)
    thread.start()

    deadline = time.monotonic() + 6.0
    while len(made) < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    stop.set()
    thread.join(timeout=3.0)

    assert len(made) >= 2, "reader did not reconnect after a serial error"
    assert made[0].closed is True         # broken port was closed first
    assert reader.stats.get("sensor_disconnects") >= 1


def test_check_rate_passes_when_sensor_keeps_up():
    from onavi_anyshake_bridge.onavi import ProbeResult
    probe = ProbeResult(resolution=16, checksum_mode="sum8_data", frames=100,
                        distinct=99, duplicates=1, elapsed=1.0,
                        garbage_bytes=0, poll_timeouts=0)
    assert check_rate(probe, 100, strict=True) is None


def test_checksum_candidates_are_distinguishable():
    # No valid prefix sums to 0 mod 256, so the two candidates can never both
    # match -- that is what makes 'auto' detection sound.
    for prefix in (b"**", b"##", b"$$"):
        assert sum(prefix) & 0xFF != 0
    assert set(CHECKSUM_CANDIDATES) == {"sum8_data", "sum8_frame"}
