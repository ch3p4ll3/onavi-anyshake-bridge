"""tools/gen_pz.py: pole-zero model, SAC formatting and TODO refusal."""

from __future__ import annotations

import cmath
import importlib.util
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "gen_pz", ROOT / "tools" / "gen_pz.py")
gen_pz = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules["gen_pz"] = gen_pz        # dataclasses resolve annotations via this
_spec.loader.exec_module(gen_pz)

G = 9.80665


# --------------------------------------------------------------------------- #
# Butterworth poles
# --------------------------------------------------------------------------- #

def test_second_order_poles_are_left_half_plane_45_degrees():
    poles = gen_pz.butterworth_poles(50.0, 2)
    assert len(poles) == 2
    # Classic 2nd-order Butterworth: -fc*2pi*(1/sqrt2) +/- j same, i.e. 135/225 deg.
    expected_mag = 2 * math.pi * 50.0
    for pole in poles:
        assert abs(pole) == pytest.approx(expected_mag, rel=1e-12)
        assert pole.real < 0                      # stable
    assert poles[0].conjugate() == pytest.approx(poles[1])
    # Explicit values: 2*pi*50*exp(j*3pi/4) and exp(j*5pi/4).
    assert poles[0] == pytest.approx(expected_mag * cmath.exp(1j * 3 * math.pi / 4))
    assert poles[1] == pytest.approx(expected_mag * cmath.exp(1j * 5 * math.pi / 4))


def test_pole_angle_formula_for_higher_orders():
    for order in (1, 2, 3, 4, 8):
        poles = gen_pz.butterworth_poles(100.0, order)
        assert len(poles) == order
        for k, pole in enumerate(poles):
            angle = math.pi * (2 * k + order + 1) / (2 * order)
            assert pole == pytest.approx(
                2 * math.pi * 100.0 * cmath.exp(1j * angle))
            assert pole.real < 0, f"pole {k} of order {order} not stable"


def test_pole_frequency_scales_linearly():
    low = gen_pz.butterworth_poles(10.0, 2)
    high = gen_pz.butterworth_poles(40.0, 2)
    for a, b in zip(low, high):
        assert b == pytest.approx(a * 4.0)


def test_pole_validation():
    with pytest.raises(gen_pz.GenPzError, match="cutoff"):
        gen_pz.butterworth_poles(0.0, 2)
    with pytest.raises(gen_pz.GenPzError, match="order"):
        gen_pz.butterworth_poles(50.0, 0)


# --------------------------------------------------------------------------- #
# A0 normalization
# --------------------------------------------------------------------------- #

def test_a0_gives_unity_dc_gain():
    poles = gen_pz.butterworth_poles(50.0, 2)
    a0 = gen_pz.normalize_a0(poles, ())
    # H(s) = A0 / prod(s - p); H(0) = A0 / prod(-p) must equal 1.
    h0 = a0 / math.prod(-p for p in poles)
    assert abs(h0 - 1.0) < 1e-9
    # For order 2: A0 = (2*pi*fc)^2.
    assert a0 == pytest.approx((2 * math.pi * 50.0) ** 2, rel=1e-9)


def test_a0_for_odd_orders_is_real_positive():
    poles = gen_pz.butterworth_poles(20.0, 3)
    a0 = gen_pz.normalize_a0(poles, ())
    assert a0 > 0
    h0 = a0 / math.prod(-p for p in poles)
    assert abs(h0 - 1.0) < 1e-9


# --------------------------------------------------------------------------- #
# Sensitivity
# --------------------------------------------------------------------------- #

def test_sensitivity_from_range_g():
    # 16-bit, +/-2.5 g: 32768 counts per g / 9.80665 = 1336.56 counts/(m/s^2).
    s = gen_pz.sensitivity_from_range(2.5, 16)
    assert s == pytest.approx(32768 / (2.5 * G), rel=1e-12)
    assert s == pytest.approx(1336.56, rel=1e-3)
    # Halving the range doubles the sensitivity.
    assert gen_pz.sensitivity_from_range(1.25, 16) == pytest.approx(2 * s)
    # 12-bit has 2**11 vs 2**15 counts per g: 1/16 of the 16-bit sensitivity.
    assert gen_pz.sensitivity_from_range(2.5, 12) == pytest.approx(s / 16)


def test_sensitivity_validation():
    with pytest.raises(gen_pz.GenPzError, match="range_g"):
        gen_pz.sensitivity_from_range(0.0, 16)
    with pytest.raises(gen_pz.GenPzError, match="resolution"):
        gen_pz.sensitivity_from_range(2.5, 0)


# --------------------------------------------------------------------------- #
# Full model
# --------------------------------------------------------------------------- #

def test_build_response_full_inputs():
    pz = gen_pz.build_response(range_g=2.5, bandwidth_hz=50.0, lp_order=2,
                               resolution_bits=16, counts_per_ms2=None)
    assert len(pz.poles) == 2
    assert pz.zeros == ()
    assert pz.a0 == pytest.approx((2 * math.pi * 50.0) ** 2, rel=1e-9)
    assert pz.sensitivity == pytest.approx(32768 / (2.5 * G), rel=1e-9)
    assert pz.constant == pytest.approx(pz.a0 * pz.sensitivity, rel=1e-12)
    assert pz.cutoff_hz == 50.0 and pz.order == 2


