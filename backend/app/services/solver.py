"""Numerical solver: a fixed formula library, validated units, and plain Python arithmetic.

No expression supplied by a user or a language model is ever evaluated. An extractor may
only choose a formula id and provide numbers with units; everything else is hard-coded.
Physics formulas are registered the same way, so adding the subject needs no new design.
"""
import math
import re
from collections.abc import Callable
from dataclasses import dataclass

from app.services.chemistry import FormulaError, element_counts, molar_mass
from app.services.units import UnitError, canonical_unit, from_base, to_base


class SolverError(ValueError):
    pass


@dataclass(frozen=True)
class Variable:
    symbol: str
    name: str
    dimension: str  # a unit dimension, or "formula" for a chemical formula
    positive: bool = True


@dataclass
class Answer:
    label: str
    value: float
    unit: str


@dataclass
class Solution:
    formula_id: str
    title: str
    steps: list[str]
    answers: list[Answer]


@dataclass(frozen=True)
class Formula:
    id: str
    subject: str
    title: str
    expression: str
    variables: tuple[Variable, ...]
    compute: Callable[[dict, list[str]], list[Answer]]


def fmt(value: float) -> str:
    if value == 0:
        return "0"
    digits = max(0, 3 - int(math.floor(math.log10(abs(value)))) - 1) if abs(value) < 1000 else 1
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _molar_mass(v: dict, steps: list[str]) -> list[Answer]:
    counts = element_counts(v["formula"])
    from app.services.chemistry import ATOMIC_MASS

    terms = " + ".join(f"{n} × {fmt(ATOMIC_MASS[e])} ({e})" for e, n in counts.items())
    value = molar_mass(v["formula"])
    steps.append(f"Molar mass of {v['formula']} = {terms} = {fmt(value)}")
    return [Answer(f"molar mass of {v['formula']}", value, "g/mol")]


def _moles_from_mass(v: dict, steps: list[str]) -> list[Answer]:
    mm = _molar_mass(v, steps)[0].value
    moles = v["mass"] / mm
    steps.append(f"Moles = mass / molar mass = {fmt(v['mass'])} / {fmt(mm)} = {fmt(moles)} mol")
    return [Answer("moles", moles, "mol")]


def _mass_from_moles(v: dict, steps: list[str]) -> list[Answer]:
    mm = _molar_mass(v, steps)[0].value
    mass = v["moles"] * mm
    steps.append(f"Mass = moles × molar mass = {fmt(v['moles'])} × {fmt(mm)} = {fmt(mass)} g")
    return [Answer(f"mass of {v['formula']}", mass, "g")]


def _molarity_from_mass(v: dict, steps: list[str]) -> list[Answer]:
    moles = _moles_from_mass(v, steps)[0].value
    return _molarity({"moles": moles, "volume": v["volume"]}, steps)


def _molarity(v: dict, steps: list[str]) -> list[Answer]:
    value = v["moles"] / v["volume"]
    steps.append(f"Molarity = moles / volume in dm3 = {fmt(v['moles'])} / {fmt(v['volume'])} = {fmt(value)} mol/dm3")
    return [Answer("molarity", value, "mol/dm3")]


def _moles_from_molarity(v: dict, steps: list[str]) -> list[Answer]:
    moles = v["molarity"] * v["volume"]
    steps.append(f"Moles = molarity × volume in dm3 = {fmt(v['molarity'])} × {fmt(v['volume'])} = {fmt(moles)} mol")
    return [Answer("moles", moles, "mol")]


STRONG_ACIDS = {"HCl": 1, "HNO3": 1, "HBr": 1, "H2SO4": 2}
STRONG_BASES = {"NaOH": 1, "KOH": 1, "Ca(OH)2": 2, "Ba(OH)2": 2}


