"""Phase 1: the running library follows the database, imports stay consistent, reviews survive."""
import copy
import json
import logging
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.deps import get_library, get_router, get_session
from app.core.errors import MissingData
from app.db import models as m
from app.ingestion.mapping import map_questions
from app.ingestion.papers import (
    RETIRED_NOTE, PaperValidationError, import_model_file, import_past_file,
)
from app.ingestion.pdf import _check_cache_matches_file
from app.ingestion.reviews import apply_reviews, question_fingerprint, record_decision
from app.ingestion.textbooks import store_textbook
from app.main import app
from app.services.library import Library
from app.services.llm import LLMRouter
from app.services.question_views import current_curriculum

from .conftest import BOOK, MODEL, PAGES, PAST, FakeProvider, past_paper

MCQ = "chemistry-9-2022-annual-A-1"


def row(db, key):
    return db.scalar(select(m.Question).where(m.Question.key == key))


@pytest.fixture
def live(embedder):
    """A library that checks the database on every call, like a server that has been running a while."""
    return Library(embedder=embedder, persist=False, check_every=0)


# --- B2: the running server follows the database -------------------------------------------------

def test_library_sees_a_reimported_textbook(seeded, live):
    before = {d.id for d in live.chunks(seeded).documents}
    store_textbook(seeded, copy.deepcopy(BOOK), PAGES, None)  # a re-import gives every passage a new id
    seeded.flush()
    now = {c for c in seeded.scalars(select(m.TextbookChunk.id))}
    after = {d.id for d in live.chunks(seeded).documents}
    assert after == now and not (before & after)


def test_library_drops_a_rejected_question_at_once(seeded, live):
    question = row(seeded, MCQ)
    assert question.id in live.questions(seeded)
    question.review_status = "rejected"
    seeded.flush()
    assert question.id not in live.questions(seeded)


def test_library_keeps_its_index_when_nothing_changed(seeded, live):
    assert live.questions(seeded) is live.questions(seeded)
    assert live.chunks(seeded) is live.chunks(seeded)


def test_search_never_returns_a_rejected_question(seeded, live):
    library = live
    from app.services.question_search import related_to, search_questions

    question = row(seeded, MCQ)
    library.questions(seeded)  # built while the question was still allowed
    question.review_status = "rejected"
    seeded.flush()
    found = search_questions(seeded, library, "Ink spreads in water because of", 9, "chemistry")
    assert question.text not in [q["text"] for group in found.values() for q in group if q["id"] == question.id]
    assert related_to(seeded, library, question) == {"repeated": [], "similar": [], "related": []}


# --- B3: a replaced file is not read from the old cache -------------------------------------------

def test_cached_pages_are_dropped_when_the_file_changes(tmp_path):
    pdf, cache = tmp_path / "book.pdf", tmp_path / "cache"
    cache.mkdir()
    pdf.write_bytes(b"first file")
    _check_cache_matches_file(pdf, cache)
    (cache / "page_0001.json").write_text("{}")
    _check_cache_matches_file(pdf, cache)
    assert (cache / "page_0001.json").exists()  # same file: kept
    pdf.write_bytes(b"a different file with the same name")
    _check_cache_matches_file(pdf, cache)
    assert not (cache / "page_0001.json").exists()


# --- B5, B6: papers --------------------------------------------------------------------------------

def test_a_question_removed_from_its_file_is_retired_and_can_return(seeded):
    data = copy.deepcopy(PAST)
    gone = data["papers"][0]["short"].pop()  # chemistry-9-2022-annual-B-2
    import_past_file(seeded, data)
    removed = row(seeded, "chemistry-9-2022-annual-B-2")
    assert (removed.review_status, removed.answer_note) == ("rejected", RETIRED_NOTE)
    assert row(seeded, "chemistry-9-2022-annual-B-1").review_status == "unreviewed"
    data["papers"][0]["short"].append(gone)
    import_past_file(seeded, data)
    assert row(seeded, "chemistry-9-2022-annual-B-2").review_status == "unreviewed"


def test_a_teachers_rejection_is_not_undone_by_reimport(seeded):
    question = row(seeded, MCQ)
    question.review_status, question.answer_note = "rejected", "Teacher: do not use."
    seeded.flush()
    import_past_file(seeded, copy.deepcopy(PAST))
    assert row(seeded, MCQ).review_status == "rejected"


def test_two_papers_with_the_same_key_are_refused(seeded):
    data = copy.deepcopy(PAST)
    data["papers"].append(past_paper(2022, mcqs=[[1, 5, "Another paper.", ["a", "b", "c", "d"], "A", "A"]]))
    with pytest.raises(PaperValidationError, match="chemistry-9-2022-annual"):
        import_past_file(seeded, data)
    seen: set[str] = set()
    import_past_file(seeded, copy.deepcopy(PAST), seen)
    with pytest.raises(PaperValidationError):
        import_past_file(seeded, copy.deepcopy(PAST), seen)  # the same key from a second file


# --- B4: counts match what practice offers ----------------------------------------------------------

