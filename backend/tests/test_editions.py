"""Phase 2: two papers in a year, and two editions of a textbook."""
import copy
import json

import pytest
from sqlalchemy import select

from app.db import models as m
from app.ingestion.catalog import import_catalog
from app.ingestion.paper_schema import check_paper_file
from app.ingestion.papers import PaperValidationError, import_past_file, paper_key
from app.ingestion.textbooks import store_textbook, validate_textbook_set
from app.services.library import Library
from app.services.practice import practice_session
from app.services.question_views import eligible_query

from .conftest import BOOK, MODEL, PAGES, PAST, past_paper

REAL_PAPERS = __import__("pathlib").Path(__file__).resolve().parents[2] / "data" / "curated" / "papers"


# --- E6: papers ----------------------------------------------------------------------------------

def test_a_paper_without_a_session_keeps_its_old_key():
    paper = {"year": 2022, "exam_type": "annual"}
    assert paper_key({"subject": "chemistry", "class": 9}, paper) == "chemistry-9-2022-annual"
    assert paper_key({"subject": "physics", "class": 10}, {**paper, "session": "re-appear"}) == "physics-10-2022-annual-re-appear"


def test_a_second_paper_of_the_same_year_imports_beside_the_first(seeded):
    second = past_paper(2022, mcqs=[[1, 5, "A question only in the reappear paper?", ["a", "b", "c", "d"], "B", "B"]])
    second["session"] = "reappear"
    data = {**copy.deepcopy(PAST), "papers": [second]}
    import_past_file(seeded, data)
    keys = set(seeded.scalars(select(m.PastPaper.key)))
    assert {"chemistry-9-2022-annual", "chemistry-9-2022-annual-reappear"} <= keys
    question = seeded.scalar(select(m.Question).where(m.Question.key == "chemistry-9-2022-annual-reappear-A-1"))
    assert question.paper.session == "reappear"
    # The first paper's questions are untouched.
    assert seeded.scalar(select(m.Question).where(m.Question.key == "chemistry-9-2022-annual-A-1")) is not None


def test_the_board_comes_from_the_file(seeded):
    data = {**copy.deepcopy(PAST), "board": "BISE Test", "papers": [past_paper(2020, mcqs=[[1, 5, "Q?", ["a", "b", "c", "d"], "A", "A"]])]}
    import_past_file(seeded, data)
    assert seeded.scalar(select(m.PastPaper).where(m.PastPaper.year == 2020)).board == "BISE Test"


GOOD = {"class": 9, "subject": "chemistry", "papers": [past_paper(2022, mcqs=[[1, 5, "Q?", ["a", "b", "c", "d"], "A", "A"]])]}


def test_a_well_formed_file_passes():
    check_paper_file(copy.deepcopy(GOOD))
    check_paper_file(copy.deepcopy(PAST))
    check_paper_file(copy.deepcopy(MODEL))


@pytest.mark.parametrize("change, message", [
    (lambda d: d["papers"][0]["mcq"][0].__setitem__(3, ["a", "b", "c"]), "four non-empty options"),
    (lambda d: d["papers"][0]["mcq"][0].__setitem__(4, "E"), "A, B, C, D or null"),
    (lambda d: d["papers"][0]["mcq"][0].__setitem__(1, "five"), "whole numbers"),
    (lambda d: d["papers"][0].__setitem__("year", "2022"), "year"),
    (lambda d: d["papers"][0].__setitem__("scans", []), "scans"),
    (lambda d: d["papers"][0].__setitem__("session", "Fresh Group"), "session"),
    (lambda d: d["papers"][0]["short"].append(["1", 5, 4]), "at least 4"),
    (lambda d: d["papers"][0]["long"].append(["12", 1, 5, 3, "text"]), "Long question"),
    (lambda d: d.pop("subject"), "subject"),
])
def test_a_malformed_file_is_refused_with_a_clear_message(change, message):
    data = copy.deepcopy(GOOD)
    change(data)
    with pytest.raises(PaperValidationError, match=message):
        check_paper_file(data, "test.json")


def test_a_model_paper_needs_its_marking_scheme():
    data = copy.deepcopy(MODEL)
    data["written"][0]["rubric"] = []
    with pytest.raises(PaperValidationError, match="rubric"):
        check_paper_file(data)


