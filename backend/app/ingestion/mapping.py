"""Suggest curriculum mappings and relevance for questions.

Suggestions are never silently trusted: uncertain ones are stored as ``needs_review``
and human decisions (reviewed=True) are never overwritten.
"""
import logging

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import models as m
from app.ingestion.common import upsert
from app.services.library import Library, question_search_text
from app.services.text import core_words

log = logging.getLogger(__name__)

# Calibrated for BGE-small: a question about a chapter normally scores well above this
# against at least one passage of that chapter. Shared key words also count as support.
TEXTBOOK_SUPPORT_THRESHOLD = 0.55
KEYWORD_SUPPORT_THRESHOLD = 0.5
TOPIC_CONFIDENCE_THRESHOLD = 0.60


def map_questions(session: Session, library: Library, curriculum: m.CurriculumVersion) -> dict[str, int]:
    chapters = session.scalars(
        select(m.CurriculumChapter)
        .where(m.CurriculumChapter.curriculum_version_id == curriculum.id)
        .options(selectinload(m.CurriculumChapter.topics), selectinload(m.CurriculumChapter.school_class),
                 selectinload(m.CurriculumChapter.subject))
    ).all()
    by_key = {(c.class_id, c.subject_id, c.number): c for c in chapters}
    topic_vectors = {
        c.id: library.embedder.encode([f"{c.title}: {t.title}" for t in c.topics]) for c in chapters if c.topics
    }
    chunks = library.chunks(session)
    questions = session.scalars(
        select(m.Question).options(selectinload(m.Question.topic_mappings), selectinload(m.Question.relevance),
                                   selectinload(m.Question.school_class), selectinload(m.Question.subject))
    ).all()
    vectors = library.embedder.encode([question_search_text(q) for q in questions])
    summary = {"current": 0, "needs_review": 0, "out_of_syllabus": 0}

    for question, vector in zip(questions, vectors):
        existing = next((r for r in question.relevance if r.curriculum_version_id == curriculum.id), None)
        if existing and existing.reviewed:
            summary[existing.status] = summary.get(existing.status, 0) + 1
            continue
        chapter = by_key.get((question.class_id, question.subject_id, question.original_chapter))
        if chapter is None:
            status, note = "needs_review", "No chapter with this number exists in the curriculum."
        else:
            topic, confidence = None, None
            if chapter.id in topic_vectors:
                scores = topic_vectors[chapter.id] @ vector
                best = int(np.argmax(scores))
                confidence = float(scores[best])
                if confidence >= TOPIC_CONFIDENCE_THRESHOLD:
                    topic = chapter.topics[best]
            method = {"model_paper": "ai_transcription", "past_paper": "ai_transcription",
                      "textbook_exercise": "textbook", "ai_generated": "generated"}[question.source_type]
            # A generated question was written for a chosen topic; guessing again would replace it.
            keep_chosen = question.source_type == "ai_generated" and any(
                t.curriculum_version_id == curriculum.id for t in question.topic_mappings)
            if not keep_chosen:
                upsert(session, m.QuestionTopicMapping,
                       {"question_id": question.id, "curriculum_version_id": curriculum.id},
                       {"chapter_id": chapter.id, "topic_id": topic.id if topic else None, "method": method,
                        "confidence": confidence, "review_status": "unreviewed"})
            hits = chunks.search(
                question_search_text(question), k=3,
                where=lambda meta: meta["class"] == question.school_class.level
                and meta["subject"] == question.subject.code and meta["chapter"] == chapter.number,
            ) if len(chunks) else []
            wanted = core_words(question_search_text(question))
            found = set().union(*(chunks.words(h.id) for h in hits)) if hits else set()
            supported = any(h.dense >= TEXTBOOK_SUPPORT_THRESHOLD for h in hits) or bool(
                wanted and len(wanted & found) / len(wanted) >= KEYWORD_SUPPORT_THRESHOLD
            )
            if len(chunks) and not supported:
                status, note = "needs_review", "Little matching text was found in this textbook chapter."
            elif question.review_status == "flagged":
                status, note = "needs_review", "The question or its answer is flagged for checking."
            else:
                status, note = "current", f"Chapter {chapter.number} is part of {curriculum.name}."
        upsert(session, m.QuestionRelevance, {"question_id": question.id, "curriculum_version_id": curriculum.id},
               {"status": status, "method": "chapter_mapping", "note": note, "reviewed": False})
        summary[status] += 1
    session.flush()
    log.info("Curriculum mapping: %s", summary)
    return summary
