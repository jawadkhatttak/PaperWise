"""Import curated past papers and model papers from data/curated/papers/*.json.

Re-importing updates the text but keeps any human review decision (verified/rejected).
"""
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as m
from app.ingestion.common import lookup, upsert, upsert_source
from app.ingestion.reviews import apply_reviews
from app.ingestion.paper_schema import check_paper_file
from app.ingestion.pdf import file_sha256

log = logging.getLogger(__name__)

HUMAN_STATUSES = ("verified", "rejected")
# Written on a question that was dropped from its paper file, so a person's own rejection is told apart.
RETIRED_NOTE = "Removed from its paper file; retired automatically."


class PaperValidationError(ValueError):
    pass


def validate_question(q: dict) -> None:
    if not q["text"].strip():
        raise PaperValidationError(f"{q['key']}: empty question text.")
    if q["question_type"] == "mcq":
        if len(q["options"]) != 4 or len(set(q["options"])) != 4:
            raise PaperValidationError(f"{q['key']}: an MCQ needs four distinct options.")
        if q["answer_key"] not in (None, "A", "B", "C", "D"):
            raise PaperValidationError(f"{q['key']}: answer must be A, B, C or D.")
    points = q.get("rubric")
    if points and q.get("marks") and sum(p["marks"] for p in points) > q["marks"] + 1:
        raise PaperValidationError(f"{q['key']}: marking points exceed the question's marks.")


def _save_question(session: Session, data: dict, base: dict) -> m.Question:
    validate_question(data)
    rubric = data.pop("rubric", None)
    scheme_note = data.pop("scheme_note", "")
    scheme_source = data.pop("scheme_source_id", None)
    flagged = data.pop("flagged", False)
    existing = session.scalar(select(m.Question).where(m.Question.key == data["key"]))
    retired = existing is not None and existing.review_status == "rejected" and existing.answer_note == RETIRED_NOTE
    if existing is None or retired or existing.review_status not in HUMAN_STATUSES:
        data["review_status"] = "flagged" if flagged else "unreviewed"
    else:
        # A person may have corrected the answer; the file must not undo that.
        for name in ("answer_key", "answer_note", "answer_source"):
            data.pop(name, None)
    question = upsert(session, m.Question, {"key": data.pop("key")}, {**base, **data})
    if rubric:
        upsert(session, m.MarkingScheme, {"question_id": question.id},
               {"points": rubric, "origin": "official", "source_document_id": scheme_source, "note": scheme_note})
    return question


def _claim_key(key: str, seen: set[str]) -> None:
    """Two papers with the same key would overwrite each other's questions, so refuse the second."""
    if key in seen:
        raise PaperValidationError(
            f"Two papers have the key '{key}' (same subject, class, year and exam type). "
            "The second would overwrite the first; give one a different exam_type."
        )
    seen.add(key)


def _retire_missing(session: Session, paper: m.PastPaper, kept: set[str]) -> int:
    """Questions that a paper file no longer contains must leave practice and search."""
    gone = session.scalars(select(m.Question).where(
        m.Question.past_paper_id == paper.id, m.Question.key.not_in(kept), m.Question.review_status != "rejected"))
    count = 0
    for question in gone:
        question.review_status, question.answer_note = "rejected", RETIRED_NOTE
        count += 1
    if count:
        log.warning("%s: %d question(s) are no longer in the file and were retired.", paper.key, count)
    return count


# Papers of the current import run that name no curriculum (reported once at the end).
_without_curriculum: list[str] = []


def paper_key(data: dict, paper: dict) -> str:
    """``subject-class-year-exam_type``, plus ``-session`` when the file names one.

    A paper without a session keeps the key it always had, so earlier review decisions and the
    questions' keys in students' browsers still match.
    """
    key = f"{data['subject']}-{data['class']}-{paper['year']}-{paper['exam_type']}"
    return f"{key}-{paper['session']}" if paper.get("session") else key


