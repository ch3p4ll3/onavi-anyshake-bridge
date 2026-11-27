"""Argument parsing and metadata template generator entry point."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from onavi_anyshake_bridge.config import ConfigError, load_config  # type: ignore
from gen_pz_lib.errors import GenPzError  # type: ignore
from gen_pz_lib.response import build_response  # type: ignore

from .constants import SOURCE
from .document import build_stationxml
from .errors import GenStationXmlError
from .templates import build_observer_templates, write_observer_templates

FORMATS = ("observer", "stationxml")
DEFAULT_MODEL_DIR = "observer/metadata/onavi-b"
DEFAULT_XML_FILE = "fdsn_station_xml.xml"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gen_stationxml.py",
        description="Generate AnyShake Observer metadata templates from the "
                    "bridge configuration's station: and response: sections.",
    )
    parser.add_argument("--config", default="config.yml", metavar="PATH",
                        help="bridge YAML config (default: ./config.yml)")
    parser.add_argument(
        "--format", choices=FORMATS, default="observer",
        help="observer: write hardware.model templates (default); "
             "stationxml: write a plain FDSN StationXML document",
    )
    parser.add_argument(
        "--out", metavar="PATH",
        help=f"output model directory (default: ./{DEFAULT_MODEL_DIR}) or "
             f"XML file with --format stationxml (default: ./{DEFAULT_XML_FILE})",
    )
    parser.add_argument("--range-g", type=float, metavar="G",
                        help="override response.range_g (+/- full scale in g)")
    parser.add_argument("--bandwidth-hz", type=float, metavar="HZ",
                        help="override response.bandwidth_hz (LPF corner)")
    parser.add_argument("--order", type=int, metavar="N",
                        help="override response.lp_order (default 2)")
    parser.add_argument("--bits", type=int, metavar="N",
                        help="override response.resolution_bits")
    parser.add_argument("--counts-per-ms2", type=float, metavar="C",
                        help="override response.counts_per_ms2 (direct "
                             "sensitivity; bypasses range_g/bits)")
    parser.add_argument("--created", metavar="ISO8601",
                        help="document creation time for --format stationxml "
                             "(default: now, UTC)")
    parser.add_argument("--source", default=SOURCE, metavar="TEXT",
                        help=f"StationXML Source (default: {SOURCE})")
    parser.add_argument("--summary-only", action="store_true",
                        help="print the response summary but write nothing")
    return parser


def _created(value: str | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace(
            "+00:00", "Z")
    candidate = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise GenStationXmlError(
            f"--created: expected an ISO-8601 date-time, got {value!r}") from exc
    if parsed.tzinfo is None:
        raise GenStationXmlError("--created: must include UTC offset (use ...Z)")
    return value


def resolve_inputs(args: argparse.Namespace) -> dict[str, Any]:
    """Config values merged with CLI overrides (CLI wins)."""
    try:
        cfg = load_config(args.config, check_ports=False)
    except ConfigError as exc:
        raise GenStationXmlError(f"config error: {exc}") from exc

    resp = cfg.response
    bits = args.bits if args.bits is not None else resp.resolution_bits
    if bits is None and cfg.sensor.resolution in (12, 16):
        bits = int(cfg.sensor.resolution)
        print(f"note: using sensor.resolution = {bits} bits for the "
              "sensitivity formula")

    fmt = args.format
    default_out = DEFAULT_MODEL_DIR if fmt == "observer" else DEFAULT_XML_FILE
    return {
        "cfg": cfg,
        "format": fmt,
        "range_g": args.range_g if args.range_g is not None else resp.range_g,
        "bandwidth_hz": (args.bandwidth_hz if args.bandwidth_hz is not None
                         else resp.bandwidth_hz),
        "lp_order": args.order if args.order is not None else resp.lp_order,
        "resolution_bits": bits,
        "counts_per_ms2": (args.counts_per_ms2 if args.counts_per_ms2 is not None
                           else resp.counts_per_ms2),
        "created": _created(args.created),
        "source": args.source,
        "out": Path(args.out) if args.out is not None else Path(default_out),
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        inputs = resolve_inputs(args)
        cfg = inputs["cfg"]
        pz = build_response(
            range_g=inputs["range_g"],
            bandwidth_hz=inputs["bandwidth_hz"],
            lp_order=inputs["lp_order"],
            resolution_bits=inputs["resolution_bits"],
            counts_per_ms2=inputs["counts_per_ms2"],
        )

        if cfg.station is not None:
            print(f"station: {cfg.station.network}.{cfg.station.station} "
                  f"({len(cfg.station.channels)} channels)")
        print(f"sensitivity: {pz.sensitivity:.6g} counts per m/s**2 "
              f"({pz.sensitivity_source})")
        print(f"response: {pz.order} poles at {pz.cutoff_hz:g} Hz, "
              f"A0={pz.a0:.6g}")

        if not args.summary_only:
            if inputs["format"] == "observer":
                templates = build_observer_templates(
                    cfg, pz, created=inputs["created"], source=inputs["source"])
                paths = write_observer_templates(inputs["out"], templates)
                print(f"wrote Observer metadata model: {inputs['out']}")
                for path in paths:
                    print(f"  {path.name}")
                print("set hardware.model in observer/config/config.json to "
                      f"{inputs['out']} and restart Observer")
            else:
                xml = build_stationxml(cfg, pz, created=inputs["created"],
                                       source=inputs["source"])
                inputs["out"].write_bytes(xml)
                print(f"wrote FDSN StationXML: {inputs['out']}")
        return 0
    except (GenStationXmlError, GenPzError, OSError) as exc:
        print(f"gen_stationxml: {exc}", file=sys.stderr)
        return 1
