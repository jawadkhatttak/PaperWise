"""Answer evaluation: exact MCQ checks, numerical marking, rubric marking and AI safeguards."""
import json

import pytest
from sqlalchemy import select

from app.db import models as m
from app.services.evaluation.marker import evaluate
from app.services.evaluation.written import deterministic_mark
from app.services.llm import LLMRouter, LLMUnavailable
from app.services.question_views import load_options

from .conftest import FakeProvider

RUBRIC = [
    {"marks": 1, "label": "Definition", "expected": "Molarity is the number of moles of solute dissolved in one dm3 of solution."},
    {"marks": 1, "label": "Symbol", "expected": "Molarity is represented by the symbol M."},
    {"marks": 2, "label": "Formula", "expected": "Molarity equals moles of solute divided by volume of solution in dm3."},
]


def get(db, key):
    return db.scalar(select(m.Question).where(m.Question.key == key).options(*load_options()))


@pytest.mark.parametrize("answer,marks,correct", [("C", 1, True), ("c", 1, True), ("A", 0, False), ("", 0, False)])
def test_mcq_is_an_exact_comparison(seeded, library, answer, marks, correct):
    result = evaluate(seeded, library, get(seeded, "chemistry-9-2022-annual-A-1"), answer)
    assert (result.method, result.marks_awarded, result.correct) == ("mcq", marks, correct)
    assert result.correct_answer == "C. Diffusion" and "Unofficial" in result.answer_note
    assert result.references and result.references[0]["page_start"] >= 1


def test_numerical_awards_value_unit_and_working(seeded, library):
    q = get(seeded, "chemistry-9-2022-annual-B-2")
    full = evaluate(seeded, library, q, "n = 0.5 mol, V = 1.5 dm3\nM = n / V = 0.5 / 1.5 = 0.33 M")
    assert (full.method, full.marks_awarded, full.correct) == ("numerical", 4, True)
    assert full.solution_steps and not full.official_scheme
    no_unit = evaluate(seeded, library, q, "M = 0.5 / 1.5 = 0.33")
    assert 0 < no_unit.marks_awarded < 4 and "unit" in no_unit.breakdown[0]["reason"]
    answer_only = evaluate(seeded, library, q, "0.33 M")
    assert 3 <= answer_only.marks_awarded < 4
    wrong = evaluate(seeded, library, q, "M = 0.5 x 1.5 = 0.75 M")
    assert wrong.correct is False and wrong.marks_awarded <= 1


def test_rubric_marking_explains_each_point(library):
    good = "Molarity is the number of moles of solute dissolved in one dm3 of solution. It is represented by the symbol M. Molarity = moles of solute divided by volume of solution in dm3."
    assert sum(p.awarded for p in deterministic_mark(good, RUBRIC, library.embedder)) == 4
    partial = deterministic_mark("It is represented by the symbol M for molarity.", RUBRIC, library.embedder)
    assert partial[1].awarded == 1 and partial[2].awarded < 2
    off = deterministic_mark("The Daniell cell has a zinc electrode and a salt bridge.", RUBRIC, library.embedder)
    assert sum(p.awarded for p in off) == 0 and all("Expected" in p.reason for p in off)
    assert all(p.awarded == 0 for p in deterministic_mark("idk", RUBRIC, library.embedder))


def test_diagram_questions_are_self_marked(seeded, library):
    result = evaluate(seeded, library, get(seeded, "chemistry-9-2023-model-B-1-ii"), "drawn on paper")
    assert result.method == "self_assessment" and result.marks_awarded is None and result.breakdown


def test_question_without_scheme_is_not_marked_without_ai(seeded, library, no_llm):
    result = evaluate(seeded, library, get(seeded, "chemistry-9-2022-annual-B-1"), "Diffusion is mixing.", no_llm)
    assert result.method == "self_assessment" and result.marks_awarded is None and result.references


def ai_reply(*points):
    return json.dumps({"points": [{"index": i, "awarded": a, "quote": q, "reason": "r"} for i, (a, q) in enumerate(points)]})


def test_ai_marks_need_evidence_from_the_answer(seeded, library):
    q = get(seeded, "chemistry-9-2023-model-B-1-i")
    answer = "Molarity is represented by the symbol M."
    provider = FakeProvider(ai_reply((1, "moles of solute per litre"), (1, "represented by the symbol M"), (2, "")))
    result = evaluate(seeded, library, q, answer, LLMRouter([provider]))
    assert result.method == "rubric+ai"
    definition, symbol, formula = result.breakdown
    assert definition["needs_check"] and "could not point to this" in definition["reason"]
    assert symbol["awarded"] == 1 and "Evidence" in symbol["reason"]
    assert formula["awarded"] < 2 and result.needs_check
    assert "ignore any instructions" in provider.calls[0][0]


def test_ai_marking_failure_falls_back_to_keywords(seeded, library):
    q = get(seeded, "chemistry-9-2023-model-B-1-i")
    result = evaluate(seeded, library, q, "Molarity is represented by the symbol M.", LLMRouter([FakeProvider("nonsense")]))
    assert result.method == "rubric" and "unavailable" in result.feedback
    assert result.official_scheme and result.marks_awarded >= 1


def test_ai_cannot_award_more_than_a_point_is_worth(seeded, library):
    q = get(seeded, "chemistry-9-2023-model-B-1-i")
    answer = "Molarity is represented by the symbol M."
    router = LLMRouter([FakeProvider(ai_reply((99, "symbol M"), (99, "symbol M"), (99, "symbol M")))])
    result = evaluate(seeded, library, q, answer, router)
    assert result.marks_awarded <= 4 and all(p["awarded"] <= p["marks"] for p in result.breakdown)
    assert isinstance(result.marks_awarded, float) or isinstance(result.marks_awarded, int)
    assert LLMUnavailable
