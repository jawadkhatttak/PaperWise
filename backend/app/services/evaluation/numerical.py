"""Check numerical answers: final value, unit, and visible working."""
import re
from dataclasses import dataclass

from app.services.units import UNITS, canonical_unit

_VALUE = re.compile(
    r"(?<![A-Za-z0-9.])(-?\d+(?:\.\d+)?)(?:\s*(?:x|×|\*)\s*10\s*\^?\s*(-?\d+))?"
    r"[ \t]*((?:mol(?:es)?\s*(?:/|per)\s*dm\s?\^?3|mol\s*/\s*L|g\s*/\s*mol|a\.?m\.?u\.?|mm\s*(?:of\s*)?Hg|dm\s?\^?3|"
    r"cm\s?\^?3|°\s?C|°|m\s?/\s?s\s?\^?2|m\s?/\s?s|ms\^?-[12]|kg\s?/\s?m\^?3|[µμ]C|Ω|[A-Za-z]+)?)"
)


_SUPERSCRIPTS = str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")


@dataclass
class FoundValue:
    value: float
    unit: str | None  # canonical unit, "" when none was written, None when not recognised


def find_values(text: str) -> list[FoundValue]:
    values = []
    # 10⁻⁶ means the same as 10^-6.
    text = re.sub(r"10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "10^" + m.group(1).translate(_SUPERSCRIPTS), text)
    for match in _VALUE.finditer(text.replace("³", "3").replace("²", "2").replace("−", "-")):
        number = float(match.group(1)) * (10 ** int(match.group(2)) if match.group(2) else 1)
        unit_text = re.sub(r"\s+", "", match.group(3) or "").replace("^", "")
        unit_text = re.sub(r"(?i)^moles?(?:/|per)dm3$", "mol/dm3", unit_text)
        values.append(FoundValue(number, canonical_unit(unit_text)))
    return values


def close(actual: float, expected: float) -> bool:
    """Allow for the rounding school answers normally use."""
    return abs(actual - expected) <= max(abs(expected) * 0.02, 0.005)


@dataclass
class NumericCheck:
    label: str
    expected: float
    unit: str
    value_correct: bool
    unit_correct: bool
    found: float | None


def check_value(answer: str, label: str, expected: float, unit: str, require_labels: bool = False) -> NumericCheck:
    """Find the expected quantity in the answer.

    The value may be given in any unit of the same dimension. With several expected values
    (pH and pOH) the label must appear next to the number.
    """
    text = answer
    if require_labels:
        pattern = re.compile(rf"(?<![A-Za-z]){re.escape(label)}(?![A-Za-z])[^\n;,]*", re.IGNORECASE)
        segments = pattern.findall(answer)
        if segments:
            # The result is the last number written after the label.
            candidates = [find_values(s)[-1] for s in segments if find_values(s)]
        else:
            candidates = []
    else:
        candidates = find_values(text)
    expected_info = UNITS.get(unit)
    best: NumericCheck | None = None
    for item in candidates:
        value = item.value
        unit_ok = unit == ""
        if item.unit and expected_info and unit and UNITS[item.unit].dimension == expected_info.dimension:
            converted = (value * UNITS[item.unit].factor + UNITS[item.unit].offset - expected_info.offset) / expected_info.factor
            if close(converted, expected):
                return NumericCheck(label, expected, unit, True, True, value)
        if close(value, expected):
            unit_ok = unit_ok or (unit in ("amu", "g/mol") and item.unit in ("amu", "g/mol", "g"))
            check = NumericCheck(label, expected, unit, True, unit_ok, value)
            if unit_ok:
                return check
            best = best or check
    if best:
        return best
    last = candidates[-1].value if candidates else None
    return NumericCheck(label, expected, unit, False, False, last)
