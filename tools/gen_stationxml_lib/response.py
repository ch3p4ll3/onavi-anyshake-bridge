"""Build the FDSN Response element from the shared pole-zero model."""

from __future__ import annotations

import xml.etree.ElementTree as ET

from gen_pz_lib.pole_zero import PoleZero  # type: ignore

from .constants import (INPUT_UNITS, OUTPUT_UNITS, PZ_TRANSFER_FUNCTION,
                        REFERENCE_FREQUENCY_HZ)
from .xml_helpers import add_units, sub


def _complex(parent: ET.Element, tag: str, value: complex, index: int) -> None:
    node = sub(parent, tag, number=index)
    sub(node, "Real", f"{value.real:.12g}")
    sub(node, "Imaginary", f"{value.imag:.12g}")


def add_response(channel: ET.Element, pz: PoleZero) -> None:
    """Append one complete acceleration response to a ``<Channel>`` element."""
    response = sub(channel, "Response")

    sensitivity = sub(response, "InstrumentSensitivity")
    sub(sensitivity, "Value", f"{pz.sensitivity:.12g}")
    sub(sensitivity, "Frequency", REFERENCE_FREQUENCY_HZ)
    add_units(sensitivity, "InputUnits", INPUT_UNITS)
    add_units(sensitivity, "OutputUnits", OUTPUT_UNITS)

    stage = sub(response, "Stage", number=1)
    poles_zeros = sub(stage, "PolesZeros")
    sub(poles_zeros, "Description",
        f"ONAVI-B flat acceleration response with {pz.order}-pole "
        f"{pz.cutoff_hz:g} Hz anti-alias low-pass")
    add_units(poles_zeros, "InputUnits", INPUT_UNITS)
    add_units(poles_zeros, "OutputUnits", OUTPUT_UNITS)
    sub(poles_zeros, "PzTransferFunctionType", PZ_TRANSFER_FUNCTION)
    sub(poles_zeros, "NormalizationFactor", f"{pz.a0:.12g}")
    sub(poles_zeros, "NormalizationFrequency", REFERENCE_FREQUENCY_HZ)
    for index, zero in enumerate(pz.zeros, 1):
        _complex(poles_zeros, "Zero", zero, index)
    for index, pole in enumerate(pz.poles, 1):
        _complex(poles_zeros, "Pole", pole, index)

    gain = sub(stage, "StageGain")
    sub(gain, "Value", f"{pz.sensitivity:.12g}")
    sub(gain, "Frequency", REFERENCE_FREQUENCY_HZ)
