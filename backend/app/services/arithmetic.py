"""Spot calculations that do not add up, for example after a scan has lost a power of ten.

Only simple "a ÷ b = c" and "a × b = c" statements are checked. Nothing is evaluated as code.
Anything that cannot be read safely is skipped, so silence is not proof of correctness.
"""
import re

_SUPERSCRIPTS = str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")


def _number(name: str) -> str:
    """A number, optionally followed by a power of ten written as ×10^4 or ×10⁴."""
    return (
        rf"(?P<{name}>\d+(?:\.\d+)?)(?P<{name}_ten>\s*[×x]\s*10"
        rf"(?:\s*\^\s*[({{]?\s*(?P<{name}_caret>-?\d+)\s*[)}}]?|(?P<{name}_raised>[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+))?)?"
    )


def _unit(name: str) -> str:
    """A short unit such as N, C, m/s or ms⁻¹."""
    return rf"(?:\s*(?P<{name}>[A-Za-zµμΩ°]{{1,6}}(?:[⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^-?\d)?(?:/[A-Za-z]{{1,4}}[²³]?)?))?"


_STATEMENT = re.compile(
    rf"(?<![\d.]){_number('a')}{_unit('a_unit')}\s*(?P<operator>÷|/|×)\s*{_number('b')}{_unit('b_unit')}"
    rf"\s*(?:=|≈)\s*{_number('c')}"
)
# Units with a prefix (µC, kg, cm) would need conversion, so such statements are left alone.
_PREFIXED = re.compile(r"^(?:µ|μ|k(?=[A-Za-zΩ])|c(?=m)|m(?=[A-Za-zΩ])|n(?=[A-Za-z])|p(?=[A-Z])|M(?=[A-ZΩ]))")


def _value(match: re.Match, name: str) -> float:
    value = float(match[name])
    raised = match[f"{name}_raised"]
    exponent = match[f"{name}_caret"] or (raised.translate(_SUPERSCRIPTS) if raised else None)
    if exponent is not None:
        return value * 10 ** int(exponent)
    # "2 × 10" with no power is read as written: twenty.
    return value * 10 if match[f"{name}_ten"] else value


def calculation_problems(text: str) -> list[str]:
    """The simple calculations in ``text`` whose stated result is wrong by more than 5%."""
    problems = []
    plain = text.replace("**", "").replace("−", "-")
    for match in _STATEMENT.finditer(plain):
        before = plain[: match.start()].rstrip()
        after = plain[match.end() :].lstrip()
        # Part of a longer expression, whose other terms are not read here.
        if before.endswith(("×", "÷", "/", "+", "-", "^")) or after.startswith(("×", "÷", "/", "+", "^", "- ")):
            continue
        if any(unit and _PREFIXED.match(unit) for unit in (match["a_unit"], match["b_unit"])):
            continue
        a, b, c = (_value(match, name) for name in "abc")
        if match["operator"] in ("÷", "/"):
            if b == 0:
                continue
            expected = a / b
        else:
            expected = a * b
        if abs(c - expected) > max(0.05 * abs(expected), 0.006 if abs(expected) >= 0.1 else 0):
            problems.append(match.group(0).strip())
    return problems