def _ph(v: dict, steps: list[str]) -> list[Answer]:
    formula, c = v["formula"], v["concentration"]
    acid = formula in STRONG_ACIDS
    if not acid and formula not in STRONG_BASES:
        raise SolverError(f"pH can only be calculated here for strong acids and bases, not {formula}.")
    if not 1e-6 <= c <= 10:
        raise SolverError("This method is valid for concentrations between 0.000001 M and 10 M.")
    ions = (STRONG_ACIDS if acid else STRONG_BASES)[formula]
    ion = "H+" if acid else "OH-"
    amount = c * ions
    steps.append(f"{formula} is a strong {'acid' if acid else 'base'}, so [{ion}] = {ions} × {fmt(c)} = {fmt(amount)} M")
    first = -math.log10(amount)
    second = 14 - first
    names = ("pH", "pOH") if acid else ("pOH", "pH")
    steps.append(f"{names[0]} = -log[{ion}] = -log({fmt(amount)}) = {first:.2f}")
    steps.append(f"{names[1]} = 14 - {names[0]} = {second:.2f}")
    values = {names[0]: first, names[1]: second}
    return [Answer("pH", values["pH"], ""), Answer("pOH", values["pOH"], "")]


def _boyle(v: dict, steps: list[str]) -> list[Answer]:
    known = {k: v[k] for k in ("p1", "v1", "p2", "v2") if v.get(k) is not None}
    if len(known) != 3:
        raise SolverError("Boyle's law needs exactly three of P1, V1, P2 and V2.")
    unknown = ({"p1", "v1", "p2", "v2"} - known.keys()).pop()
    other = "2" if unknown.endswith("1") else "1"
    same = unknown[-1]
    partner = ("v" if unknown[0] == "p" else "p") + same
    value = known["p" + other] * known["v" + other] / known[partner]
    steps.append("Boyle's law at constant temperature: P1 V1 = P2 V2")
    steps.append(
        f"{unknown.upper()} = (P{other} × V{other}) / {partner.upper()} = "
        f"({fmt(known['p' + other])} × {fmt(known['v' + other])}) / {fmt(known[partner])} = {fmt(value)}"
    )
    unit = v.get("units", {}).get(unknown[0], "atm" if unknown[0] == "p" else "dm3")
    return [Answer(unknown.upper(), value, unit)]


def _charles(v: dict, steps: list[str]) -> list[Answer]:
    value = v["v1"] * v["t2"] / v["t1"]
    steps.append(f"Temperatures in kelvin: T1 = {fmt(v['t1'])} K, T2 = {fmt(v['t2'])} K")
    steps.append("Charles's law at constant pressure: V1 / T1 = V2 / T2")
    steps.append(f"V2 = V1 × T2 / T1 = {fmt(v['v1'])} × {fmt(v['t2'])} / {fmt(v['t1'])} = {fmt(value)}")
    return [Answer("V2", value, v.get("units", {}).get("v", "dm3"))]


def _ratio(label: str, unit: str, top: str, bottom: str, names: str):
    def compute(v: dict, steps: list[str]) -> list[Answer]:
        value = v[top] / v[bottom]
        steps.append(f"{names} = {fmt(v[top])} / {fmt(v[bottom])} = {fmt(value)} {unit}")
        return [Answer(label, value, unit)]

    return compute


def _force(v: dict, steps: list[str]) -> list[Answer]:
    value = v["mass"] / 1000 * v["acceleration"]
    steps.append(f"F = m a, with m = {fmt(v['mass'] / 1000)} kg: F = {fmt(value)} N")
    return [Answer("force", value, "N")]


def V(symbol: str, name: str, dimension: str, positive: bool = True) -> Variable:
    return Variable(symbol, name, dimension, positive)