def _paper_row(session: Session, key: str, source: m.SourceDocument, data: dict, paper: dict, documents: list[int]) -> m.PastPaper:
    if "curriculum" not in paper:
        log.debug("%s has no 'curriculum'; filing it under NC-2006.", key)
        _without_curriculum.append(key)
    return upsert(
        session, m.PastPaper, {"key": key},
        {
            "source_document_id": source.id,
            "curriculum_version_id": lookup(session, m.CurriculumVersion, code=paper.get("curriculum", "NC-2006")).id,
            "class_id": lookup(session, m.SchoolClass, level=data["class"]).id,
            "subject_id": lookup(session, m.Subject, code=data["subject"]).id,
            "year": paper["year"], "exam_type": paper["exam_type"], "session": paper.get("session"),
            "board": data.get("board", "BISE Peshawar"), "paper_code": paper.get("paper_code"),
            "note": paper.get("note", ""), "document_ids": documents,
        },
    )


def _document(session: Session, data: dict, relative: str, **values) -> m.SourceDocument:
    path = get_settings().raw_dir / relative
    return upsert_source(
        session, key=relative, file_path=relative, class_level=data["class"], subject_code=data["subject"],
        sha256=file_sha256(path) if path.exists() else None, **values,
    )


def _subject_name(session: Session, code: str) -> str:
    return lookup(session, m.Subject, code=code).name


def _scan_part(file: str) -> str:
    return next((part for part in ("objective", "subjective") if part in file), "full paper")


def import_past_file(session: Session, data: dict, seen: set[str] | None = None) -> int:
    count = 0
    seen = set() if seen is None else seen
    subject = _subject_name(session, data["subject"])
    # Where the MCQ answers came from; none of them is an official board key.
    answer_source = data.get("answer_source", "unofficial_ai")
    for paper in data["papers"]:
        year, level = paper["year"], data["class"]
        documents = [
            _document(
                session, data, scan["file"], kind="past_paper", year=year, exam_type=paper["exam_type"],
                title=f"{data.get('board', 'BISE Peshawar')} {subject} Class {level}, {year}"
                f"{' ' + paper['session'] if paper.get('session') else ''} ({_scan_part(scan['file'])})",
                publisher=f"{data.get('board', 'BISE Peshawar')} (scan hosted by " + data.get("source_site", "a third party") + ")",
                source_url=scan["url"], provenance="third_party",
                license_note="Third-party scan of an examination paper. For local personal use; do not redistribute.",
            )
            for scan in paper["scans"]
        ]
        key = paper_key(data, paper)
        _claim_key(key, seen)
        row = _paper_row(session, key, documents[-1], data, paper, [d.id for d in documents])
        base = {
            "source_type": "past_paper", "past_paper_id": row.id, "class_id": row.class_id, "subject_id": row.subject_id,
        }
        for number, chapter, text, options, answer, mark, *note in paper["mcq"]:
            comments = list(note)
            if mark and mark != answer and not comments:
                comments.append(f"The scan marks option {mark}.")
            _save_question(session, {
                "key": f"{key}-A-{number}", "question_type": "mcq", "section_label": "A",
                "question_number": str(number), "text": text, "options": options, "marks": 1, "answer_key": answer,
                "answer_source": answer_source if answer else "none", "answer_note": " ".join(comments),
                "original_chapter": chapter,
                # Disagreements and doubtful items stay out of practice until a person checks them.
                "flagged": bool(comments),
            }, base)
            count += 1
        for number, chapter, marks, text in paper["short"]:
            _save_question(session, {
                "key": f"{key}-B-{number}", "question_type": "short", "section_label": "B",
                "question_number": str(number), "text": text, "marks": marks, "original_chapter": chapter,
            }, base)
            count += 1
        for number, part, chapter, marks, text in paper["long"]:
            _save_question(session, {
                "key": f"{key}-C-{number}{part}", "question_type": "long", "section_label": "C",
                "question_number": f"{number}({part})" if part else str(number), "text": text, "marks": marks,
                "original_chapter": chapter,
            }, base)
            count += 1
        session.flush()
        _retire_missing(session, row, _keys_of(paper, key))
    return count


