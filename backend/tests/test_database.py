"""Database operations, imports, curriculum filtering, practice and mock exams."""
import copy
import random

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.db import models as m
from app.ingestion.catalog import validate_template
from app.ingestion.exercises import import_exercises
from app.ingestion.mapping import map_questions
from app.ingestion.papers import PaperValidationError, import_past_file
from app.ingestion.textbooks import store_textbook, validate_manifest
from app.services.analytics import analytics
from app.services.mock_exam import build_mock_exam, exam_view, grade_mock_exam
from app.services.practice import PracticeError, practice_session
from app.services.question_search import mentions, search_questions, topic_words
from app.services.question_views import current_curriculum, eligible_query

from .conftest import BOOK, PAGES, PAST, TEMPLATE

pytestmark = pytest.mark.usefixtures("seeded")


def question(db, key):
    return db.scalar(select(m.Question).where(m.Question.key == key))


def eligible_keys(db, **options):
    return {q.key for q in db.scalars(eligible_query(db, 9, "chemistry", **options)).unique()}


def test_textbook_is_stored_with_printed_pages(db):
    book = db.scalar(select(m.Textbook))
    assert db.scalar(select(func.count()).select_from(m.TextbookPage)) == len(PAGES)
    molarity = db.scalar(select(m.TextbookChunk).where(m.TextbookChunk.text.contains("Molarity is the number")))
    assert (molarity.page_start, molarity.chapter.number, molarity.section.number) == (4, 6, "6.2")
    assert book.source.file_path == "textbooks/test.pdf"
    first = db.scalar(select(m.TextbookPage).order_by(m.TextbookPage.pdf_page))
    assert (first.pdf_page, first.printed_page) == (3, 1)


def test_reimporting_a_textbook_replaces_it(db):
    before = db.scalar(select(func.count()).select_from(m.TextbookChunk))
    store_textbook(db, copy.deepcopy(BOOK), PAGES, None)
    assert db.scalar(select(func.count()).select_from(m.Textbook)) == 1
    assert db.scalar(select(func.count()).select_from(m.TextbookChunk)) == before


def test_textbook_reimport_keeps_questions_and_human_review(db):
    book = db.scalar(select(m.Textbook))
    assert import_exercises(db, book, copy.deepcopy(BOOK)) >= 4
    reviewed = question(db, "test-book-9-ex-6-mcq-1")
    reviewed.review_status, reviewed.answer_key = "verified", "B"
    db.commit()
    ids = (book.id, reviewed.id)

    again = store_textbook(db, copy.deepcopy(BOOK), PAGES, None)
    import_exercises(db, again, copy.deepcopy(BOOK))

    kept = question(db, "test-book-9-ex-6-mcq-1")
    assert (again.id, kept.id) == ids
    assert (kept.review_status, kept.answer_key) == ("verified", "B")


def test_invalid_page_ranges_are_rejected():
    bad = {**BOOK, "chapters": [{"number": 5, "start": 5, "end": 2}]}
    with pytest.raises(ValueError, match="page range"):
        validate_manifest(bad)


def test_source_details_are_preserved(db):
    q = question(db, "chemistry-9-2022-annual-B-1")
    assert (q.paper.year, q.paper.exam_type, q.question_number, q.marks, q.original_chapter) == (2022, "annual", "1", 4, 5)
    assert q.paper.source.source_url == "https://example.org/x"
    assert q.paper.source.provenance == "third_party"


def test_disagreeing_answer_marks_are_flagged(db):
    doubtful = question(db, "chemistry-9-2022-annual-A-2")
    assert doubtful.review_status == "flagged" and "scan marks option B" in doubtful.answer_note
    assert doubtful.key not in eligible_keys(db)
    assert doubtful.key in eligible_keys(db, include_unchecked=True)


def test_reimport_keeps_human_decisions_and_ids(db, library):
    q = question(db, "chemistry-9-2022-annual-A-1")
    original_id, q.review_status, q.answer_key = q.id, "verified", "A"
    db.commit()
    import_past_file(db, copy.deepcopy(PAST))
    db.refresh(q)
    assert (q.id, q.review_status, q.answer_key) == (original_id, "verified", "A")


def test_invalid_paper_data_is_rejected(db):
    broken = copy.deepcopy(PAST)
    broken["papers"][0]["mcq"][0][3] = ["same", "same", "b", "c"]
    with pytest.raises(PaperValidationError):
        import_past_file(db, broken)