_F = V("formula", "chemical formula", "formula")
FORMULAS: dict[str, Formula] = {
    f.id: f
    for f in (
        Formula("molar_mass", "chemistry", "Molecular or formula mass", "M = sum of atomic masses", (_F,), _molar_mass),
        Formula("moles_from_mass", "chemistry", "Moles from mass", "n = m / M", (_F, V("mass", "mass", "mass")), _moles_from_mass),
        Formula("mass_from_moles", "chemistry", "Mass from moles", "m = n × M", (_F, V("moles", "moles", "amount")), _mass_from_moles),
        Formula("molarity_from_mass", "chemistry", "Molarity from mass", "M = (m / Mr) / V",
                (_F, V("mass", "mass", "mass"), V("volume", "volume of solution", "volume")), _molarity_from_mass),
        Formula("molarity", "chemistry", "Molarity from moles", "M = n / V",
                (V("moles", "moles", "amount"), V("volume", "volume of solution", "volume")), _molarity),
        Formula("moles_from_molarity", "chemistry", "Moles in a solution", "n = M × V",
                (V("molarity", "molarity", "concentration"), V("volume", "volume of solution", "volume")), _moles_from_molarity),
        Formula("ph_strong", "chemistry", "pH and pOH of a strong acid or base", "pH = -log[H+]; pH + pOH = 14",
                (_F, V("concentration", "concentration", "concentration")), _ph),
        Formula("boyle", "chemistry", "Boyle's law", "P1 V1 = P2 V2",
                (V("p1", "initial pressure", "pressure"), V("v1", "initial volume", "volume"),
                 V("p2", "final pressure", "pressure"), V("v2", "final volume", "volume")), _boyle),
        Formula("charles", "chemistry", "Charles's law", "V1 / T1 = V2 / T2",
                (V("v1", "initial volume", "volume"), V("t1", "initial temperature", "temperature"),
                 V("t2", "final temperature", "temperature")), _charles),
        Formula("speed", "physics", "Average speed", "v = d / t",
                (V("distance", "distance", "length"), V("time", "time", "time")),
                _ratio("speed", "m/s", "distance", "time", "speed = distance / time")),
        Formula("force", "physics", "Newton's second law", "F = m a",
                (V("mass", "mass", "mass"), V("acceleration", "acceleration", "acceleration", False)), _force),
        Formula("density", "physics", "Density", "d = m / V",
                (V("mass", "mass", "mass"), V("volume", "volume", "volume")),
                lambda v, s: _ratio("density", "g/cm3", "mass", "cm3", "density = mass / volume")(
                    {**v, "cm3": v["volume"] * 1000}, s)),
    )
}


def solve(formula_id: str, inputs: dict[str, dict | str]) -> Solution:
    """``inputs`` maps a variable symbol to {"value": number, "unit": text}, or a formula string."""
    formula = FORMULAS.get(formula_id)
    if formula is None:
        raise SolverError(f"Unknown formula '{formula_id}'.")
    unknown = set(inputs) - {v.symbol for v in formula.variables}
    if unknown:
        raise SolverError(f"Unexpected value(s): {', '.join(sorted(unknown))}.")
    values: dict = {}
    steps = [f"Formula: {formula.expression}"]
    units: dict[str, str] = {}
    optional = formula.id == "boyle"
    for variable in formula.variables:
        raw = inputs.get(variable.symbol)
        if raw is None:
            if optional:
                continue
            raise SolverError(f"Missing value: {variable.name}.")
        try:
            if variable.dimension == "formula":
                if not isinstance(raw, str):
                    raise SolverError("The chemical formula must be text.")
                element_counts(raw)
                values[variable.symbol] = raw
                continue
            if not isinstance(raw, dict):
                raise SolverError(f"{variable.name} needs a value and a unit.")
            number = float(raw["value"])
            unit = str(raw.get("unit", ""))
            if not math.isfinite(number):
                raise SolverError(f"{variable.name} must be a finite number.")
            base = to_base(number, unit, variable.dimension)
        except (UnitError, FormulaError, KeyError, TypeError) as exc:
            raise SolverError(str(exc)) from exc
        if variable.positive and base <= 0:
            raise SolverError(f"{variable.name.capitalize()} must be greater than zero.")
        values[variable.symbol] = base
        canonical = canonical_unit(unit) or unit
        # Report gas-law results in the unit the question used.
        if formula.id in ("boyle", "charles") and variable.dimension in ("pressure", "volume"):
            units.setdefault(variable.symbol[0], canonical)
        if canonical not in ("", "g", "dm3", "mol", "mol/dm3"):
            steps.append(f"Convert {variable.name}: {fmt(number)} {canonical} = {fmt(base)} (base unit)")
    if units:
        values["units"] = units
        for symbol in list(values):
            if symbol[0] in ("p", "v") and symbol[1:] in ("1", "2"):
                values[symbol] = from_base(values[symbol], units[symbol[0]])
    answers = formula.compute(values, steps)
    return Solution(formula.id, formula.title, steps, answers)


