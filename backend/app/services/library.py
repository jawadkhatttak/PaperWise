"""Process-wide search indexes over textbook chunks and questions, built from the database."""
import logging
import threading
import time
from functools import lru_cache

from sqlalchemy import Text, func, literal, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.db import models as m
from app.services.embeddings import Embedder, get_embedder
from app.services.retrieval import Document, HybridIndex, cross_encoder_reranker

log = logging.getLogger(__name__)


def chunk_documents(session: Session) -> list[Document]:
    chunks = session.scalars(
        select(m.TextbookChunk)
        .join(m.Textbook)
        .where(m.Textbook.is_active)
        .options(
            joinedload(m.TextbookChunk.textbook).joinedload(m.Textbook.school_class),
            joinedload(m.TextbookChunk.textbook).joinedload(m.Textbook.subject),
            joinedload(m.TextbookChunk.chapter),
            joinedload(m.TextbookChunk.section),
        )
        .order_by(m.TextbookChunk.id)
    ).unique()
    documents = []
    for c in chunks:
        # Chapter and section titles give each passage its context.
        heading = c.chapter.title + (f" > {c.section.title}" if c.section and c.section.title != c.chapter.title else "")
        documents.append(
            Document(
                c.id,
                f"{heading}\n{c.text}",
                {
                    "class": c.textbook.school_class.level,
                    "subject": c.textbook.subject.code,
                    "chapter": c.chapter.number,
                    "kind": c.kind,
                    "curriculum": c.textbook.curriculum_version_id,
                },
            )
        )
    return documents


def question_search_text(question: m.Question) -> str:
    return question.text + (" " + " ".join(question.options) if question.options else "")


def question_documents(session: Session) -> list[Document]:
    questions = session.scalars(
        select(m.Question)
        .options(joinedload(m.Question.school_class), joinedload(m.Question.subject))
        .where(m.Question.review_status != "rejected")
        .order_by(m.Question.id)
    )
    return [
        Document(
            q.id,
            question_search_text(q),
            {
                "class": q.school_class.level,
                "subject": q.subject.code,
                "chapter": q.original_chapter,
                "source_type": q.source_type,
                "type": q.question_type,
            },
        )
        for q in questions
    ]


def _chunk_stamp(session: Session) -> str:
    """A short fingerprint of the passages in the database; it changes whenever a passage does."""
    return session.scalar(
        select(func.md5(func.coalesce(func.string_agg(
            m.TextbookChunk.id.cast(Text) + ":" + m.TextbookChunk.text, aggregate_order_by(literal("|"), m.TextbookChunk.id)), "")))
        .join(m.Textbook).where(m.Textbook.is_active)
    )


def _question_stamp(session: Session) -> str:
    """The same for questions, including which ones a reviewer has rejected."""
    return session.scalar(
        select(func.md5(func.coalesce(func.string_agg(
            m.Question.id.cast(Text) + ":" + m.Question.review_status + ":" + m.Question.text
            + func.coalesce(m.Question.options.cast(Text), ""), aggregate_order_by(literal("|"), m.Question.id)), "")))
    )


class Library:
    """Lazily built indexes.

    A running server must not keep answering from an old copy after a textbook is re-imported or a
    question is rejected. Every ``check_every`` seconds the database content is fingerprinted and an
    index is rebuilt when its fingerprint changed (``refresh`` forces it at once).
    """

    def __init__(self, embedder: Embedder | None = None, persist: bool = True, check_every: float = 2.0) -> None:
        self._embedder = embedder
        self._persist = persist
        self._check_every = check_every
        self._checked = {"chunks": 0.0, "questions": 0.0}
        self._stamps: dict[str, str | None] = {"chunks": None, "questions": None}
        self._chunks: HybridIndex | None = None
        self._questions: HybridIndex | None = None
        self._lock = threading.Lock()

    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = get_embedder()
        return self._embedder

    def _directory(self):
        return get_settings().index_dir if self._persist else None

    def _fresh(self, name: str, session: Session, stamp) -> bool:
        """True when the index named ``name`` still matches the database (checked at most every few seconds)."""
        now = time.monotonic()
        if self._checked[name] and now - self._checked[name] < self._check_every:
            return True
        current = stamp(session)
        self._checked[name] = now
        if self._stamps[name] is None or current == self._stamps[name]:
            self._stamps[name] = current
            return True
        log.info("The %s changed in the database; rebuilding that index.", name)
        self._stamps[name] = current
        return False

    def chunks(self, session: Session) -> HybridIndex:
        with self._lock:
            if self._chunks is not None and not self._fresh("chunks", session, _chunk_stamp):
                self._chunks = None
            if self._chunks is None:
                name = get_settings().reranker_model
                self._stamps["chunks"] = _chunk_stamp(session)
                self._checked["chunks"] = time.monotonic()
                self._chunks = HybridIndex(
                    chunk_documents(session), self.embedder, self._directory(), "textbook_chunks",
                    reranker=cross_encoder_reranker(name) if name else None,
                )
            return self._chunks

    def questions(self, session: Session) -> HybridIndex:
        with self._lock:
            if self._questions is not None and not self._fresh("questions", session, _question_stamp):
                self._questions = None
            if self._questions is None:
                self._stamps["questions"] = _question_stamp(session)
                self._checked["questions"] = time.monotonic()
                self._questions = HybridIndex(question_documents(session), self.embedder, self._directory(), "questions")
            return self._questions

    def refresh(self) -> None:
        with self._lock:
            self._chunks = None
            self._questions = None


@lru_cache
def get_library() -> Library:
    return Library()