def _keys_of(paper: dict, key: str) -> set[str]:
    return (
        {f"{key}-A-{q[0]}" for q in paper["mcq"]} | {f"{key}-B-{q[0]}" for q in paper["short"]}
        | {f"{key}-C-{q[0]}{q[1]}" for q in paper["long"]}
    )


def import_model_file(session: Session, data: dict, seen: set[str] | None = None) -> int:
    paper, level = data["paper"], data["class"]
    common = {"year": paper["year"], "exam_type": "model", "publisher": "BISE Peshawar", "provenance": "official"}
    subject = _subject_name(session, data["subject"])
    source = _document(session, data, paper["paper_pdf"], kind="model_paper",
                       title=f"BISE Peshawar {subject} Class {level} {paper['label']}", source_url=paper["paper_url"], **common)
    scheme = _document(session, data, paper["scheme_pdf"], kind="marking_scheme",
                       title=f"Marking scheme, {subject} Class {level} {paper['label']}", source_url=paper["scheme_url"], **common)
    key = f"{data['subject']}-{level}-{paper['year']}-model"
    _claim_key(key, set() if seen is None else seen)
    row = _paper_row(session, key, source, data, paper, [source.id, scheme.id])
    base = {"source_type": "model_paper", "past_paper_id": row.id, "class_id": row.class_id, "subject_id": row.subject_id}
    count = 0
    for number, chapter, text, options, answer, *note in data["mcq"]:
        _save_question(session, {
            "key": f"{key}-A-{number}", "question_type": "mcq", "section_label": "A", "question_number": str(number),
            "text": text, "options": options, "marks": 1, "answer_key": answer,
            "answer_source": "official_marking_scheme", "answer_note": " ".join(note),
            "original_chapter": chapter, "flagged": bool(note),
        }, base)
        count += 1
    for item in data["written"]:
        section, number, part = item["section"], item["q"], item["part"]
        _save_question(session, {
            "key": f"{key}-{section}-{number}-{part}", "question_type": "short" if section == "B" else "long",
            "section_label": section, "question_number": f"{number}({part})", "text": item["text"],
            "marks": item["marks"], "original_chapter": item["chapter"], "answer_source": "official_marking_scheme",
            "numeric_spec": item.get("numeric"), "self_mark": item.get("self_mark", False),
            # A doubtful official scheme keeps the question out of practice until checked.
            "flagged": item.get("flagged", False),
            "answer_note": item.get("scheme_note", "") if item.get("flagged") else "",
            "rubric": [{"marks": mk, "label": label, "expected": expected} for mk, label, expected in item["rubric"]],
            "scheme_note": item.get("scheme_note", ""), "scheme_source_id": scheme.id,
        }, base)
        count += 1
    session.flush()
    kept = {f"{key}-A-{q[0]}" for q in data["mcq"]} | {f"{key}-{i['section']}-{i['q']}-{i['part']}" for i in data["written"]}
    _retire_missing(session, row, kept)
    return count


def import_paper_file(session: Session, path: Path, seen: set[str] | None = None) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    check_paper_file(data, path.name)
    count = import_model_file(session, data, seen) if "paper" in data else import_past_file(session, data, seen)
    session.flush()
    log.info("Imported %d questions from %s", count, path.name)
    return count


def import_all_papers(session: Session) -> int:
    folder = get_settings().curated_dir / "papers"
    seen: set[str] = set()
    _without_curriculum.clear()
    count = sum(import_paper_file(session, path, seen) for path in sorted(folder.glob("*.json")))
    if _without_curriculum:
        log.warning("%d paper(s) name no 'curriculum' and were filed under NC-2006; add the code to new files.",
                    len(_without_curriculum))
    orphans = set(session.scalars(select(m.PastPaper.key))) - seen
    if orphans:  # nothing is deleted: a paper may live in a file that is not in this folder
        log.warning("%d paper(s) in the database are in no file of %s: %s", len(orphans), folder, ", ".join(sorted(orphans)))
    apply_reviews(session)  # a fresh import must not undo what a teacher decided
    return count
