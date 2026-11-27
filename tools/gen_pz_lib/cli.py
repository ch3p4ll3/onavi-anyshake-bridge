"""Argument parsing and generator entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

from onavi_anyshake_bridge.config import ConfigError, load_config  # noqa: E402

from .errors import GenPzError
from .response import build_response
from .formatting import format_sac_pz
from .formatting import format_todo
from .formatting import format_summary

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gen_pz.py",
        description="Generate a SAC pole-zero file for the ONAVI-B from the "
                    "bridge configuration's response: section.",
    )
    parser.add_argument("--config", default="config.yml", metavar="PATH",
                        help="bridge YAML config (default: ./config.yml)")
    parser.add_argument("--out", metavar="PATH",
                        help="override response.pz_file output path")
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
    parser.add_argument("--summary-only", action="store_true",
                        help="print the summary but do not write the file")
    return parser


def resolve_inputs(args: argparse.Namespace) -> dict[str, Any]:
    """Config values merged with CLI overrides (CLI wins)."""
    try:
        cfg = load_config(args.config, check_ports=False)
    except ConfigError as exc:
        raise GenPzError(f"config error: {exc}") from exc
    resp = cfg.response
    return {
        "range_g": args.range_g if args.range_g is not None else resp.range_g,
        "bandwidth_hz": (args.bandwidth_hz if args.bandwidth_hz is not None
                         else resp.bandwidth_hz),
        "lp_order": args.order if args.order is not None else resp.lp_order,
        "resolution_bits": (args.bits if args.bits is not None
                            else resp.resolution_bits),
        "counts_per_ms2": (args.counts_per_ms2 if args.counts_per_ms2 is not None
                           else resp.counts_per_ms2),
        "pz_file": args.out if args.out is not None else resp.pz_file,
        "sensor_resolution": cfg.sensor.resolution,
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        inputs = resolve_inputs(args)

        # resolution_bits falls back to an explicit sensor.resolution.
        bits = inputs["resolution_bits"]
        if bits is None and inputs["sensor_resolution"] in (12, 16):
            bits = inputs["sensor_resolution"]
            print(f"note: using sensor.resolution = {bits} bits for the "
                  "sensitivity formula")

        try:
            pz = build_response(
                range_g=inputs["range_g"],
                bandwidth_hz=inputs["bandwidth_hz"],
                lp_order=inputs["lp_order"],
                resolution_bits=bits,
                counts_per_ms2=inputs["counts_per_ms2"],
            )
        except GenPzError as exc:
            missing_text = str(exc)
            missing = [part.strip() for part in
                       missing_text.partition("missing: ")[2].split("--")[0]
                       .split(",") if part.strip()]
            if not missing:
                missing = [missing_text]
            print(format_todo(
                range_g=inputs["range_g"],
                bandwidth_hz=inputs["bandwidth_hz"],
                resolution_bits=bits,
                counts_per_ms2=inputs["counts_per_ms2"],
                missing=missing,
            ), file=sys.stderr)
            print(f"gen_pz: {exc}", file=sys.stderr)
            return 1

        print(format_summary(pz))

        if not args.summary_only:
            out = Path(inputs["pz_file"])
            out.write_text(format_sac_pz(pz), encoding="utf-8")
            print(f"wrote SAC pole-zero file: {out}")
        return 0

    except GenPzError as exc:
        print(f"gen_pz: {exc}", file=sys.stderr)
        return 2