def test_chapter_counts_leave_out_multiple_choice_without_an_answer(seeded, library):
    app.dependency_overrides = {get_session: lambda: seeded, get_library: lambda: library, get_router: lambda: LLMRouter([])}
    try:
        client = TestClient(app)

        def mcq_count():
            chapter = next(c for c in client.get("/api/meta").json()["chapters"] if c["number"] == 6)
            return chapter["question_counts"].get("mcq", 0)

        before = mcq_count()
        data = copy.deepcopy(PAST)
        data["papers"] = [past_paper(2024, mcqs=[[1, 6, "No answer is stored for this one.", ["a", "b", "c", "d"], None, None]])]
        import_past_file(seeded, data)
        seeded.flush()
        map_questions(seeded, library, current_curriculum(seeded))
        assert mcq_count() == before
    finally:
        app.dependency_overrides = {}


# --- B7: a generated question keeps the topic it was written for ------------------------------------

def test_mapping_does_not_replace_the_topic_chosen_at_generation(seeded, library):
    curriculum = current_curriculum(seeded)
    chapter = seeded.scalar(select(m.CurriculumChapter).where(m.CurriculumChapter.number == 5))
    topic = m.CurriculumTopic(chapter_id=chapter.id, code="5.1", title="Diffusion", position=1)
    seeded.add(topic)
    seeded.flush()
    base = seeded.scalar(select(m.Question).where(m.Question.key == MCQ))
    generated = m.Question(
        key="ai-test", source_type="ai_generated", class_id=base.class_id, subject_id=base.subject_id,
        question_type="short", text="Why do gases spread?", marks=4, answer_source="ai_generated", original_chapter=5)
    generated.topic_mappings.append(m.QuestionTopicMapping(
        curriculum_version_id=curriculum.id, chapter_id=chapter.id, topic_id=topic.id, method="generated"))
    seeded.add(generated)
    seeded.flush()
    map_questions(seeded, library, curriculum)
    kept = seeded.scalar(select(m.QuestionTopicMapping).where(m.QuestionTopicMapping.question_id == generated.id))
    assert (kept.topic_id, kept.method) == (topic.id, "generated")


# --- E3: command-line decisions are kept in the file ------------------------------------------------

def test_a_recorded_decision_is_reapplied_after_a_rebuild(seeded, tmp_path):
    path = tmp_path / "reviews.json"
    question = row(seeded, MCQ)
    record_decision(path, question, {"decision": "approve", "answer": "C", "note": "Checked.", "relevance": "current"})
    question.review_status, question.answer_note = "unreviewed", ""  # as after a database rebuild
    apply_reviews(seeded, path)
    assert (question.review_status, question.answer_note) == ("verified", "Checked.")
    entry = json.loads(path.read_text(encoding="utf-8"))["decisions"][0]
    assert entry["hash"] == question_fingerprint(question) and entry["relevance"] == "current"


def test_a_second_decision_replaces_the_first_and_keeps_earlier_fields(seeded, tmp_path):
    path = tmp_path / "reviews.json"
    question = row(seeded, MCQ)
    record_decision(path, question, {"decision": "approve", "answer": "C", "note": "First."})
    record_decision(path, question, {"relevance": "moved"})
    decisions = json.loads(path.read_text(encoding="utf-8"))["decisions"]
    assert len(decisions) == 1 and decisions[0]["decision"] == "approve" and decisions[0]["relevance"] == "moved"


def test_relevance_from_the_file_is_applied_and_marked_reviewed(seeded, tmp_path):
    path = tmp_path / "reviews.json"
    question = row(seeded, MCQ)
    record_decision(path, question, {"relevance": "out_of_syllabus", "note": "Not in the book."})
    apply_reviews(seeded, path)
    seeded.flush()
    relevance = seeded.scalar(select(m.QuestionRelevance).where(m.QuestionRelevance.question_id == question.id))
    assert (relevance.status, relevance.reviewed) == ("out_of_syllabus", True)


def test_a_decision_warns_when_the_question_wording_changed(seeded, tmp_path, caplog):
    path = tmp_path / "reviews.json"
    question = row(seeded, MCQ)
    record_decision(path, question, {"decision": "approve", "answer": "C"})
    question.text += " (reworded)"
    with caplog.at_level(logging.WARNING):
        apply_reviews(seeded, path)
    assert "wording changed" in caplog.text


# --- E13: errors say what they are -------------------------------------------------------------------

def test_missing_data_is_a_503_and_a_programming_error_is_not(seeded, library, monkeypatch):
    app.dependency_overrides = {get_session: lambda: seeded, get_library: lambda: library, get_router: lambda: LLMRouter([])}
    try:
        client = TestClient(app, raise_server_exceptions=False)
        monkeypatch.setattr("app.api.routes.meta.current_curriculum", lambda _: (_ for _ in ()).throw(MissingData("No catalogue.")))
        response = client.get("/api/meta")
        assert response.status_code == 503 and response.json()["detail"] == "No catalogue."
        monkeypatch.setattr("app.api.routes.meta.current_curriculum", lambda _: {}["nothing"])
        response = client.get("/api/meta")
        assert response.status_code == 500 and "nothing" not in response.text
    finally:
        app.dependency_overrides = {}


def test_the_ai_router_stops_trying_providers_after_its_time_limit():
    class Slow(FakeProvider):
        def complete(self, *args):
            time.sleep(0.05)
            raise httpx.ConnectError("down")

    first, second = Slow(""), Slow("")
    router = LLMRouter([first, second], total_seconds=0.01)
    with pytest.raises(Exception, match="time limit"):
        router.complete("system", "prompt")
    assert len(second.calls) == 0
