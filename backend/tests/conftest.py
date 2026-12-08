"""Shared fixtures.

Database tests run against TEST_DATABASE_URL inside a transaction that is rolled back.
The textbook text and questions below are invented test data and are never shown to students.
"""
import copy
import hashlib

import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, get_settings
from app.ingestion.catalog import import_catalog, import_templates
from app.ingestion.mapping import map_questions
from app.ingestion.papers import import_model_file, import_past_file
from app.ingestion.pdf import PageText
from app.ingestion.textbooks import store_textbook
from app.services.library import Library
from app.services.llm import LLMRouter
from app.services.question_views import current_curriculum
from app.services.text import tokens


class FakeEmbedder:
    """Deterministic bag-of-words vectors: shared words give high similarity."""

    name = "fake-bow"

    def encode(self, texts):
        vectors = np.zeros((len(texts), 256), dtype="float32")
        for row, content in enumerate(texts):
            for token in tokens(content):
                vectors[row, int(hashlib.md5(token.encode()).hexdigest(), 16) % 256] += 1
            norm = np.linalg.norm(vectors[row])
            if norm:
                vectors[row] /= norm
        return vectors

    def encode_query(self, query):
        return self.encode([query])[0]


class FakeProvider:
    name, model = "fake", "fake-model"

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def complete(self, system, prompt, json_mode, max_tokens):
        self.calls.append((system, prompt))
        reply = self.reply(system, prompt) if callable(self.reply) else self.reply
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def no_llm():
    return LLMRouter([])


def check_test_database(test_url: str, real_url: str) -> None:
    """Refuse any test database that could be the real one: the tests drop its whole schema.

    The database name decides, not the spelling of the address, so ``localhost`` and ``127.0.0.1``
    cannot be used to get past the check.
    """
    test_name = make_url(test_url).database or ""
    real_name = make_url(real_url).database or ""
    if not test_name.endswith("_test") or test_name == real_name:
        raise RuntimeError(
            f"Refusing to run: TEST_DATABASE_URL names database '{test_name}'. The tests erase it, so its "
            f"name must end in _test and differ from the real database '{real_name}'."
        )


@pytest.fixture(scope="session")
def engine():
    url = get_settings().test_database_url
    try:
        check_test_database(url, get_settings().database_url)
    except RuntimeError as error:
        pytest.fail(str(error))
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
    except OperationalError:
        pytest.skip("PostgreSQL is not running (scripts/db.ps1 start).")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine):
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False) as session:
            yield session
        transaction.rollback()


CATALOG = {
    "subjects": [{"code": "chemistry", "name": "Chemistry", "is_active": True}],
    "classes": [{"level": 9, "name": "Class 9"}, {"level": 10, "name": "Class 10"}],
    "curriculum_versions": [
        {"code": "NC-2006", "name": "Test curriculum 2006", "is_default": True, "effective_from_year": 2006},
        {"code": "NEXT", "name": "Test future curriculum", "is_default": False, "effective_from_year": 2027},
    ],
    "syllabus": {
        "curriculum": "NC-2006", "subject": "chemistry",
        "document": {"file": "missing-curriculum.pdf", "title": "none"},
        "chapters": [
            {"class": 9, "number": 5, "title": "Physical States of Matter"},
            {"class": 9, "number": 6, "title": "Solutions"},
        ],
    },
}

BOOK = {
    "key": "test-book-9", "class": 9, "subject": "chemistry", "curriculum": "NC-2006", "title": "Test Chemistry IX",
    "academic_year": "2023-24", "file": "textbooks/test.pdf", "page_offset": 2, "provenance": "user_supplied",
    "chapters": [{"number": 5, "start": 1, "end": 2}, {"number": 6, "start": 3, "end": 5}],
}

PAGES = [
    PageText(3, "Unit 5 Physical States of Matter\n5.1 Diffusion\nDiffusion is the spreading of the particles of one substance "
                "into another substance because of the random motion of the particles.\nInk spreads in water because of diffusion.", "text_layer"),
    PageText(4, "5.2 Effusion\nEffusion is the escape of gas molecules one by one through a tiny hole without collision.", "text_layer"),
    PageText(5, "6.1 Solution\nA solution is a homogeneous mixture of two or more substances. The solute is dissolved in the solvent.", "text_layer"),
    PageText(6, "6.2 Molarity\nMolarity is the number of moles of solute dissolved in one dm3 of solution. It is represented by M.\n"
                "Molarity equals moles of solute divided by volume of solution in dm3.", "text_layer"),
    PageText(7, "EXERCISE\nChoose the correct option.\ni. Which one is a homogeneous mixture?\n(a) smoke (b) air (c) fog (d) smog\n"
                "ii. Molarity is measured per which volume?\n(a) one cm3 (b) one dm3 (c) one m3 (d) one mm3\n"
                "SHORT QUESTIONS\ni. Why is air called a solution?\nLONG QUESTIONS\ni. Explain the types of solutions with examples.", "text_layer"),
]