def test_build_response_direct_sensitivity_overrides_range():
    pz = gen_pz.build_response(range_g=2.5, bandwidth_hz=50.0, lp_order=2,
                               resolution_bits=16, counts_per_ms2=1000.0)
    assert pz.sensitivity == 1000.0
    assert "direct" in pz.sensitivity_source
    assert pz.constant == pytest.approx(pz.a0 * 1000.0)


def test_build_response_refuses_to_invent_missing_values():
    with pytest.raises(gen_pz.GenPzError, match="range_g"):
        gen_pz.build_response(range_g=None, bandwidth_hz=50.0, lp_order=2,
                              resolution_bits=16, counts_per_ms2=None)
    with pytest.raises(gen_pz.GenPzError, match="resolution_bits"):
        gen_pz.build_response(range_g=2.5, bandwidth_hz=50.0, lp_order=2,
                              resolution_bits=None, counts_per_ms2=None)
    with pytest.raises(gen_pz.GenPzError, match="bandwidth_hz"):
        gen_pz.build_response(range_g=2.5, bandwidth_hz=None, lp_order=2,
                              resolution_bits=16, counts_per_ms2=None)
    # bits become unnecessary when the sensitivity is given directly.
    pz = gen_pz.build_response(range_g=None, bandwidth_hz=50.0, lp_order=2,
                               resolution_bits=None, counts_per_ms2=500.0)
    assert pz.sensitivity == 500.0


# --------------------------------------------------------------------------- #
# SAC output
# --------------------------------------------------------------------------- #

def test_sac_pz_format():
    pz = gen_pz.build_response(range_g=2.5, bandwidth_hz=50.0, lp_order=2,
                               resolution_bits=16, counts_per_ms2=None)
    text = gen_pz.format_sac_pz(pz)
    lines = text.splitlines()
    assert lines[0].split() == ["ZEROS", "0"]
    assert lines[1].split() == ["POLES", "2"]
    constant = float(lines[2].split()[1])
    assert constant == pytest.approx(pz.constant, rel=1e-6)
    assert len(lines) == 3 + 2                     # header + 2 poles + no zeros
    for line in lines[3:]:
        real, imag = map(float, line.split())
        assert real < 0                            # stable poles only


def test_sac_pz_file_roundtrip(tmp_path):
    pz = gen_pz.build_response(range_g=2.5, bandwidth_hz=50.0, lp_order=3,
                               resolution_bits=16, counts_per_ms2=None)
    out = tmp_path / "resp.pz"
    out.write_text(gen_pz.format_sac_pz(pz), encoding="utf-8")
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].split() == ["ZEROS", "0"]
    assert lines[1].split() == ["POLES", "3"]
    poles = [complex(*map(float, line.split())) for line in lines[3:]]
    assert len(poles) == 3
    assert all(p.real < 0 for p in poles)
    assert abs(poles[0]) == pytest.approx(2 * math.pi * 50.0, rel=1e-6)


def test_todo_summary_marks_everything_unknown():
    text = gen_pz.format_todo(range_g=None, bandwidth_hz=None,
                              resolution_bits=None, counts_per_ms2=None,
                              missing=["response.range_g",
                                       "response.bandwidth_hz"])
    assert "TODO" in text and "INCOMPLETE" in text
    assert "response.range_g" in text
    assert "refusing to invent" in text


def test_main_writes_file_and_refuses_todo(tmp_path, capsys):
    cfg = tmp_path / "config.yml"
    cfg.write_text(
        "sensor:\n  port: /dev/null\n"
        "sample_rate: 100\n"
        "output:\n  port: /dev/null\n"
        "on_underrun: drop_packet\n"
        "response:\n"
        "  range_g: 2.5\n"
        "  bandwidth_hz: 50\n"
        "  lp_order: 2\n"
        "  resolution_bits: 16\n"
        f"  pz_file: {tmp_path / 'resp.pz'}\n",
        encoding="utf-8",
    )
    rc = gen_pz.main(["--config", str(cfg)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "CONSTANT" in out
    assert (tmp_path / "resp.pz").exists()

    # Now the unknown case: no file, non-zero exit, TODO on stderr.
    todo_cfg = tmp_path / "todo.yml"
    todo_cfg.write_text(
        "sensor:\n  port: /dev/null\n"
        "sample_rate: 100\n"
        "output:\n  port: /dev/null\n"
        "on_underrun: drop_packet\n"
        "response:\n"
        f"  pz_file: {tmp_path / 'todo.pz'}\n",
        encoding="utf-8",
    )
    rc = gen_pz.main(["--config", str(todo_cfg)])
    err = capsys.readouterr().err
    assert rc != 0
    assert "TODO" in err
    assert not (tmp_path / "todo.pz").exists()


def test_main_accepts_cli_overrides(tmp_path, capsys):
    cfg = tmp_path / "config.yml"
    cfg.write_text(
        "sensor:\n  port: /dev/null\n"
        "sample_rate: 100\n"
        "output:\n  port: /dev/null\n"
        "on_underrun: drop_packet\n"
        "response:\n"
        "  range_g: null\n"       # unknown in the file...
        "  bandwidth_hz: 50\n"
        "  resolution_bits: 16\n"
        f"  pz_file: {tmp_path / 'cli.pz'}\n",
        encoding="utf-8",
    )
    # ...but supplied on the command line.
    rc = gen_pz.main(["--config", str(cfg), "--range-g", "2.5"])
    assert rc == 0
    assert (tmp_path / "cli.pz").exists()