# --- Structured variable extraction from question text -------------------------------

_UNIT_PATTERN = (
    r"mol(?:es)?\s*(?:/|per)\s*dm\s?\^?3|mol\s*/\s*L|mm\s*(?:of\s*)?Hg|dm\s?\^?3|cm\s?\^?3|°\s?C|"
    r"grams?|gm|kg|mg|g|litres?|liters?|ml|mL|L|moles?|mol|molar|M|atm(?:ospheres?)?|kPa|K"
)
_QUANTITY = re.compile(rf"(?<![A-Za-z0-9.])(\d+(?:\.\d+)?)\s*({_UNIT_PATTERN})(?![A-Za-z])")
_CHEMICAL = re.compile(r"(?<![A-Za-z])((?:[A-Z][a-z]?\d*|\((?:[A-Z][a-z]?\d*)+\)\d*){2,})(?![a-z])")
_NAMES = {
    "hydrochloric acid": "HCl", "sodium hydroxide": "NaOH", "potassium hydroxide": "KOH",
    "sulphuric acid": "H2SO4", "sulfuric acid": "H2SO4", "nitric acid": "HNO3",
    "sodium chloride": "NaCl", "potassium iodide": "KI",
}

# Words that name a substance directly after "moles of".
_SUBSTANCES = {
    "potassium": "K", "magnesium": "Mg", "sodium": "Na", "calcium": "Ca", "iron": "Fe", "copper": "Cu", "zinc": "Zn",
    "carbon": "C", "aluminium": "Al", "aluminum": "Al", "sulphur": "S", "water": "H2O", "ice": "H2O",
}
_MOLES_OF = re.compile(r"(\d+(?:\.\d+)?)\s*moles?\s+of\s+([A-Za-z][A-Za-z0-9()]*)")


def _substance(word: str) -> str | None:
    if word.lower() in _SUBSTANCES:
        return _SUBSTANCES[word.lower()]
    if any(c.isdigit() for c in word) or len(word) <= 6 and word[0].isupper():
        try:
            element_counts(word)
            return word
        except FormulaError:
            return None
    return None


def extract_quantities(text: str) -> dict[str, list[tuple[float, str]]]:
    found: dict[str, list[tuple[float, str]]] = {}
    for match in _QUANTITY.finditer(text.replace("³", "3")):
        raw_unit = re.sub(r"\s+", "", match.group(2)).replace("^", "")
        raw_unit = re.sub(r"(?i)^moles?(?:/|per)dm3$", "mol/dm3", raw_unit)
        unit = canonical_unit(raw_unit)
        if unit is None:
            continue
        from app.services.units import UNITS

        found.setdefault(UNITS[unit].dimension, []).append((float(match.group(1)), unit))
    return found