MOLARITY_RUBRIC = [
    [1, "Definition", "Molarity is the number of moles of solute dissolved in one dm3 of solution."],
    [1, "Symbol", "Molarity is represented by the symbol M."],
    [2, "Formula", "Molarity equals moles of solute divided by volume of solution in dm3."],
]


def past_paper(year, mcqs=(), short=(), long=()):
    return {"year": year, "exam_type": "annual", "scans": [{"file": f"past_papers/test-{year}.jpg", "url": "https://example.org/x"}],
            "mcq": list(mcqs), "short": list(short), "long": list(long)}


PAST = {
    "class": 9, "subject": "chemistry",
    "papers": [
        past_paper(2022,
                   mcqs=[[1, 5, "Ink spreads in water because of:", ["Vapour pressure", "Expansion", "Diffusion", "Compression"], "C", "C"],
                         [2, 6, "A doubtful question about solution types?", ["One", "Two", "Three", "Four"], "A", "B"]],
                   short=[["1", 5, 4, "Differentiate between diffusion and effusion."],
                          ["2", 6, 4, "Calculate the molarity of a solution containing 0.5 moles of HCl in 1.5 dm3."]],
                   long=[["12", "a", 6, 3, "What is a solution? Name the solute and solvent."]]),
        past_paper(2023,
                   mcqs=[[1, 5, "Ink spreads in water because of:", ["Vapour pressure", "Expansion", "Diffusion", "Compression"], "C", "C"]],
                   short=[["1", 5, 4, "Differentiate between diffusion and effusion of gases."],
                          ["2", 6, 4, "Calculate the molarity of a solution containing 2 moles of NaOH in 4 dm3."]],
                   long=[["12", "a", 5, 4, "Explain diffusion with the motion of particles."]]),
    ],
}

MODEL = {
    "class": 9, "subject": "chemistry",
    "paper": {"year": 2023, "exam_type": "model", "label": "Test model", "paper_pdf": "official/test-mp.pdf",
              "paper_url": "https://example.org/mp", "scheme_pdf": "official/test-ms.pdf", "scheme_url": "https://example.org/ms"},
    "mcq": [[1, 6, "Which one of the following is a homogeneous mixture?", ["Smoke", "Air", "Fog", "Smog"], "B"]],
    "written": [
        {"section": "B", "q": "1", "part": "i", "chapter": 6, "marks": 4, "text": "Explain molarity with the help of formulae.",
         "rubric": MOLARITY_RUBRIC},
        {"section": "B", "q": "1", "part": "ii", "chapter": 5, "marks": 4, "text": "Draw a diagram showing effusion.",
         "self_mark": True, "rubric": [[4, "Diagram", "Labelled effusion diagram."]]},
    ],
}

TEMPLATE = {
    "key": "test-9", "name": "Test pattern", "class": 9, "subject": "chemistry", "curriculum": "NC-2006",
    "verified": True, "total_marks": 9,
    "sections": [
        {"code": "A", "title": "MCQ", "type": "mcq", "minutes": 5, "marks_each": 1, "set": 2, "attempt": 2, "chapters": {"5": 1, "6": 1}},
        {"code": "B", "title": "Short", "type": "short", "minutes": 25, "marks_each": 4, "set": 2, "attempt": 1, "chapters": {"5": 1, "6": 1}},
        {"code": "C", "title": "Long", "type": "long", "marks_each": 3, "set": 1, "attempt": 1,
         "questions": [[{"chapter": 6, "marks": 3}]]},
    ],
}


@pytest.fixture
def library(embedder):
    return Library(embedder=embedder, persist=False)


@pytest.fixture
def seeded(db, library):
    """Catalogue, one small textbook, two past papers, a model paper and curriculum mappings."""
    import_catalog(db, copy.deepcopy(CATALOG))
    store_textbook(db, copy.deepcopy(BOOK), PAGES, None)
    import_past_file(db, copy.deepcopy(PAST))
    import_model_file(db, copy.deepcopy(MODEL))
    import_templates(db, [copy.deepcopy(TEMPLATE)])
    db.flush()
    map_questions(db, library, current_curriculum(db))
    db.commit()
    return db
