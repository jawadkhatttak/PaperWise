"""Extract end-of-chapter exercise questions from the OCR text of a textbook.

Parsing scanned text is imperfect, so only items that parse cleanly are imported and
all of them stay 'unreviewed' until a person checks them against the page.
"""
import logging
import re
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import models as m
from app.ingestion.cleaning import clean_page, join_lines
from app.ingestion.common import upsert
from app.ingestion.papers import HUMAN_STATUSES

log = logging.getLogger(__name__)

_START = re.compile(r"^\W*(?:[A-C]\s*\.\s*)?(?:exercises?|multiple\s*choice\s*questions?|encircle.*|choose\s+the\s+correct.*)\W*$", re.IGNORECASE)
_SHORT = re.compile(r"^\W*(?:[A-C]\s*\.\s*)?short\s*(?:answer\s*)?questions?\W*$", re.IGNORECASE)
_LONG = re.compile(r"^\W*(?:[A-C]\s*\.\s*)?long\s*(?:answer\s*)?questions?\W*$", re.IGNORECASE)
_END = re.compile(r"^\W*(?:project\s*work|numericals?|think[\s-]*tank|additional\s+projects?)\b", re.IGNORECASE)
# Item numbers: "iv." / "(iv)" / "Vili." (OCR) / "3."
_ITEM = re.compile(r"^\(?\s*([ivxlIVXL]{1,6}|\d{1,2})\s*(?:\)|\.)\s*(.*)$")
_OPTION = re.compile(r"(?:\(\s*([abcd])\s*\)|(?<![A-Za-z(])([abcd])\))\s*", re.IGNORECASE)
# Options printed as "a. text" (used when the "(a)" style is absent).
_DOTTED_OPTION = re.compile(r"(?<![A-Za-z0-9])([abcd])\.\s*(?=\S)")
_INSTRUCTION = re.compile(r"^(answer\s+(briefly\s+)?the\s+following|choose\s+the|encircle|give\s+short)", re.IGNORECASE)


@dataclass
class ExerciseItem:
    kind: str  # mcq | short | long
    number: int  # the printed item number, or a running count when it could not be read
    page: int
    lines: list[str] = field(default_factory=list)
    numbered: bool = False  # True when the printed number was read reliably
    text: str = ""
    options: list[str] | None = None


_NUMERALS = ("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx").split()


def item_number(label: str) -> int | None:
    """Value of a printed item label such as 'iv' or '4'; None if OCR garbled it."""
    label = label.lower()
    if label.isdigit():
        return int(label)
    return _NUMERALS.index(label) + 1 if label in _NUMERALS else None


def parse_mcq(block: str) -> tuple[str, list[str]] | None:
    """Return (stem, four options) only when markers a, b, c, d appear once each, in order."""
    for pattern in (_OPTION, _DOTTED_OPTION):
        matches = list(pattern.finditer(block))
        letters = [next(g for g in x.groups() if g).lower() for x in matches]
        if letters == ["a", "b", "c", "d"]:
            break
    else:
        return None
    stem = block[: matches[0].start()].strip()
    ends = [x.start() for x in matches[1:]] + [len(block)]
    options = [block[x.end() : end].strip(" ,;") for x, end in zip(matches, ends)]
    if len(stem) < 8 or any(not 0 < len(o) <= 160 for o in options) or len({o.lower() for o in options}) != 4:
        return None
    return stem, options


_PRINTED_ANSWER = re.compile(r"\(\s*Ans(?:wer)?\s*[.:]?\s*(.+?)\)\s*$", re.IGNORECASE)


def split_printed_answer(text: str) -> tuple[str, str]:
    """Remove a trailing '(Ans: ...)' so the question does not give itself away."""
    match = _PRINTED_ANSWER.search(text)
    if not match:
        return text, ""
    return text[: match.start()].rstrip(), match.group(1).strip()