@pytest.mark.skipif(not REAL_PAPERS.exists(), reason="the paper files are not in this copy")
def test_every_local_paper_file_is_valid():
    for path in sorted(REAL_PAPERS.glob("*.json")):
        check_paper_file(json.loads(path.read_text(encoding="utf-8")), path.name)


# --- E5: editions ---------------------------------------------------------------------------------

def book(key, file, active=True):
    return {**copy.deepcopy(BOOK), "key": key, "file": file, "is_active": active}


def test_two_active_editions_of_one_book_are_refused():
    with pytest.raises(ValueError, match="both active"):
        validate_textbook_set([book("a-2023", "a.pdf"), book("a-2026", "b.pdf")])
    validate_textbook_set([book("a-2023", "a.pdf", active=False), book("a-2026", "b.pdf")])


def test_two_editions_may_not_share_a_file():
    with pytest.raises(ValueError, match="same file"):
        validate_textbook_set([book("a-2023", "a.pdf", active=False), book("a-2026", "a.pdf")])


def test_the_real_catalogue_has_one_active_edition_per_book():
    from app.ingestion.catalog import load_catalog

    validate_textbook_set(load_catalog()["textbooks"])


NEW_PAGES = [
    type(PAGES[0])(3, "Unit 5 Physical States of Matter\n5.1 Diffusion\nDiffusion in the new edition is the mixing of "
                      "particles of different substances caused by their random motion.", "text_layer"),
    *PAGES[1:],
]


def test_a_retired_edition_is_not_searched_or_offered(seeded, embedder):
    old = seeded.scalar(select(m.Textbook).where(m.Textbook.key == "test-book-9"))
    # Exercise questions that belong to the old edition.
    exercise = m.Question(
        key="old-ex", source_type="textbook_exercise", textbook_id=old.id, class_id=old.class_id, subject_id=old.subject_id,
        question_type="short", text="Why is air called a solution?", marks=4, answer_source="none", original_chapter=6)
    exercise.relevance.append(m.QuestionRelevance(
        curriculum_version_id=old.curriculum_version_id, status="current", method="chapter_mapping"))
    seeded.add(exercise)
    seeded.flush()
    assert "old-ex" in {q.key for q in seeded.scalars(eligible_query(seeded, 9, "chemistry")).unique()}

    new = copy.deepcopy(BOOK) | {"key": "test-book-9-2026", "file": "textbooks/test-2026.pdf", "academic_year": "2026-27"}
    store_textbook(seeded, new, NEW_PAGES, None)
    old.is_active = False
    seeded.flush()

    library = Library(embedder=embedder, persist=False, check_every=0)
    documents = library.chunks(seeded).documents
    active_ids = set(seeded.scalars(
        select(m.TextbookChunk.id).join(m.Textbook).where(m.Textbook.key == "test-book-9-2026")))
    assert {d.id for d in documents} == active_ids and any("new edition" in d.text for d in documents)
    assert "old-ex" not in {q.key for q in seeded.scalars(eligible_query(seeded, 9, "chemistry")).unique()}
    assert exercise.review_status != "rejected"  # kept as history


def test_importing_a_new_edition_leaves_the_old_one_alone(seeded):
    old = seeded.scalar(select(m.Textbook).where(m.Textbook.key == "test-book-9"))
    before = seeded.scalar(select(m.TextbookChunk.id).where(m.TextbookChunk.textbook_id == old.id).limit(1))
    store_textbook(seeded, copy.deepcopy(BOOK) | {"key": "test-book-9-2026", "file": "textbooks/test-2026.pdf"}, NEW_PAGES, None)
    assert seeded.get(m.TextbookChunk, before) is not None
    assert seeded.scalar(select(m.Textbook).where(m.Textbook.key == "test-book-9-2026")).is_active


def test_the_catalogue_can_start_a_textbook_retired(seeded):
    store_textbook(seeded, copy.deepcopy(BOOK) | {"key": "retired", "file": "textbooks/r.pdf", "is_active": False}, PAGES, None)
    assert seeded.scalar(select(m.Textbook).where(m.Textbook.key == "retired")).is_active is False


def test_a_changed_file_under_the_same_name_is_logged(seeded, caplog):
    book_entry = copy.deepcopy(BOOK) | {"key": "replaced", "file": "textbooks/replaced.pdf"}
    store_textbook(seeded, book_entry, PAGES, "a" * 64)
    with caplog.at_level("WARNING"):
        store_textbook(seeded, book_entry, PAGES, "b" * 64)
    assert "the file changed" in caplog.text
