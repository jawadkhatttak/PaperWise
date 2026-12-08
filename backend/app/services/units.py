"""A small, explicit unit table used to validate and convert numerical inputs."""
from dataclasses import dataclass


class UnitError(ValueError):
    pass


@dataclass(frozen=True)
class Unit:
    dimension: str
    factor: float  # value in base unit = value * factor + offset
    offset: float = 0.0


# Base units: g, dm3, mol, mol/dm3, atm, K, m, s, m/s, m/s2, N, g/cm3, J, W, C, A, V, Ω, Hz, degree
UNITS: dict[str, Unit] = {
    "g": Unit("mass", 1), "kg": Unit("mass", 1000), "mg": Unit("mass", 0.001),
    "dm3": Unit("volume", 1), "L": Unit("volume", 1), "cm3": Unit("volume", 0.001), "mL": Unit("volume", 0.001),
    "m3": Unit("volume", 1000),
    "mol": Unit("amount", 1),
    "M": Unit("concentration", 1), "mol/dm3": Unit("concentration", 1), "mol/L": Unit("concentration", 1),
    "atm": Unit("pressure", 1), "mmHg": Unit("pressure", 1 / 760), "torr": Unit("pressure", 1 / 760),
    "kPa": Unit("pressure", 1 / 101.325), "Pa": Unit("pressure", 1 / 101325),
    "K": Unit("temperature", 1), "°C": Unit("temperature", 1, 273.0),  # textbooks use K = °C + 273
    "amu": Unit("molar mass", 1), "g/mol": Unit("molar mass", 1),
    "m": Unit("length", 1), "km": Unit("length", 1000), "cm": Unit("length", 0.01),
    "s": Unit("time", 1), "min": Unit("time", 60), "h": Unit("time", 3600),
    "m/s": Unit("speed", 1), "km/h": Unit("speed", 1 / 3.6),
    "m/s2": Unit("acceleration", 1),
    "N": Unit("force", 1), "kN": Unit("force", 1000),
    "g/cm3": Unit("density", 1), "kg/m3": Unit("density", 0.001),
    "J": Unit("energy", 1), "kJ": Unit("energy", 1000),
    "W": Unit("power", 1), "kW": Unit("power", 1000),
    "C": Unit("charge", 1), "µC": Unit("charge", 1e-6),
    "A": Unit("current", 1), "V": Unit("voltage", 1), "Ω": Unit("resistance", 1), "Hz": Unit("frequency", 1),
    "°": Unit("angle", 1),
    "": Unit("number", 1),
}

# Spellings students and papers use, lower-cased with spaces removed.
ALIASES: dict[str, str] = {
    "g": "g", "gm": "g", "gram": "g", "grams": "g", "kg": "kg", "mg": "mg",
    "dm3": "dm3", "dm^3": "dm3", "l": "L", "litre": "L", "litres": "L", "liter": "L", "liters": "L",
    "cm3": "cm3", "cm^3": "cm3", "cc": "cm3", "ml": "mL", "m3": "m3",
    "mol": "mol", "mole": "mol", "moles": "mol",
    "molar": "M", "mol/dm3": "mol/dm3", "mol/dm^3": "mol/dm3", "moldm-3": "mol/dm3", "mol/l": "mol/L",
    "moles/dm3": "mol/dm3", "molesperdm3": "mol/dm3",
    "atm": "atm", "atmosphere": "atm", "atmospheres": "atm", "mmhg": "mmHg", "mmofhg": "mmHg", "torr": "torr",
    "kpa": "kPa", "pa": "Pa", "k": "K", "kelvin": "K", "°c": "°C", "oc": "°C", "celsius": "°C",
    "amu": "amu", "a.m.u": "amu", "a.m.u.": "amu", "g/mol": "g/mol", "gmol-1": "g/mol",
    "m": "m", "km": "km", "cm": "cm", "s": "s", "sec": "s", "seconds": "s", "min": "min", "minutes": "min", "h": "h",
    "hours": "h", "m/s": "m/s", "ms-1": "m/s", "km/h": "km/h", "m/s2": "m/s2", "ms-2": "m/s2", "n": "N", "kn": "kN",
    "g/cm3": "g/cm3", "kg/m3": "kg/m3",
    "j": "J", "joule": "J", "joules": "J", "kj": "kJ", "w": "W", "watt": "W", "watts": "W", "kw": "kW",
    "coulomb": "C", "coulombs": "C", "µc": "µC", "μc": "µC", "uc": "µC",
    "a": "A", "amp": "A", "amps": "A", "ampere": "A", "amperes": "A", "v": "V", "volt": "V", "volts": "V",
    "ω": "Ω", "ohm": "Ω", "ohms": "Ω", "hz": "Hz", "°": "°", "degree": "°", "degrees": "°",
}


def canonical_unit(text: str) -> str | None:
    cleaned = text.strip().replace("³", "3").replace("²", "2").replace("º", "°")
    if cleaned == "":
        return ""
    # "M" (molar) and "m" (metre) differ only by case; so do "C" (coulomb) and "c".
    if cleaned in ("M", "C"):
        return cleaned
    return ALIASES.get(cleaned.lower().replace(" ", ""))


def to_base(value: float, unit: str, dimension: str) -> float:
    name = canonical_unit(unit) if unit not in UNITS else unit
    if name is None:
        raise UnitError(f"Unknown unit '{unit}'.")
    info = UNITS[name]
    if info.dimension != dimension:
        raise UnitError(f"'{unit}' is a unit of {info.dimension}, but a {dimension} is needed.")
    return value * info.factor + info.offset


def from_base(value: float, unit: str) -> float:
    info = UNITS[unit]
    return (value - info.offset) / info.factor
