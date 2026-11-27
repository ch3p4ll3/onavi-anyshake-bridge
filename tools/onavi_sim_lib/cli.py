"""Simulator argument parsing and main loop."""

from __future__ import annotations

import argparse
import errno
import os
import select
import sys
import time
from pathlib import Path
from typing import Sequence

from .frames import make_frame
from .waveform import Waveform

def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="onavi_sim.py",
        description="Fake ONAVI-B sensor on a pty (answers '*' polls with "
                    "9-byte frames).",
    )
    parser.add_argument("--path", required=True, metavar="PATH",
                        help="symlink for the pty slave (e.g. /tmp/fake-onavi)")
    parser.add_argument("--resolution", type=int, choices=(12, 16),
                        default=16, help="axis resolution prefix (** or ##)")
    parser.add_argument("--checksum", default="sum8_data",
                        choices=("sum8_data", "sum8_frame", "none"),
                        help="checksum convention of generated frames")
    parser.add_argument("--rate", type=float, default=200.0, metavar="HZ",
                        help="native waveform sample rate (default 200)")
    parser.add_argument("--max-rate", type=float, default=0.0, metavar="HZ",
                        help="cap on *distinct* samples per second "
                             "(0 = unlimited); repeats frames above it")
    parser.add_argument("--garbage", type=float, default=0.0, metavar="P",
                        help="probability of prefixing garbage bytes to a "
                             "reply (0..1)")
    parser.add_argument("--prefix", default=None, choices=("**", "##", "$$"),
                        help="force a frame prefix (default: derive from "
                             "--resolution)")
    parser.add_argument("--duration", type=float, default=0.0, metavar="SECONDS",
                        help="exit after this long (0 = run until killed)")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    path = Path(args.path)
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        print(f"error: {path} exists and is not a symlink", file=sys.stderr)
        return 2

    master, slave = os.openpty()
    # Keep the slave non-blocking-ish attributes sane; raw mode for the consumer
    # side is handled by whoever opens the symlink (the bridge sets its own).
    slave_name = os.ttyname(slave)
    os.symlink(slave_name, path)
    os.close(slave)

    prefix = (args.prefix.encode() if args.prefix
              else {12: b"**", 16: b"##"}[args.resolution])
    wave = Waveform(resolution=args.resolution)
    min_interval = 1.0 / args.max_rate if args.max_rate > 0 else 0.0

    n = 0
    last_distinct = 0.0
    polls = 0
    if not args.quiet:
        print(f"sim: slave at {path} -> {slave_name}, prefix={prefix!r}, "
              f"checksum={args.checksum}, max_rate={args.max_rate or 'inf'}",
              flush=True)

    start = time.monotonic()
    try:
        while True:
            if args.duration and time.monotonic() - start >= args.duration:
                break
            ready, _, _ = select.select([master], [], [], 0.1)
            if not ready:
                continue
            try:
                data = os.read(master, 64)
            except OSError as exc:
                if exc.errno in (errno.EIO, errno.EAGAIN):
                    # Linux: master reads report EIO while nobody has the
                    # slave end open yet (bridge still starting up). Wait.
                    time.sleep(0.02)
                    continue
                break
            for byte in data:
                if byte != 0x2A:            # '*' poll byte
                    continue
                polls += 1
                now = time.monotonic()
                if now - last_distinct >= min_interval:
                    n += 1
                    last_distinct = now
                x, y, z = wave.sample(n, args.rate)
                frame = make_frame(prefix, x, y, z, args.checksum)
                reply = frame
                if args.garbage and (hash((polls, n)) % 1000) / 1000.0 < args.garbage:
                    reply = bytes((0x00, 0x55, 0x99)) + frame
                try:
                    os.write(master, reply)
                except OSError:
                    return 0                # consumer side went away
    except KeyboardInterrupt:
        pass
    finally:
        os.close(master)
        if path.is_symlink() and os.readlink(path) == slave_name:
            path.unlink()
    if not args.quiet:
        print(f"sim: done, {polls} polls, {n} distinct samples", flush=True)
    return 0
