"""Deterministic chemistry helpers. Atomic masses use the rounded school-textbook values."""
import re

ATOMIC_MASS: dict[str, float] = {
    "H": 1, "He": 4, "Li": 7, "Be": 9, "B": 11, "C": 12, "N": 14, "O": 16, "F": 19, "Ne": 20, "Na": 23, "Mg": 24,
    "Al": 27, "Si": 28, "P": 31, "S": 32, "Cl": 35.5, "Ar": 40, "K": 39, "Ca": 40, "Cr": 52, "Mn": 55, "Fe": 56,
    "Co": 59, "Ni": 58.7, "Cu": 63.5, "Zn": 65, "Br": 80, "Ag": 108, "Sn": 119, "I": 127, "Ba": 137, "Pt": 195,
    "Au": 197, "Hg": 200.6, "Pb": 207, "U": 238,
}

_PART = re.compile(r"([A-Z][a-z]?|\(|\)|\[|\])(\d*)")


class FormulaError(ValueError):
    pass


def element_counts(formula: str) -> dict[str, int]:
    """Count atoms, supporting brackets and hydrates such as CuSO4.5H2O."""
    formula = formula.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉·•", "0123456789..")).replace(" ", "")
    if not formula or len(formula) > 60:
        raise FormulaError("Enter a chemical formula such as H2SO4.")
    total: dict[str, int] = {}
    for part in formula.split("."):
        multiplier = re.match(r"^(\d*)(.*)$", part)
        factor, body = int(multiplier.group(1) or 1), multiplier.group(2)
        stack: list[dict[str, int]] = [{}]
        position = 0
        for match in _PART.finditer(body):
            if match.start() != position:
                raise FormulaError(f"Could not read the formula '{formula}'.")
            position = match.end()
            symbol, count = match.group(1), int(match.group(2) or 1)
            if symbol in "([":
                if match.group(2):
                    raise FormulaError(f"Could not read the formula '{formula}'.")
                stack.append({})
            elif symbol in ")]":
                if len(stack) == 1:
                    raise FormulaError(f"Unbalanced brackets in '{formula}'.")
                group = stack.pop()
                for element, number in group.items():
                    stack[-1][element] = stack[-1].get(element, 0) + number * count
            else:
                if symbol not in ATOMIC_MASS:
                    raise FormulaError(f"Unknown element '{symbol}'.")
                stack[-1][symbol] = stack[-1].get(symbol, 0) + count
        if position != len(body) or len(stack) != 1 or not stack[0]:
            raise FormulaError(f"Could not read the formula '{formula}'.")
        for element, number in stack[0].items():
            total[element] = total.get(element, 0) + number * factor
    return total


def molar_mass(formula: str) -> float:
    return round(sum(ATOMIC_MASS[e] * n for e, n in element_counts(formula).items()), 3)
