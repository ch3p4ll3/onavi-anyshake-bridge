"""Subprocess and pty helpers for the E2E check."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from onavi_anyshake_bridge.anyshake import PacketParser  # noqa: E402

from .constants import ROOT
from .constants import SRC
from .constants import SIM
from .constants import BRIDGE_ARGS
from .constants import SAMPLE_RATE
from .constants import RUN_SECONDS

def write_config(path: Path, *, sensor_port: str, output_port: str,
                 sample_rate: int = SAMPLE_RATE, probe_seconds: float = 2.0,
                 axis_map: dict[str, dict] | None = None,
                 transport: str | None = None) -> None:
    axis_map = axis_map or {
        "N": {"axis": "Y", "invert": False},
        "E": {"axis": "X", "invert": False},
        "Z": {"axis": "Z", "invert": False},
    }
    lines = [
        "sensor:",
        f"  port: {sensor_port}",
        "  baudrate: 115200",
        "  resolution: auto",
        "  checksum: auto",
        "  axis_map:",
    ]
    for channel in ("N", "E", "Z"):
        entry = axis_map[channel]
        inv = "true" if entry["invert"] else "false"
        lines.append(f"    {channel}: {{axis: {entry['axis']}, invert: {inv}}}")
    lines += [
        f"  probe_seconds: {probe_seconds}",
        "  startup_timeout: 10.0",
        f"sample_rate: {sample_rate}",
        "output:",
        f"  port: {output_port}",
        "  baudrate: 115200",
        *([] if transport else ["  create_pty: true"]),
        *([f"  transport: {transport}"] if transport else []),
        "on_underrun: drop_packet",
        "logging:",
        "  level: INFO",
        "  stats_interval: 2.0",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def start_sim(tmp: Path, **kwargs) -> tuple[subprocess.Popen, Path]:
    sensor_path = tmp / "fake-onavi"
    cmd = [sys.executable, str(SIM), "--path", str(sensor_path),
           "--quiet", "--duration", str(RUN_SECONDS + 30)]
    for key, value in kwargs.items():
        flag = "--" + key.replace("_", "-")
        if value is True:
            cmd.append(flag)
        else:
            cmd += [flag, str(value)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if sensor_path.is_symlink():
            break
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"sim exited early ({proc.returncode}): {out}")
        time.sleep(0.02)
    else:
        raise RuntimeError("sim did not create its pty symlink")
    return proc, sensor_path


def start_bridge(config: Path, log_file: Path) -> subprocess.Popen:
    env = dict(os.environ, PYTHONPATH=str(SRC))
    log = open(log_file, "w", encoding="utf-8")
    return subprocess.Popen(
        BRIDGE_ARGS + ["--config", str(config)],
        stdout=log, stderr=subprocess.STDOUT, text=True, env=env,
        cwd=str(ROOT),
    )


def wait_for_symlink(path: Path, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_symlink():
            return True
        time.sleep(0.02)
    return False


def collect_packets(output_path: Path, *, seconds: float,
                    stop_when=None) -> tuple[list[bytes], list[tuple[float, int]]]:
    """Open the output pty as a consumer; return packets and (time, size) reads."""
    deadline = time.monotonic() + seconds
    fd = os.open(output_path, os.O_RDONLY | os.O_NONBLOCK)
    parser = PacketParser()
    packets: list[bytes] = []
    reads: list[tuple[float, int]] = []
    try:
        while time.monotonic() < deadline:
            if stop_when is not None and stop_when():
                break
            try:
                data = os.read(fd, 4096)
            except BlockingIOError:
                time.sleep(0.01)
                continue
            if data:
                reads.append((time.monotonic(), len(data)))
                packets.extend(parser.feed(data))
    finally:
        os.close(fd)
    return packets, reads


def free_port() -> int:
    """Pick a currently unused localhost TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def wait_for_tcp(port: int, timeout: float = 10.0) -> socket.socket:
    """Connect to a listener that starts only after the sensor probe."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return socket.create_connection(("127.0.0.1", port), timeout=1.0)
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"bridge TCP listener on port {port} never appeared")


def collect_tcp_packets(client: socket.socket, *, seconds: float) -> list[bytes]:
    """Read and parse v1 packets from the bridge's direct TCP stream."""
    parser = PacketParser()
    packets: list[bytes] = []
    client.settimeout(0.2)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            data = client.recv(4096)
        except socket.timeout:
            continue
        if not data:
            break
        packets.extend(parser.feed(data))
    return packets
