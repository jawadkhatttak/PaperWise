"""Apply review decisions from data/curated/reviews.json.

``approve``, ``reject`` and ``hold`` record a teacher's decision. ``release`` settles a doubtful
answer without a teacher: the question returns to practice but is never marked as checked.

The decisions live in a file, so rebuilding the database or importing again does not lose them.
Question wording is never changed here: a past paper or textbook stays as printed, and any
correction is explained in the note shown with the answer.
"""
import hashlib
import json
import logging
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as m
from app.services.question_views import current_curriculum

log = logging.getLogger(__name__)

STATUS = {"approve": "verified", "reject": "rejected", "hold": "flagged", "release": "unreviewed"}


class ReviewError(ValueError):
    pass


def question_fingerprint(question: m.Question) -> str:
    """A short hash of the wording a person judged, so a later change to it can be noticed."""
    text = question.text + "\x00" + "\x00".join(question.options or [])
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def record_decision(path: Path, question: m.Question, item: dict) -> None:
    """Add or replace this question's entry in the reviews file, so a rebuilt database keeps it.

    ``item`` holds ``decision`` (optional), ``answer``, ``note`` and ``relevance`` as in the file.
    """
    document = (
        json.loads(path.read_text(encoding="utf-8")) if path.exists()
        else {"_about": "Review decisions, re-applied after every import.", "reviewed_by": "", "reviewed_on": "", "decisions": []}
    )
    entry = {"key": question.key, **{k: v for k, v in item.items() if v not in (None, "")},
             "hash": question_fingerprint(question)}
    kept = [d for d in document["decisions"] if d["key"] != question.key]
    # A relevance-only change must not lose an earlier decision about the same question.
    earlier = next((d for d in document["decisions"] if d["key"] == question.key), {})
    document["decisions"] = kept + [{**earlier, **entry}]
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _apply_relevance(session: Session, question: m.Question, status: str, note: str) -> None:
    if status not in m.RELEVANCE_STATUSES:
        raise ReviewError(f"{question.key}: relevance must be one of {', '.join(m.RELEVANCE_STATUSES)}.")
    curriculum = current_curriculum(session)
    row = session.scalar(select(m.QuestionRelevance).where(
        m.QuestionRelevance.question_id == question.id, m.QuestionRelevance.curriculum_version_id == curriculum.id))
    if row is None:
        row = m.QuestionRelevance(question_id=question.id, curriculum_version_id=curriculum.id)
        session.add(row)
    row.status, row.method, row.reviewed, row.note = status, "manual", True, note or "Reviewed by a person."


def _correct_points(question: m.Question, changes: list[dict], note: str) -> None:
    scheme = question.marking_scheme
    if scheme is None:
        raise ReviewError(f"{question.key}: there is no marking scheme to correct.")
    points = [dict(point) for point in scheme.points]
    for change in changes:
        if not 0 <= change["index"] < len(points):
            raise ReviewError(f"{question.key}: marking point {change['index']} does not exist.")
        points[change["index"]]["expected"] = change["expected"]
    scheme.points, scheme.note = points, note


def apply_decision(question: m.Question, item: dict) -> None:
    decision = item.get("decision")
    if item.get("hash") and item["hash"] != question_fingerprint(question):
        log.warning("%s: its wording changed after it was reviewed; check the decision still fits.", question.key)
    if decision not in STATUS:
        raise ReviewError(f"{question.key}: decision must be approve, reject, hold or release.")
    if answer := item.get("answer"):
        if question.question_type != "mcq" or answer not in ("A", "B", "C", "D"):
            raise ReviewError(f"{question.key}: only a multiple choice question takes an answer from A to D.")
        question.answer_key = answer
        if not item.get("keep_source"):
            question.answer_source = "unofficial_ai" if decision == "release" else "teacher_review"
    if decision in ("approve", "release") and question.question_type == "mcq" and not question.answer_key:
        raise ReviewError(f"{question.key}: it cannot be used without an answer.")
    others = item.get("also_accept", [])
    if others and (question.question_type != "mcq" or not set(others) <= set("ABCD") - {question.answer_key}):
        raise ReviewError(f"{question.key}: also_accept takes other options of a multiple choice question.")
    question.also_accepted = "".join(sorted(set(others))) or None
    question.review_status = STATUS[decision]
    question.answer_note = item.get("note", "")
    if item.get("points"):
        _correct_points(question, item["points"], item.get("note", ""))


def apply_reviews(session: Session, path: Path | None = None) -> dict[str, int]:
    """Returns how many questions received each decision, or were not found."""
    path = path or get_settings().curated_dir / "reviews.json"
    counts = {**dict.fromkeys(STATUS, 0), "missing": 0}
    if not path.exists():
        return counts
    for item in json.loads(path.read_text(encoding="utf-8"))["decisions"]:
        question = session.scalar(select(m.Question).where(m.Question.key == item["key"]))
        if question is None:
            counts["missing"] += 1  # for example a textbook that has not been imported yet
            continue
        if item.get("decision"):
            apply_decision(question, item)
            counts[item["decision"]] += 1
        if item.get("relevance"):
            _apply_relevance(session, question, item["relevance"], item.get("note", ""))
    session.flush()
    log.info("Teacher reviews applied: %s", counts)
    return counts
