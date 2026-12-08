"""Teacher decisions: applied from a file, safe to re-apply, and never lost on re-import."""
import copy
import json

import pytest
from sqlalchemy import select

from app.db import models as m
from app.ingestion.papers import import_model_file, import_past_file
from app.ingestion.reviews import ReviewError, apply_reviews
from app.services.evaluation.marker import evaluate
from app.services.question_views import eligible_query

from .conftest import MODEL, PAST

MCQ = "chemistry-9-2022-annual-A-2"  # flagged in the test data
OTHER = "chemistry-9-2022-annual-A-1"
WRITTEN = "chemistry-9-2023-model-B-1-i"


def row(db, key):
    return db.scalar(select(m.Question).where(m.Question.key == key))


def reviews(tmp_path, *decisions):
    path = tmp_path / "reviews.json"
    path.write_text(json.dumps({"decisions": list(decisions)}), encoding="utf-8")
    return path


def test_decisions_set_answers_status_and_notes(seeded, library, tmp_path):
    path = reviews(
        tmp_path,
        {"key": MCQ, "decision": "approve", "answer": "B", "note": "B is right."},
        {"key": OTHER, "decision": "reject", "note": "Do not use."},
        {"key": "not-imported", "decision": "hold"},
    )
    assert apply_reviews(seeded, path) == {"approve": 1, "reject": 1, "hold": 0, "release": 0, "missing": 1}
    approved = row(seeded, MCQ)
    assert (approved.review_status, approved.answer_key, approved.answer_source) == ("verified", "B", "teacher_review")
    assert row(seeded, OTHER).review_status == "rejected"
    result = evaluate(seeded, library, approved, "B")
    assert result.correct and not result.official_scheme
    assert result.answer_note == "Answer checked by a teacher. B is right."
    eligible = {q.key for q in seeded.scalars(eligible_query(seeded, 9, "chemistry", include_unchecked=True)).unique()}
    assert OTHER not in eligible, "a rejected question is never offered"


def test_decisions_survive_a_new_import(seeded, tmp_path):
    path = reviews(
        tmp_path,
        {"key": MCQ, "decision": "approve", "answer": "B", "note": "B is right."},
        {"key": WRITTEN, "decision": "approve", "note": "Unit corrected.",
         "points": [{"index": 1, "expected": "The corrected point."}]},
    )
    apply_reviews(seeded, path)
    import_past_file(seeded, copy.deepcopy(PAST))
    import_model_file(seeded, copy.deepcopy(MODEL))
    apply_reviews(seeded, path)
    seeded.expire_all()
    assert (row(seeded, MCQ).answer_key, row(seeded, MCQ).review_status) == ("B", "verified")
    scheme = row(seeded, WRITTEN).marking_scheme
    assert scheme.points[1]["expected"] == "The corrected point." and scheme.note == "Unit corrected."
    assert len(scheme.points) == 3 and scheme.points[0]["expected"] != "The corrected point."


def test_released_question_is_usable_but_not_marked_as_checked(seeded, library, tmp_path):
    apply_reviews(seeded, reviews(
        tmp_path, {"key": MCQ, "decision": "release", "answer": "B", "also_accept": ["C", "A"], "note": "Three fit."},
    ))
    question = row(seeded, MCQ)
    assert (question.review_status, question.answer_source) == ("unreviewed", "unofficial_ai")
    eligible = {q.key for q in seeded.scalars(eligible_query(seeded, 9, "chemistry", include_unchecked=True)).unique()}
    assert MCQ in eligible
    for choice, expected in (("A", True), ("B", True), ("C", True), ("D", False), ("", False)):
        result = evaluate(seeded, library, question, choice)
        assert result.correct is expected, choice
    assert result.correct_answer.startswith("B. ") and "also accepted: A. " in result.correct_answer
    assert "teacher" not in result.answer_note and "Three fit." in result.answer_note


@pytest.mark.parametrize("decision", [
    {"key": MCQ, "decision": "maybe"},
    {"key": WRITTEN, "decision": "release", "also_accept": ["A"]},
    {"key": MCQ, "decision": "release", "answer": "B", "also_accept": ["B"]},
    {"key": MCQ, "decision": "release", "answer": "B", "also_accept": ["E"]},
    {"key": MCQ, "decision": "approve", "answer": "E"},
    {"key": WRITTEN, "decision": "approve", "answer": "A"},
    {"key": WRITTEN, "decision": "approve", "points": [{"index": 9, "expected": "x"}]},
])
def test_bad_decisions_are_refused(seeded, tmp_path, decision):
    with pytest.raises(ReviewError):
        apply_reviews(seeded, reviews(tmp_path, decision))
