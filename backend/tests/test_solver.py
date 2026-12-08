"""Numerical calculations: chemistry helpers, units, the formula library and checking."""
import pytest

from app.services.chemistry import FormulaError, element_counts, molar_mass
from app.services.evaluation.numerical import check_value
from app.services.solver import SolverError, solve, solve_text
from app.services.units import UnitError, to_base

# (question wording, expected results). Values are worked by hand with school atomic masses.
NUMERICAL_CASES = [
    ("Calculate the molarity of 50.0 cm3 of solution containing 7.50 grams of CaCl2.", {"molarity": 7.5 / 111 / 0.05}),
    ("Calculate the molarity of a solution containing 7.50 mol of CaCO3 in enough water to make 1.50 dm3 of solution.", {"molarity": 5.0}),
    ("Calculate the molarity of a solution containing 0.5 moles of HCl in 1.5 dm3.", {"molarity": 0.3333}),
    ("Calculate molarity of solution composed of 5.85 grams of potassium iodide (KI) dissolved in enough water to make 0.125 dm3 of solution.",
     {"molarity": 0.282}),
    ("How many moles of H2SO4 are present in 0.500 dm3 of 0.150 M of H2SO4 solution?", {"moles": 0.075}),
    ("Calculate pH and pOH of 0.01 molar HCl?", {"pH": 2.0, "pOH": 12.0}),
    ("Calculate the pOH and pH of 0.01 M solution of potassium hydroxide (KOH).", {"pOH": 2.0, "pH": 12.0}),
    ("Calculate the pH and pOH of 0.5 M solution of HCl.", {"pH": 0.301, "pOH": 13.699}),
    ("Calculate the pH and pOH of 0.079 M of HCl solution?", {"pH": 1.102, "pOH": 12.898}),
    ("Calculate the molecular mass of H2SO4.", {"molar mass of H2SO4": 98}),
    ("Calculate molecular mass of the following compounds: Benzene (C6H6), Ethane (C2H6) and Iron oxide (Fe2O3).",
     {"molar mass of C6H6": 78, "molar mass of C2H6": 30, "molar mass of Fe2O3": 160}),
    ("A gas occupies 4.31 liters at a pressure of 0.755 atm. Determine the volume if the pressure is increased to 1.25 atm.", {"V2": 2.603}),
    ("Calculate the initial pressure of a sample of gas that is changed from 7.55 dm3 to 14.3 dm3 at 300 mm of Hg.", {"P1": 568.2}),
    ("A sample of Helium has an initial temperature of 0°C with initial volume of 153 cm3. The temperature is raised to 52°C. Calculate new volume of Helium.",
     {"V2": 182.14}),
]


@pytest.mark.parametrize("question,expected", NUMERICAL_CASES)
def test_solves_paper_numericals(question, expected):
    answers = {a.label: a.value for s in solve_text(question) for a in s.answers}
    assert set(expected) <= set(answers), answers
    for label, value in expected.items():
        assert answers[label] == pytest.approx(value, rel=0.005), label


@pytest.mark.parametrize("question", [
    "What molarity of KNO3 needed to make from 2 molar solution from 0.1 molar in 500 ml.",  # ambiguous wording
    "Explain molarity with the help of formulae.",
    "In an equilibrium mixture the concentration of hydrogen is 0.04 moles per dm3. Find Kc.",
])
def test_refuses_to_guess(question):
    assert solve_text(question) == []


def test_formula_parsing():
    assert element_counts("Ca(OH)2") == {"Ca": 1, "O": 2, "H": 2}
    assert molar_mass("CuSO4.5H2O") == pytest.approx(249.5)
    assert molar_mass("H₂SO₄") == 98


@pytest.mark.parametrize("bad", ["", "Xy2", "H2)(", "__import__('os')", "2+2", "Ca(OH2"])
def test_rejects_invalid_formulas(bad):
    with pytest.raises(FormulaError):
        molar_mass(bad)


def test_units_are_converted_and_checked():
    assert to_base(500, "cm3", "volume") == pytest.approx(0.5)
    assert to_base(760, "mm of Hg", "pressure") == pytest.approx(1.0)
    assert to_base(27, "°C", "temperature") == 300
    with pytest.raises(UnitError):
        to_base(5, "g", "volume")
    with pytest.raises(UnitError):
        to_base(5, "furlong", "length")


@pytest.mark.parametrize("inputs", [
    {"moles": {"value": 1, "unit": "g"}, "volume": {"value": 1, "unit": "dm3"}},  # wrong dimension
    {"moles": {"value": 1, "unit": "mol"}},  # missing value
    {"moles": {"value": 1, "unit": "mol"}, "volume": {"value": 0, "unit": "dm3"}},  # division by zero
    {"moles": {"value": "1; import os", "unit": "mol"}, "volume": {"value": 1, "unit": "dm3"}},
    {"moles": {"value": float("inf"), "unit": "mol"}, "volume": {"value": 1, "unit": "dm3"}},
])
def test_invalid_solver_input_is_rejected(inputs):
    with pytest.raises((SolverError, ValueError)):
        solve("molarity", inputs)


def test_unknown_formula_is_rejected():
    with pytest.raises(SolverError):
        solve("eval", {})


def test_physics_formulas_share_the_framework():
    result = solve("speed", {"distance": {"value": 1, "unit": "km"}, "time": {"value": 100, "unit": "s"}})
    assert result.answers[0].value == pytest.approx(10)
    force = solve("force", {"mass": {"value": 2, "unit": "kg"}, "acceleration": {"value": 3, "unit": "m/s2"}})
    assert force.answers[0].value == pytest.approx(6)


@pytest.mark.parametrize("answer,value_ok,unit_ok", [
    ("M = 0.0352/0.125 = 0.28 M", True, True),
    ("molarity is 0.282 mol/dm3", True, True),
    ("the answer is 0.28", True, False),
    ("0.28 grams", True, False),
    ("0.82 M", False, False),
    ("no idea", False, False),
])
def test_checks_value_and_unit(answer, value_ok, unit_ok):
    check = check_value(answer, "molarity", 0.282, "mol/dm3")
    assert (check.value_correct, check.unit_correct) == (value_ok, unit_ok)


def test_labelled_values_must_not_be_swapped():
    right = "pH = -log(0.01) = 2\npOH = 14 - 2 = 12"
    swapped = "pH = 12\npOH = 2"
    assert check_value(right, "pH", 2, "", require_labels=True).value_correct
    assert check_value(right, "pOH", 12, "", require_labels=True).value_correct
    assert not check_value(swapped, "pH", 2, "", require_labels=True).value_correct