def extract_formulas(text: str) -> list[str]:
    result = []
    for match in _CHEMICAL.finditer(text.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789"))):
        try:
            element_counts(match.group(1))
        except FormulaError:
            continue
        if match.group(1) not in result and match.group(1) not in ("OH",):
            result.append(match.group(1))
    lowered = text.lower()
    result += [f for name, f in _NAMES.items() if name in lowered and f not in result]
    return result


def solve_text(question: str, subject: str = "chemistry") -> list[Solution]:
    """Solve a question only when its data can be read unambiguously; otherwise return []."""
    # The patterns below read chemistry questions. A physics question with, say, two
    # temperatures and a volume must not be mistaken for a gas-law problem.
    if subject != "chemistry":
        return []
    lowered = question.lower()
    quantities = extract_quantities(question)
    formulas = extract_formulas(question)

    def only(dimension: str) -> dict | None:
        items = quantities.get(dimension, [])
        return {"value": items[0][0], "unit": items[0][1]} if len(items) == 1 else None

    def attempt(formula_id: str, inputs: dict) -> list[Solution]:
        if any(value is None for value in inputs.values()):
            return []
        try:
            return [solve(formula_id, inputs)]
        except SolverError:
            return []

    one_formula = formulas[0] if len(formulas) == 1 else None
    if re.search(r"\bp\s?o?h\b", lowered) and "calculate" in lowered or re.search(r"(find|calculate)\s+(the\s+)?po?h", lowered):
        concentration = only("concentration")
        if concentration is None:
            match = re.search(r"(\d+(?:\.\d+)?)\s*molar", lowered)
            concentration = {"value": float(match.group(1)), "unit": "M"} if match else None
        return attempt("ph_strong", {"formula": one_formula, "concentration": concentration})
    if re.search(r"(molecular|formula|molar)\s+mass", lowered) and "molarity" not in lowered and not quantities:
        return [s for f in formulas for s in attempt("molar_mass", {"formula": f})]
    if "molarity" in lowered and ("calculate" in lowered or "find" in lowered or "what" in lowered):
        volume = only("volume")
        if only("mass") and not only("amount"):
            return attempt("molarity_from_mass", {"formula": one_formula, "mass": only("mass"), "volume": volume})
        if only("amount") and not only("mass"):
            return attempt("molarity", {"moles": only("amount"), "volume": volume})
        return []
    if "how many moles" in lowered and only("concentration") and only("volume"):
        return attempt("moles_from_molarity", {"molarity": only("concentration"), "volume": only("volume")})
    asks_moles = re.search(r"(number of moles|how many moles|moles of .* in)", lowered)
    if asks_moles and only("mass") and not quantities.get("concentration") and not quantities.get("volume"):
        return attempt("moles_from_mass", {"formula": one_formula, "mass": only("mass")})
    if re.search(r"how many grams|mass of\s+\d|what is the mass", lowered) and not quantities.get("mass"):
        pairs = [(float(n), _substance(word)) for n, word in _MOLES_OF.findall(question)]
        if pairs and all(formula for _, formula in pairs) and len(pairs) == len(quantities.get("amount", [])):
            return [s for n, formula in pairs
                    for s in attempt("mass_from_moles", {"formula": formula, "moles": {"value": n, "unit": "mol"}})]

    pressures, volumes = quantities.get("pressure", []), quantities.get("volume", [])
    temperatures = quantities.get("temperature", [])
    q = lambda item: {"value": item[0], "unit": item[1]}
    if len(temperatures) == 2 and len(volumes) == 1 and not pressures and "volume" in lowered:
        return attempt("charles", {"v1": q(volumes[0]), "t1": q(temperatures[0]), "t2": q(temperatures[1])})
    if len(pressures) == 2 and len(volumes) == 1 and "volume" in lowered:
        return attempt("boyle", {"p1": q(pressures[0]), "v1": q(volumes[0]), "p2": q(pressures[1])})
    if len(volumes) == 2 and len(pressures) == 1 and "pressure" in lowered:
        key = ("p2", "p1") if "initial pressure" in lowered else ("p1", "p2")
        return attempt("boyle", {key[0]: q(pressures[0]), "v1": q(volumes[0]), "v2": q(volumes[1])})
    return []
