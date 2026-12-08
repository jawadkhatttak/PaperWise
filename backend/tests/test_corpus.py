"""Checks against the really imported textbooks and papers (read only).

Run with:  pytest -m corpus     Skipped when nothing has been imported.
"""
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.db import models as m
from app.db.session import session_scope
from app.evaluate import TARGETS, _load, citation_accuracy, numerical_accuracy, retrieval_scores
from app.services.library import get_library
from app.services.llm import LLMRouter
from app.services.mock_exam import build_mock_exam, exam_view
from app.services.qa import AnswerService

pytestmark = pytest.mark.corpus


class Rollback(Exception):
    pass


@pytest.fixture(scope="module")
def corpus():
    """A session on the real database whose changes are always discarded."""
    if not (get_settings().curated_dir / "eval").is_dir():
        pytest.skip("The evaluation sets are not on this computer.")
    try:
        with session_scope() as session:
            if not session.scalar(select(func.count()).select_from(m.TextbookChunk)):
                pytest.skip("No textbook has been imported.")
            session.commit = session.flush
            yield session
            raise Rollback
    except OperationalError:
        pytest.skip("PostgreSQL is not running.")
    except Rollback:
        pass


def test_chunks_stay_inside_their_chapter(corpus):
    rows = corpus.execute(
        select(m.TextbookChunk.page_start, m.TextbookChunk.page_end, m.TextbookChapter.start_page, m.TextbookChapter.end_page)
        .join(m.TextbookChapter)
    ).all()
    assert rows and all(first <= start <= end <= last for start, end, first, last in rows)


@pytest.mark.parametrize("subject,chapters", [("chemistry", range(1, 17)), ("physics", range(1, 19))])
def test_textbooks_cover_every_curriculum_chapter(corpus, subject, chapters):
    found = set(corpus.scalars(
        select(m.TextbookChapter.number)
        .join(m.TextbookChunk, m.TextbookChunk.chapter_id == m.TextbookChapter.id)
        .join(m.Textbook, m.Textbook.id == m.TextbookChapter.textbook_id)
        .join(m.Subject, m.Subject.id == m.Textbook.subject_id)
        .where(m.Subject.code == subject).distinct()))
    assert found == set(chapters)


def test_retrieval_meets_target(corpus):
    scores = retrieval_scores(corpus, get_library().chunks(corpus), _load("retrieval"))
    assert scores["top3"] >= TARGETS["retrieval_top3"], scores["misses"]


def test_citations_match_the_printed_pages(corpus):
    service = AnswerService(get_library(), LLMRouter([]))
    result = citation_accuracy(corpus, service, _load("retrieval")[::4])
    assert result["excerpt_found_on_cited_pages"] == 1.0


def test_numerical_target(corpus):
    assert numerical_accuracy(_load("numerical"))["correct"] >= TARGETS["numerical"]


def test_every_paper_has_its_original_file(corpus):
    documents = corpus.scalars(select(m.SourceDocument)).all()
    missing = [d.file_path for d in documents if not (get_settings().raw_dir / d.file_path).is_file()]
    assert documents and not missing


@pytest.mark.parametrize("key", ["bisep-chemistry-9", "bisep-chemistry-10", "bisep-physics-9", "bisep-physics-10"])
def test_real_mock_exam_matches_the_specification(corpus, key):
    exam = build_mock_exam(corpus, key)
    view = exam_view(corpus, exam.id)
    sections = {s["code"]: s for s in view["sections"]}
    assert view["duration_minutes"] == 180 and view["total_marks"] == 65
    assert [len(sections[c]["items"]) for c in "ABC"] == [12, 11, 8], view["warnings"]
    assert sum(i["marks"] for i in sections["C"]["items"]) == 28
    ids = [i["question"]["id"] for s in view["sections"] for i in s["items"]]
    assert len(ids) == len(set(ids))
    assert all(not i["question"]["flagged"] for s in view["sections"] for i in s["items"])
