"""Past-paper search: repeated, similar and related questions, closest first.

The interface shows the closest few and keeps the rest behind "Show more".
"""
import re

import numpy as np
from sqlalchemy.orm import Session

from app.db import models as m
from app.services.library import Library, question_search_text
from app.services.question_views import base_query, current_curriculum, public_question
from app.services.text import core_words, entities, tokens

PAPER_SOURCES = ("past_paper", "model_paper")

# Limits for calling a question related to a search.
RELATED_MEANING = 0.72  # alike in meaning, whatever the words
PARTLY = (0.5, 0.60)  # at least half the searched words, and this alike in meaning
CLOSE_MEANING = 0.74  # strict enough to list beneath an answer
OTHER_VERSIONS_RELATED = 0.76
MOST_SHOWN = {"repeated": 20, "similar": 15, "related": 30}


def topic_words(query: str) -> set[str]:
    """The words that name the topic, without ones that only shape the question."""
    words = core_words(query)
    filler = {"type", "kind"}
    if re.search(r"\bhow\s+(do|does)\b.*\bworks?\b", query, re.IGNORECASE):
        filler.add("work")  # "how does a transformer work" is about transformers, not work
    return words - filler or words


def mentions(query: str, candidate: str) -> bool:
    """True when the words searched for appear close together, as in "electric and magnetic fields"."""
    wanted = topic_words(query)
    words = tokens(candidate)
    if not wanted or len(wanted) > 4:
        return False
    width = len(wanted) + 1
    return any(wanted <= set(words[i : i + width]) for i in range(len(words)))

def overlap(a: str, b: str) -> float:
    first, second = core_words(a), core_words(b)
    return len(first & second) / len(first | second) if first | second else 0.0


def relation(query: str, candidate: str, similarity: float, same_chapter: bool = False) -> str | None:
    """Classify how a candidate relates to a query.

    repeated: essentially the same question with minor wording changes
    similar:  different wording or numbers but the same concept
    related:  a broader related topic
    """
    shared = overlap(query, candidate)
    same_data = entities(query) == entities(candidate)
    if same_data and (shared >= 0.75 or (similarity >= 0.93 and shared >= 0.6)):
        return "repeated"
    if similarity >= 0.85 or (shared >= 0.5 and similarity >= 0.75):
        return "similar"
    if similarity >= 0.74 or (same_chapter and similarity >= 0.68):
        return "related"
    return None


def _matches(
    session: Session, library: Library, query: str, level: int, subject: str, chapter: int | None,
    sources: tuple[str, ...],
) -> list[dict]:
    """Candidates for a search with everything needed to classify and rank them, best first."""
    index = library.questions(session)
    hits = index.search(
        query, k=60,
        where=lambda meta: meta["class"] == level and meta["subject"] == subject and meta["source_type"] in sources
        and (chapter is None or meta["chapter"] == chapter),
    )
    rows = {q.id: q for q in session.scalars(
        base_query(level, subject).where(m.Question.id.in_([h.id for h in hits]), m.Question.review_status != "rejected")
    ).unique()}
    wanted = topic_words(query)
    found = []
    for hit in hits:
        question = rows.get(hit.id)
        if question is None:
            continue
        share = len(wanted & index.words(hit.id)) / len(wanted) if wanted else 0.0
        named = mentions(query, question.text)
        found.append({
            "question": question, "kind": relation(query, question.text, hit.dense), "dense": hit.dense,
            "share": share, "named": named, "rank": hit.dense + 0.15 * share + 0.1 * named,
        })
    return sorted(found, key=lambda x: -x["rank"])


def search_questions(
    session: Session, library: Library, query: str, level: int, subject: str, chapter: int | None = None,
    include_model: bool = True,
) -> dict:
    sources = PAPER_SOURCES if include_model else ("past_paper",)
    curriculum = current_curriculum(session)
    grouped: dict[str, list[dict]] = {"repeated": [], "similar": [], "related": []}
    for match in _matches(session, library, query, level, subject, chapter, sources):
        kind = match["kind"]
        if kind not in ("repeated", "similar"):
            related = (
                match["named"] or match["share"] == 1 or match["dense"] >= RELATED_MEANING
                or (match["share"] >= PARTLY[0] and match["dense"] >= PARTLY[1])
            )
            kind = "related" if related else None
        if kind and len(grouped[kind]) < MOST_SHOWN[kind]:
            grouped[kind].append({**public_question(match["question"], curriculum.id), "similarity": round(match["dense"], 3)})
    return grouped


def close_questions(
    session: Session, library: Library, query: str, level: int, subject: str, limit: int = 6
) -> list[dict]:
    """The few past and model paper questions closest to what a student asked, MCQs included."""
    curriculum = current_curriculum(session)
    found = []
    order = {"repeated": 0, "similar": 1}
    matches = _matches(session, library, query, level, subject, None, PAPER_SOURCES)
    for match in sorted(matches, key=lambda x: order.get(x["kind"], 2)):  # stable: best first within each
        close = (
            match["kind"] in order or match["named"] or match["share"] == 1 or match["dense"] >= CLOSE_MEANING
            or (match["share"] >= PARTLY[0] and match["dense"] >= 0.68)
        )
        if close and not match["question"].review_status == "rejected":
            found.append(public_question(match["question"], curriculum.id))
        if len(found) == limit:
            break
    return found


def related_to(session: Session, library: Library, question: m.Question, limit: int = 8) -> dict:
    index = library.questions(session)
    if question.id not in index:  # rejected, or too new for the index
        return {"repeated": [], "similar": [], "related": []}
    level, subject = question.school_class.level, question.subject.code
    hits = index.search(
        question_search_text(question), k=60, mode="dense",
        where=lambda meta: meta["class"] == level and meta["subject"] == subject and meta["source_type"] in PAPER_SOURCES,
    )
    curriculum = current_curriculum(session)
    rows = {q.id: q for q in session.scalars(
        base_query(level, subject).where(m.Question.id.in_([h.id for h in hits]), m.Question.review_status != "rejected")
    ).unique()}
    own = index.vector(question.id)
    grouped: dict[str, list[dict]] = {"repeated": [], "similar": [], "related": []}
    for hit in hits:
        other = rows.get(hit.id)
        if other is None or other.id == question.id:
            continue
        similarity = float(own @ index.vector(other.id))
        kind = relation(question.text, other.text, similarity)
        if kind == "related" and similarity < OTHER_VERSIONS_RELATED:
            continue
        # Every repeat is worth knowing; looser matches are kept to a handful.
        if kind and (kind == "repeated" or len(grouped[kind]) < limit):
            grouped[kind].append({**public_question(other, curriculum.id), "similarity": round(similarity, 3)})
    return grouped


def repeated_groups(questions: list[m.Question], vectors: np.ndarray) -> list[list[int]]:
    """Group indexes of questions that are repeats of each other.

    A question joins a group only if it repeats every member, so a chain of small
    wording changes cannot pull different questions together.
    """
    if not questions:
        return []
    similarity = vectors @ vectors.T

    def repeats(i: int, j: int) -> bool:
        a, b = questions[i], questions[j]
        return (
            a.class_id == b.class_id and a.subject_id == b.subject_id
            and (a.question_type == "mcq") == (b.question_type == "mcq")
            and relation(a.text, b.text, float(similarity[i, j])) == "repeated"
        )

    groups: list[list[int]] = []
    for i in range(len(questions)):
        home = next((g for g in groups if all(repeats(i, j) for j in g)), None)
        if home is None:
            groups.append([i])
        else:
            home.append(i)
    return [members for members in groups if len(members) > 1]
