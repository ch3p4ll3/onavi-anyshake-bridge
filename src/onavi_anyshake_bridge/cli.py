"""Command line entry point for the ONAVI-B -> AnyShake Explorer v1 bridge.

Every configuration key is overridable: either through the dedicated flags
below or through the generic ``--set path.to.key=value`` (repeatable), which is
applied last and therefore wins.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from typing import Any, Sequence

from .bridge import Bridge
from .config import (
    CHECKSUM_MODES,
    ConfigError,
    LOG_LEVELS,
    OUTPUT_TRANSPORTS,
    UNDERRUN_POLICIES,
    bootstrap_config,
    load_config,
    parse_set_override,
)
from .onavi import OnaviError, parse_axis_map_cli

__all__ = ["build_arg_parser", "main"]

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="onavi-anyshake-bridge",
        description=(
            "Read a 3-axis ONAVI-B seismic sensor over a serial port and "
            "re-emit the data as AnyShake Explorer Protocol v1 (legacy) packets."
        ),
    )
    parser.add_argument("--config", default="config.yml", metavar="PATH",
                        help="YAML configuration file (default: ./config.yml)")
    parser.add_argument("--check", action="store_true",
                        help="validate the configuration (incl. port existence) and exit")
    parser.add_argument("--init-config", action="store_true",
                        help="create the config from config.example.yml if missing, then exit")
    parser.add_argument("--version", action="version",
                        version="onavi-anyshake-bridge 1.0.0")

    # sensor.*
    parser.add_argument("--sensor-port", metavar="DEV",
                        help="override sensor.port (e.g. /dev/ttyUSB0)")
    parser.add_argument("--sensor-baudrate", type=int, metavar="BAUD",
                        help="override sensor.baudrate (default 115200)")
    parser.add_argument("--resolution", choices=("auto", "12", "16", "24"),
                        help="override sensor.resolution (auto-detect or force)")
    parser.add_argument("--checksum", choices=CHECKSUM_MODES,
                        help="override sensor.checksum validation mode")
    parser.add_argument("--axis-map", metavar="SPEC",
                        help="override sensor.axis_map, e.g. 'N=Y,E=X,Z=Z' "
                             "(prefix ! inverts: 'N=!Y')")
    parser.add_argument("--probe-seconds", type=float, metavar="SECONDS",
                        help="override sensor.probe_seconds")
    parser.add_argument("--startup-timeout", type=float, metavar="SECONDS",
                        help="override sensor.startup_timeout")
    parser.add_argument("--rate-check", action=argparse.BooleanOptionalAction,
                        default=None,
                        help="override sensor.rate_check (fail startup when the "
                             "sensor cannot sustain sample_rate)")
    parser.add_argument("--probe", action=argparse.BooleanOptionalAction,
                        default=None, help="override sensor.probe")

    # top level
    parser.add_argument("--sample-rate", type=int, metavar="HZ",
                        help="override sample_rate (Hz, <= 200)")

    # output.*
    parser.add_argument("--output-transport", choices=OUTPUT_TRANSPORTS,
                        help="override output.transport (serial | pty | tcp)")
    parser.add_argument("--output-port", metavar="ADDR",
                        help="override output.port (device path, pty path, or "
                             "tcp://host:port / host:port)")
    parser.add_argument("--output-baudrate", type=int, metavar="BAUD",
                        help="override output.baudrate (default 115200)")
    parser.add_argument("--create-pty", action=argparse.BooleanOptionalAction,
                        default=None,
                        help="override output.create_pty (symlink a pty at output.port)")

    # on_underrun
    parser.add_argument("--on-underrun", choices=UNDERRUN_POLICIES,
                        help="override on_underrun policy")

    # logging.*
    parser.add_argument("--log-level", type=str.upper, choices=LOG_LEVELS,
                        help="override logging.level")
    parser.add_argument("--stats-interval", type=float, metavar="SECONDS",
                        help="override logging.stats_interval")

    # response.* (inputs for tools/gen_pz.py)
    parser.add_argument("--response-range-g", type=float, metavar="G",
                        help="override response.range_g (TODO marker if omitted)")
    parser.add_argument("--response-bandwidth-hz", type=float, metavar="HZ",
                        help="override response.bandwidth_hz (TODO marker if omitted)")
    parser.add_argument("--response-lp-order", type=int, metavar="N",
                        help="override response.lp_order")
    parser.add_argument("--pz-file", metavar="PATH",
                        help="override response.pz_file (SAC pole-zero output)")

    parser.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                        help="override ANY config key as a dotted YAML path, "
                             "e.g. --set sensor.axis_map.N.invert=true "
                             "(applied last; repeatable)")
    return parser


def collect_overrides(args: argparse.Namespace) -> list[tuple[str, Any]]:
    """Turn parsed CLI args into dotted-path (path, value) overrides."""
    pairs: list[tuple[str, Any]] = []

    def add(path: str, value: Any) -> None:
        if value is not None:
            pairs.append((path, value))

    add("sensor.port", args.sensor_port)
    add("sensor.baudrate", args.sensor_baudrate)
    if args.resolution is not None:
        add("sensor.resolution",
            "auto" if args.resolution == "auto" else int(args.resolution))
    add("sensor.checksum", args.checksum)
    if args.axis_map is not None:
        try:
            pairs.append(("sensor.axis_map", parse_axis_map_cli(args.axis_map)))
        except ValueError as exc:
            raise ConfigError(f"--axis-map: {exc}") from exc
    add("sensor.probe_seconds", args.probe_seconds)
    add("sensor.startup_timeout", args.startup_timeout)
    add("sensor.rate_check", args.rate_check)
    add("sensor.probe", args.probe)

    add("sample_rate", args.sample_rate)

    add("output.transport", args.output_transport)
    add("output.port", args.output_port)
    add("output.baudrate", args.output_baudrate)
    add("output.create_pty", args.create_pty)

    add("on_underrun", args.on_underrun)

    add("logging.level", args.log_level)
    add("logging.stats_interval", args.stats_interval)

    add("response.range_g", args.response_range_g)
    add("response.bandwidth_hz", args.response_bandwidth_hz)
    add("response.lp_order", args.response_lp_order)
    add("response.pz_file", args.pz_file)

    for item in args.set:
        pairs.append(parse_set_override(item))
    return pairs


def setup_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level), format=LOG_FORMAT,
                        stream=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    try:
        overrides = collect_overrides(args)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    if args.init_config:
        try:
            # Overrides are baked into a newly generated file (e.g. Docker
            # sets output.transport: tcp there); an existing file is untouched.
            created = bootstrap_config(args.config, overrides=overrides)
        except ConfigError as exc:
            print(f"config error: {exc}", file=sys.stderr)
            return 2
        state = "created" if created else "already exists"
        print(f"config {state}: {args.config}")
        return 0

    try:
        # First run convenience: generate config.yml from the example instead
        # of failing. Never overwrites an existing file.
        if bootstrap_config(args.config, overrides=overrides):
            print(f"generated {args.config} from config.example.yml; "
                  "edit it before production use", file=sys.stderr)
    except ConfigError as exc:
        # Do not hide the real reason (e.g. a read-only bind mount) behind the
        # later "config file not found" error from load_config.
        print(f"warning: could not generate config: {exc}", file=sys.stderr)

    try:
        config = load_config(args.config, overrides=overrides)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    setup_logging(config.logging.level)
    logger = logging.getLogger("onavi")

    if args.check:
        print(f"configuration OK: {args.config}")
        return 0

    bridge = Bridge(config, logger=logger)
    stop = bridge.stop_event

    def _handle_signal(signum: int, _frame: Any) -> None:
        name = signal.Signals(signum).name
        if stop.is_set():
            logger.warning("second %s received, forcing exit", name)
            os._exit(130)
        logger.info("%s received, shutting down (send again to force)", name)
        stop.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        return bridge.run()
    except KeyboardInterrupt:  # pragma: no cover - handler normally covers it
        stop.set()
        return 130
    except OnaviError as exc:
        logger.error("startup failed: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