def test_question_keys_are_unique(db):
    q = question(db, "chemistry-9-2022-annual-A-1")
    db.add(m.Question(key=q.key, source_type="past_paper", class_id=q.class_id, subject_id=q.subject_id,
                      question_type="mcq", text="duplicate"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_current_syllabus_controls_eligibility(db):
    q = question(db, "chemistry-9-2022-annual-B-1")
    row = next(r for r in q.relevance if r.curriculum_version_id == current_curriculum(db).id)
    for status, allowed in (("current", True), ("modified", True), ("moved", True), ("out_of_syllabus", False), ("needs_review", False)):
        row.status = status
        db.flush()
        assert (q.key in eligible_keys(db)) is allowed, status
    row.status = "out_of_syllabus"
    db.flush()
    assert q.key not in eligible_keys(db, include_unchecked=True)


def test_new_curriculum_adds_rows_without_touching_history(db, library):
    old = current_curriculum(db)
    new = db.scalar(select(m.CurriculumVersion).where(m.CurriculumVersion.code == "NEXT"))
    old.is_default, new.is_default = False, True
    db.flush()
    assert eligible_keys(db) == set(), "nothing is eligible until it is mapped to the new curriculum"
    chapter = db.scalar(select(m.CurriculumChapter))
    q = question(db, "chemistry-9-2022-annual-B-1")
    db.add(m.QuestionRelevance(question_id=q.id, curriculum_version_id=new.id, status="moved", method="manual", reviewed=True))
    db.flush()
    assert eligible_keys(db) == {q.key}
    assert q.original_chapter == 5 and q.paper.curriculum_version_id == old.id
    assert len(q.relevance) == 2 and chapter.curriculum_version_id == old.id


def test_mapping_never_overwrites_a_human_review(db, library):
    q = question(db, "chemistry-9-2022-annual-B-1")
    row = q.relevance[0]
    row.status, row.reviewed = "out_of_syllabus", True
    db.commit()
    map_questions(db, library, current_curriculum(db))
    db.refresh(row)
    assert row.status == "out_of_syllabus"


def test_analytics_counts_repeats_and_marks(db, library):
    data = analytics(db, library, 9, "chemistry")
    assert "do not predict" in data["disclaimer"]
    assert {p["year"] for p in data["papers"]} == {2022, 2023}
    ink = next(r for r in data["repeated"] if r["text"].startswith("Ink spreads"))
    assert ink["times"] == 2 and ink["years"] == [2022, 2023]
    molarity = [r for r in data["repeated"] if "molarity" in r["text"].lower()]
    assert molarity == [], "numericals with different data are not repeats"
    chapters = {c["chapter"]: c for c in data["chapters"]}
    assert chapters[5]["marks"] == 14 and chapters[6]["marks"] == 12
    assert sum(c["questions"] for c in data["chapters"]) == data["total_questions"]
    with_model = analytics(db, library, 9, "chemistry", include_model=True)
    assert with_model["total_questions"] == data["total_questions"] + 3


def test_search_phrase_must_appear_close_together():
    assert mentions("electric field", "Differentiate between electric and magnetic fields.")
    assert mentions("electric field", "The SI unit of electric field intensity is:")
    assert not mentions("electric field", "How can a magnetic field be used to generate electric current?")
    assert not mentions("electric field", "State the law about electric force between charges.")


@pytest.mark.parametrize("query,words", [
    ("How does a transformer work?", {"transformer"}),
    ("Explain the types of equilibrium", {"equilibrium"}),
    ("work done by a force", {"work", "done", "force"}),
])
def test_filler_words_do_not_count_as_the_topic(query, words):
    assert topic_words(query) == words


def test_search_lists_only_close_matches(db, library):
    groups = search_questions(db, library, "molarity", 9, "chemistry")
    assert set(groups) == {"repeated", "similar", "related"}
    found = [q["text"] for items in groups.values() for q in items]
    assert found and "molarity" in found[0].lower()


@pytest.mark.parametrize("mode,options,check", [
    ("chapter", {"chapters": [5]}, lambda q: q["chapter"] == 5),
    ("past_paper", {"years": [2023]}, lambda q: q["year"] == 2023 and q["source_type"] == "past_paper"),
    ("weak", {"chapters": [6]}, lambda q: q["chapter"] == 6),
    ("random", {"types": ["mcq"]}, lambda q: q["type"] == "mcq"),
])
def test_practice_modes(db, mode, options, check):
    result = practice_session(db, 9, "chemistry", mode, count=20, rng=random.Random(1), **options)
    assert result["questions"] and all(check(q) for q in result["questions"])
    assert all("answer_key" not in q and "rubric" not in q for q in result["questions"]), "answers stay on the server"
    texts = [q["text"] for q in result["questions"]]
    assert len(texts) == len(set(texts))


def test_mcqs_without_an_answer_are_not_set_for_practice(db):
    q = question(db, "chemistry-9-2022-annual-A-1")
    q.answer_key = None
    db.commit()
    picked = practice_session(db, 9, "chemistry", "chapter", chapters=[5], types=["mcq"], count=20)["questions"]
    assert q.id not in [x["id"] for x in picked]
    allowed = practice_session(db, 9, "chemistry", "chapter", chapters=[5], types=["mcq"], count=20,
                               include_unchecked=True)["available"]
    assert allowed >= len(picked)


def test_topic_practice_and_unseen_first(db):
    q = question(db, "chemistry-9-2022-annual-B-1")
    chapter = db.scalar(select(m.CurriculumChapter).where(m.CurriculumChapter.number == 5))
    topic = m.CurriculumTopic(chapter_id=chapter.id, code="5.9", title="Test topic", position=9)
    db.add(topic)
    db.flush()
    q.topic_mappings[0].topic_id = topic.id
    db.commit()
    assert [x["id"] for x in practice_session(db, 9, "chemistry", "topic", topics=[topic.id])["questions"]] == [q.id]
    chapter_ids = [x.id for x in db.scalars(eligible_query(db, 9, "chemistry")).unique() if x.original_chapter == 5]
    unseen = chapter_ids[-1]
    for seed in range(5):
        picked = practice_session(db, 9, "chemistry", "chapter", chapters=[5], count=1, rng=random.Random(seed),
                                  exclude_ids=[i for i in chapter_ids if i != unseen])
        assert picked["questions"][0]["id"] == unseen


@pytest.mark.parametrize("mode", ["chapter", "topic", "weak"])
def test_modes_that_need_a_selection(db, mode):
    with pytest.raises(PracticeError):
        practice_session(db, 9, "chemistry", mode)


def test_template_must_add_up():
    validate_template(TEMPLATE)
    bad = copy.deepcopy(TEMPLATE)
    bad["sections"][0]["chapters"] = {"5": 3}
    with pytest.raises(ValueError, match="distribution"):
        validate_template(bad)
    bad = copy.deepcopy(TEMPLATE)
    bad["total_marks"] = 65
    with pytest.raises(ValueError, match="add up"):
        validate_template(bad)


def test_pattern_without_source_document_is_not_called_verified(db):
    assert db.scalar(select(m.MockExamTemplate)).verified is False


def test_mock_exam_follows_pattern_and_grades(db, library):
    exam = build_mock_exam(db, "test-9", rng=random.Random(3))
    view = exam_view(db, exam.id)
    assert view["duration_minutes"] == 30 and view["total_marks"] == 9
    by_code = {s["code"]: s for s in view["sections"]}
    assert [i["question"]["chapter"] for i in by_code["A"]["items"]] == [5, 6]
    assert len(by_code["B"]["items"]) == 2 and by_code["B"]["attempt"] == 1
    assert by_code["C"]["items"][0]["marks"] == 3

    answers = {}
    for item in by_code["A"]["items"]:
        answers[item["item_id"]] = db.get(m.Question, item["question"]["id"]).answer_key
    for item in by_code["B"]["items"]:
        answers[item["item_id"]] = "Diffusion is the mixing of particles."
    result = grade_mock_exam(db, library, exam.id, answers)
    sections = {s["code"]: s for s in result["sections"]}
    assert sections["A"]["awarded"] == 2
    short = sections["B"]["results"]
    assert [r["counted"] for r in short] == [True, False], "only the required number of attempts count"
    assert short[1]["extra_attempt"]
    assert sections["C"]["awarded"] == 0 and result["total_marks"] == 9
    assert 2 <= result["total_awarded"] <= 9


def test_mock_exam_reports_shortfalls_instead_of_inventing(db):
    template = db.scalar(select(m.MockExamTemplate))
    structure = copy.deepcopy(template.structure)
    structure["sections"][0]["chapters"] = {"5": 40}
    template.structure = structure
    db.commit()
    exam = build_mock_exam(db, "test-9", rng=random.Random(0))
    assert any("not enough questions" in w for w in exam.warnings)
    ids = [i.question_id for i in exam.items]
    assert len(ids) == len(set(ids))