def parse_exercises(pages: list[tuple[int, list[str]]]) -> list[ExerciseItem]:
    """``pages`` is (printed page, cleaned lines) for one chapter."""
    items: list[ExerciseItem] = []
    mode: str | None = None
    counters = {"mcq": 0, "short": 0, "long": 0}
    current: ExerciseItem | None = None

    def finish() -> None:
        nonlocal current
        if current:
            block = join_lines(current.lines).strip()
            if current.kind == "mcq":
                parsed = parse_mcq(block)
                if parsed:
                    current.text, current.options = parsed
                    items.append(current)
            elif 15 <= len(block) <= 600:
                current.text = block
                items.append(current)
        current = None

    for page, lines in pages:
        for line in lines:
            if mode is None:
                if _START.match(line):
                    mode = "mcq"
                continue
            if _SHORT.match(line) or _LONG.match(line):
                finish()
                mode = "short" if _SHORT.match(line) else "long"
                continue
            if _END.match(line):
                finish()
                return items
            if _START.match(line) or _INSTRUCTION.match(line):
                continue
            item = _ITEM.match(line)
            # A numbered line inside an option list (such as "(iv)") starts the next item.
            printed = item_number(item.group(1)) if item else None
            # Numbered sub-parts such as "(v) Mayonnaise" are out of sequence and stay with
            # the current question; a real next question follows the previous number closely.
            starts_new = item is not None and (
                printed is None or counters[mode] < printed <= counters[mode] + 3
            )
            if starts_new:
                finish()
                counters[mode] = printed or counters[mode] + 1
                current = ExerciseItem(mode, counters[mode], page, [item.group(2)], printed is not None)
            elif current:
                current.lines.append(line)
    finish()
    return items


def import_exercises(session: Session, textbook: m.Textbook, book: dict) -> int:
    """Add or refresh exercise questions. Questions a person verified or rejected are left alone."""
    existing = {
        q.key: q for q in session.scalars(select(m.Question).where(
            m.Question.textbook_id == textbook.id, m.Question.source_type == "textbook_exercise"))
    }
    key = book.get("exercise_answer_key", {}).get("units", {})
    # Printed answers a reviewer doubts: kept as printed, but held back from practice.
    suspect = book.get("exercise_answer_key", {}).get("suspect", {})
    pages = {
        p.printed_page: clean_page(p.text)
        for p in session.scalars(select(m.TextbookPage).where(m.TextbookPage.textbook_id == textbook.id))
    }
    found: set[str] = set()
    for chapter in book["chapters"]:
        number = chapter["number"]
        content = [(p, pages[p]) for p in range(chapter["start"], chapter["end"] + 1) if p in pages]
        answers = key.get(str(number), "")
        for item in parse_exercises(content):
            question_key = f"{textbook.key}-ex-{number}-{item.kind}-{item.number}"
            if question_key in found:
                continue
            found.add(question_key)
            answer, source = None, "none"
            # A printed answer is attached only when the printed question number was read.
            if item.kind == "mcq" and item.numbered and 1 <= item.number <= len(answers):
                answer, source = answers[item.number - 1].upper(), "textbook_answer_key"
            doubt = suspect.get(f"{number}-{item.number}", "") if answer else ""
            text, printed_answer = split_printed_answer(item.text)
            note = "" if item.kind == "mcq" else "Marks are the usual exam value; the textbook does not state them."
            if printed_answer:
                note = f"Answer printed in the textbook (read from a scan): {printed_answer}. {note}"
            question = existing.get(question_key)
            if question and question.review_status in HUMAN_STATUSES:
                continue
            upsert(session, m.Question, {"key": question_key}, {
                "source_type": "textbook_exercise", "textbook_id": textbook.id, "class_id": textbook.class_id,
                "subject_id": textbook.subject_id, "question_type": item.kind, "question_number": str(item.number),
                "text": text, "options": item.options,
                "marks": 1 if item.kind == "mcq" else 4 if item.kind == "short" else None,
                "answer_key": answer, "answer_source": source, "original_chapter": number, "source_page": item.page,
                "answer_note": doubt or note, "review_status": "flagged" if doubt else "unreviewed",
            })
    stale = [q.id for k, q in existing.items() if k not in found and q.review_status not in HUMAN_STATUSES]
    if stale:
        session.execute(delete(m.Question).where(m.Question.id.in_(stale)))
    session.flush()
    log.info("%s: %d exercise questions parsed", textbook.key, len(found))
    return len(found)
