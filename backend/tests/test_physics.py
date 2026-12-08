"""Physics support: syllabus layout, scans with missing pages, units and paper imports."""
import copy

import pytest
from sqlalchemy import select

from app.db import models as m
from app.ingestion.curriculum import parse_physics_text
from app.ingestion.papers import import_past_file
from app.ingestion.pdf import PageText
from app.ingestion.textbooks import apply_transcriptions, printed_page, store_textbook
from app.services.evaluation.marker import evaluate
from app.services.evaluation.numerical import check_value, find_values
from app.services.solver import solve_text

from .conftest import BOOK, PAGES, PAST

SYLLABUS = """
List of Contents
16. Unit # 1 Physical Quantities and Measurement 14-15
Section 1 Mechanics
Students are expected to possess investigation skills in time measurement.
UNIT # 1 Physical Quantities and Measurement
Major Concepts (21 periods)
• Introduction to Physics
ÒLearning outcomes:
Understanding
The students will:
• describe the crucial role of Physics in Science and
Society.
14 National Curriculum for Physics IX-X
ÒInvestigation Skills/ Laboratory work
• measure the thickness of a metal strip.
Section 4 Electricity
Overview text that belongs to no unit.
Unit – 13 Electrostatics
ÒScience, Technology and Society Connections
• list the uses of capacitors in appliances.
LIST OF PRACTICAL FOR IX-X GRADES
• this is not a learning outcome at all.
"""


def test_physics_syllabus_outcomes_are_grouped_by_unit():
    chapters = parse_physics_text(SYLLABUS)
    assert sorted(chapters) == [1, 13]
    first = [(o.category, o.text) for o in chapters[1].outcomes]
    assert first == [
        ("Understanding", "describe the crucial role of Physics in Science and Society."),
        ("Skills", "measure the thickness of a metal strip."),
    ]
    assert [o.text for o in chapters[13].outcomes] == ["list the uses of capacitors in appliances."]


def test_printed_pages_follow_offset_changes():
    book = {"page_offset": 8, "offset_changes": [{"from_pdf": 72, "offset": 6}]}
    assert [printed_page(book, n) for n in (9, 71, 72, 241)] == [1, 63, 66, 235]


@pytest.mark.parametrize("answer,expected,unit", [
    ("F = 0.48 N", 0.48, "N"), ("W = 1060 joules", 1060, "J"), ("W = 1.06 kJ", 1060, "J"),
    ("q = 3.4 C", 3.4, "C"), ("I = 3 A", 3, "A"), ("angle = 42°", 42, "°"), ("angle is 42 degrees", 42, "°"),
    ("M = 6 × 10^24 kg", 6e24, "kg"), ("M = 6 × 10²⁴ kg", 6e24, "kg"), ("T = 4.91 s", 4.91, "s"),
    ("v = 340 m/s", 340, "m/s"), ("a = 5 m/s²", 5, "m/s2"),
])
def test_physics_answers_are_read_with_their_units(answer, expected, unit):
    check = check_value(answer, "result", expected, unit)
    assert check.value_correct and check.unit_correct, (check, find_values(answer))


def test_wrong_physics_unit_is_noticed():
    check = check_value("F = 0.48 J", "force", 0.48, "N")
    assert check.value_correct and not check.unit_correct


@pytest.mark.parametrize("answer,expected_marks", [
    ("F = 12 N", 0),  # wrong result and no working
    ("F = 0.48 N", 1),  # right result, no working
    ("F = ILB sin θ\nF = 0.48 N", 2.5),  # a formula earns part of the working marks
    ("F = 6 x 2 x 0.04 = 0.48 N", 4),
])
def test_a_bare_result_earns_no_working_marks(seeded, library, answer, expected_marks):
    question = seeded.scalar(select(m.Question).where(m.Question.key == "chemistry-9-2022-annual-B-1"))
    question.numeric_spec = [{"label": "force", "value": 0.48, "unit": "N", "marks": 1}]
    question.marks = 4
    assert evaluate(seeded, library, question, answer).marks_awarded == expected_marks


def test_chemistry_calculator_is_not_applied_to_physics():
    question = "A gas of 2 dm3 at 27°C is heated to 42°C. Calculate the new volume."
    assert solve_text(question) and solve_text(question, "physics") == []


def test_missing_scan_pages_do_not_shift_citations(seeded):
    book = copy.deepcopy(BOOK)
    book["offset_changes"] = [{"from_pdf": 6, "offset": 0}]
    store_textbook(seeded, book, PAGES, None)
    printed = seeded.scalars(select(m.TextbookPage.printed_page).order_by(m.TextbookPage.pdf_page)).all()
    assert printed == [1, 2, 3, 6, 7]


def test_transcribed_pages_replace_ocr_only_when_the_file_exists(tmp_path):
    (tmp_path / "typed.txt").write_text("a ∝ F/m", encoding="utf-8")
    book = {"key": "b", "transcriptions": [{"pdf_page": 2, "file": "typed.txt"}, {"pdf_page": 1, "file": "absent.txt"}]}
    pages = [PageText(1, "first", "rapidocr", 0.9), PageText(2, "misread", "rapidocr", 0.5)]
    result = apply_transcriptions(book, pages, tmp_path)
    assert [(p.text, p.extraction) for p in result] == [("first", "rapidocr"), ("a ∝ F/m", "transcribed")]
    with pytest.raises(ValueError):
        apply_transcriptions({"key": "b", "transcriptions": [{"pdf_page": 3, "file": "typed.txt"}]}, pages, tmp_path)


def test_paper_file_records_where_its_answers_came_from(seeded):
    data = copy.deepcopy(PAST)
    data["answer_source"] = "unofficial_web"
    data["papers"] = [{
        "year": 2025, "exam_type": "unspecified", "scans": [{"file": "past_papers/test.pdf", "url": "https://example.org"}],
        "mcq": [[1, 5, "Which one spreads?", ["a", "b", "c", "d"], "A", None],
                [2, 5, "Which one is unclear?", ["a", "b", "c", "d"], None, None, "No answer is stored."]],
        "short": [], "long": [["1", "", 5, 7, "Describe diffusion in detail."]],
    }]
    import_past_file(seeded, data)
    rows = {q.key.split("2025-unspecified-")[1]: q for q in seeded.scalars(
        select(m.Question).where(m.Question.key.like("%2025-unspecified-%")))}
    assert (rows["A-1"].answer_source, rows["A-1"].review_status) == ("unofficial_web", "unreviewed")
    assert (rows["A-2"].answer_source, rows["A-2"].review_status) == ("none", "flagged")
    assert rows["C-1"].question_number == "1"
    title = rows["A-1"].paper.source.title
    assert title == "BISE Peshawar Chemistry Class 9, 2025 (full paper)"
