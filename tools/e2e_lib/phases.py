"""The three end-to-end test phases."""

from __future__ import annotations

import signal
import time
from pathlib import Path

from onavi_anyshake_bridge.anyshake import PacketParser  # noqa: E402

from .constants import SAMPLE_RATE
from .constants import PACKET_INTERVAL
from .constants import RUN_SECONDS
from .constants import RATE_TOLERANCE
from .check import Check
from .helpers import write_config
from .helpers import start_sim
from .helpers import start_bridge
from .helpers import wait_for_symlink
from .helpers import collect_packets
from .helpers import free_port
from .helpers import wait_for_tcp
from .helpers import collect_tcp_packets

def phase_happy_path(check: Check, tmp: Path) -> None:
    print("\nphase 1: fake sensor -> bridge -> valid v1 packets")
    sim, sensor_path = start_sim(tmp, resolution=16, checksum="sum8_data",
                                 rate=200, garbage=0.05)
    output_path = tmp / "v1-out"
    config = tmp / "config.yml"
    write_config(config, sensor_port=str(sensor_path),
                 output_port=str(output_path))
    log_file = tmp / "bridge.log"
    bridge = start_bridge(config, log_file)
    try:
        if not check.that(wait_for_symlink(output_path),
                          "bridge created the output pty symlink"):
            return

        packets, reads = collect_packets(output_path, seconds=RUN_SECONDS)
        check.that(len(packets) >= int(RUN_SECONDS / PACKET_INTERVAL * 0.8),
                   f"received a plausible number of packets "
                   f"({len(packets)} >= ~{int(RUN_SECONDS / PACKET_INTERVAL * 0.8)})",
                   f"got {len(packets)}")

        # Packet rate from read timestamps (5 samples per packet).
        if len(reads) >= 4:
            span = reads[-1][0] - reads[0][0]
            observed = (len(packets) - 1) * PACKET_INTERVAL / span if span > 0 else 0
            check.that(abs(observed - 1.0) <= RATE_TOLERANCE,
                       f"packet cadence matches {SAMPLE_RATE} Hz "
                       f"(observed {observed:.2f}x nominal)",
                       f"span={span:.2f}s packets={len(packets)}")
        else:
            check.that(False, "enough reads to measure cadence",
                       f"only {len(reads)} reads")

        # Every packet must be structurally valid (parser already enforces
        # header/checksums/padding; re-verify independently here).
        bad = [p for p in packets
               if len(p) != 66 or p[:2] != b"\xfc\x1b" or p[65] != 0]
        check.that(not bad, f"all {len(packets)} packets are 66 bytes with "
                            "FC 1B header and zero padding",
                   f"{len(bad)} malformed")

        if packets:
            unpacked = [PacketParser.unpack(p) for p in packets]
            z_all = [v for zs, _, _ in unpacked for v in zs]
            e_all = [v for _, es, _ in unpacked for v in es]
            n_all = [v for _, _, ns in unpacked for v in ns]
            z, e, n = unpacked[len(unpacked) // 2]

            check.that(len(z) == len(e) == len(n) == 5,
                       "each packet carries 5 samples per channel")
            # Axis mapping: X->E (offset +2*amp), Y->N (offset -1.5*amp),
            # Z->Z (offset 0) around midscale 0 signed counts.  DC is averaged
            # over the whole run so the sine cancels out.
            amp = (1 << 15) // 8
            e_dc = sum(e_all) / len(e_all)
            n_dc = sum(n_all) / len(n_all)
            z_dc = sum(z_all) / len(z_all)
            check.that(abs(e_dc - 2 * amp) <= amp / 2,
                       f"CHANNEL_E follows sensor X (dc={e_dc:.0f}, "
                       f"expect ~{2 * amp})", f"e_dc={e_dc}")
            check.that(abs(n_dc + 1.5 * amp) <= amp / 2,
                       f"CHANNEL_N follows sensor Y (dc={n_dc:.0f}, "
                       f"expect ~{-1.5 * amp})", f"n_dc={n_dc}")
            check.that(abs(z_dc) <= amp / 2,
                       f"CHANNEL_Z follows sensor Z (dc={z_dc:.0f}, expect ~0)",
                       f"z_dc={z_dc}")
            # The run spans several 1 Hz cycles: each channel must swing by
            # (close to) the full programmed amplitude, 2*amp peak-to-peak.
            e_range = max(e_all) - min(e_all)
            check.that(e_range > 1.5 * amp,
                       f"CHANNEL_E carries a swinging waveform "
                       f"(range={e_range} > {1.5 * amp})",
                       f"range={e_range}")

        # Shutdown cleanliness.
        bridge.send_signal(signal.SIGTERM)
        rc = bridge.wait(timeout=15)
        check.that(rc == 0, f"clean SIGTERM shutdown (exit={rc})",
                   f"exit={rc} log={log_file}")
        log_text = log_file.read_text(encoding="utf-8")
        check.that("shutdown complete" in log_text,
                   "bridge logged 'shutdown complete'")
        check.that("stats:" in log_text, "bridge logged periodic stats")
    finally:
        if bridge.poll() is None:
            bridge.kill()
            bridge.wait()
        if sim.poll() is None:
            sim.terminate()
            sim.wait(timeout=5)


def phase_rate_failure(check: Check, tmp: Path) -> None:
    print("\nphase 2: bridge refuses to start when the sensor is too slow")
    # Sensor can only produce 10 distinct samples/s; we ask for 100 Hz.
    sim, sensor_path = start_sim(tmp, resolution=16, checksum="sum8_data",
                                 rate=200, max_rate=10)
    output_path = tmp / "v1-out-2"
    config = tmp / "config-rate.yml"
    write_config(config, sensor_port=str(sensor_path),
                 output_port=str(output_path), probe_seconds=1.5)
    log_file = tmp / "bridge-rate.log"
    bridge = start_bridge(config, log_file)
    try:
        rc = bridge.wait(timeout=30)
        log_text = log_file.read_text(encoding="utf-8")
        check.that(rc == 2, f"bridge exited with code 2 (got {rc})")
        check.that("cannot deliver the configured sample rate" in log_text,
                   "startup error names the rate problem",
                   log_text[-400:])
        check.that(not output_path.is_symlink(),
                   "no output pty was created for the failed run")
    finally:
        if bridge.poll() is None:
            bridge.kill()
            bridge.wait()
        if sim.poll() is None:
            sim.terminate()
            sim.wait(timeout=5)


def phase_tcp_output(check: Check, tmp: Path) -> None:
    print("\nphase 4: fake sensor -> bridge -> direct TCP v1 stream")
    sim, sensor_path = start_sim(tmp, resolution=16, checksum="sum8_data",
                                 rate=200, garbage=0.05)
    port = free_port()
    config = tmp / "config-tcp.yml"
    write_config(config, sensor_port=str(sensor_path),
                 output_port=f"127.0.0.1:{port}", transport="tcp",
                 probe_seconds=1.5)
    log_file = tmp / "bridge-tcp.log"
    bridge = start_bridge(config, log_file)
    client = None
    try:
        try:
            client = wait_for_tcp(port)
        except RuntimeError as exc:
            check.that(False, "bridge opened its TCP listener", str(exc))
            return
        check.that(True, "bridge opened its TCP listener")

        packets = collect_tcp_packets(client, seconds=4.0)
        expected = int(4.0 / PACKET_INTERVAL * 0.8)
        check.that(len(packets) >= expected,
                   f"TCP stream carried a plausible packet count "
                   f"({len(packets)} >= {expected})", f"got {len(packets)}")
        bad = [p for p in packets
               if len(p) != 66 or p[:2] != b"\xfc\x1b" or p[65] != 0]
        check.that(not bad, f"all {len(packets)} TCP packets are valid v1 frames",
                   f"{len(bad)} malformed")

        time.sleep(0.2)
        log_text = log_file.read_text(encoding="utf-8")
        check.that("output TCP listener" in log_text,
                   "bridge logged the direct TCP listener", log_text[-400:])
        check.that("pty" not in log_text.lower(),
                   "no pty was created in TCP mode", log_text[-400:])

        bridge.send_signal(signal.SIGTERM)
        rc = bridge.wait(timeout=15)
        check.that(rc == 0, f"clean SIGTERM shutdown in TCP mode (exit={rc})",
                   f"exit={rc} log={log_file}")
        check.that("shutdown complete" in log_file.read_text(encoding="utf-8"),
                   "TCP-mode bridge logged 'shutdown complete'")
    finally:
        if client is not None:
            client.close()
        if bridge.poll() is None:
            bridge.kill()
            bridge.wait()
        if sim.poll() is None:
            sim.terminate()
            sim.wait(timeout=5)


def phase_garbage_resync(check: Check, tmp: Path) -> None:
    print("\nphase 3: garbage on the sensor link does not corrupt output")
    sim, sensor_path = start_sim(tmp, resolution=16, checksum="sum8_frame",
                                 rate=200, garbage=0.4)
    output_path = tmp / "v1-out-3"
    config = tmp / "config-garbage.yml"
    write_config(config, sensor_port=str(sensor_path),
                 output_port=str(output_path), probe_seconds=2.0)
    log_file = tmp / "bridge-garbage.log"
    bridge = start_bridge(config, log_file)
    try:
        if not check.that(wait_for_symlink(output_path),
                          "bridge survived garbage and created its output"):
            return
        packets, _ = collect_packets(output_path, seconds=4.0)
        # Checksum auto-detect must have pinned sum8_frame for this sim.
        log_text = ""
        check.that(len(packets) >= 40,
                   f"packets still flow through garbage ({len(packets)})",
                   f"got {len(packets)}")
        time.sleep(0.2)
        log_text = log_file.read_text(encoding="utf-8")
        check.that("sum8_frame" in log_text,
                   "checksum auto-detect pinned sum8_frame", log_text[-400:])
        bridge.send_signal(signal.SIGTERM)
        bridge.wait(timeout=15)
    finally:
        if bridge.poll() is None:
            bridge.kill()
            bridge.wait()
        if sim.poll() is None:
            sim.terminate()
            sim.wait(timeout=5)
