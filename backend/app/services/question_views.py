"""Public representations of questions and the standard filters for them.

Answers and marking points are never included here; they are revealed only by evaluation.
"""
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import MissingData
from app.db import models as m

SOURCE_LABELS = {
    "past_paper": "Past paper",
    "model_paper": "Official model paper",
    "textbook_exercise": "Textbook exercise",
    "ai_generated": "AI-generated practice",
}


def load_options() -> tuple:
    return (
        joinedload(m.Question.school_class),
        joinedload(m.Question.subject),
        joinedload(m.Question.paper).joinedload(m.PastPaper.source),
        selectinload(m.Question.marking_scheme),
        selectinload(m.Question.topic_mappings).joinedload(m.QuestionTopicMapping.chapter),
        selectinload(m.Question.topic_mappings).joinedload(m.QuestionTopicMapping.topic),
        selectinload(m.Question.relevance),
    )


def current_curriculum(session: Session) -> m.CurriculumVersion:
    row = session.scalar(select(m.CurriculumVersion).where(m.CurriculumVersion.is_default))
    if row is None:
        raise MissingData("No default curriculum. Run the catalog import first.")
    return row


def base_query(level: int, subject: str) -> Select:
    return (
        select(m.Question)
        .join(m.SchoolClass, m.Question.class_id == m.SchoolClass.id)
        .join(m.Subject, m.Question.subject_id == m.Subject.id)
        .where(m.SchoolClass.level == level, m.Subject.code == subject)
        .options(*load_options())
    )


def eligible_query(
    session: Session, level: int, subject: str, include_unchecked: bool = False
) -> Select:
    """Questions that the current curriculum allows in practice.

    ``include_unchecked`` additionally allows items still waiting for human review.
    Out-of-syllabus and rejected questions are never eligible.
    """
    curriculum = current_curriculum(session)
    statuses = list(m.PRACTICE_ELIGIBLE) + (["needs_review"] if include_unchecked else [])
    reviews = ["unreviewed", "verified"] + (["flagged"] if include_unchecked else [])
    return (
        base_query(level, subject)
        .join(
            m.QuestionRelevance,
            (m.QuestionRelevance.question_id == m.Question.id)
            & (m.QuestionRelevance.curriculum_version_id == curriculum.id),
        )
        .where(m.QuestionRelevance.status.in_(statuses), m.Question.review_status.in_(reviews))
        # Exercises and generated questions of a retired edition stay as history but are not offered.
        .where(or_(m.Question.textbook_id.is_(None),
                   m.Question.textbook_id.in_(select(m.Textbook.id).where(m.Textbook.is_active))))
    )


def mapping_for(question: m.Question, curriculum_id: int) -> m.QuestionTopicMapping | None:
    return next((t for t in question.topic_mappings if t.curriculum_version_id == curriculum_id), None)


def public_question(question: m.Question, curriculum_id: int) -> dict:
    paper = question.paper
    mapping = mapping_for(question, curriculum_id)
    return {
        "id": question.id,
        "key": question.key,  # stable across re-imports and devices
        "type": question.question_type,
        "text": question.text,
        "options": question.options,
        "marks": question.marks,
        "class_level": question.school_class.level,
        "subject": question.subject.code,
        "source_type": question.source_type,
        "source_label": SOURCE_LABELS[question.source_type],
        "year": paper.year if paper else None,
        "exam_type": paper.exam_type if paper else None,
        "session": paper.session if paper else None,
        "board": paper.board if paper else None,
        "section": question.section_label,
        "number": question.question_number,
        "chapter": mapping.chapter.number if mapping else question.original_chapter,
        "chapter_title": mapping.chapter.title if mapping else None,
        "topic_id": mapping.topic_id if mapping else None,
        "topic": mapping.topic.title if mapping and mapping.topic else None,
        "original_chapter": question.original_chapter,
        "verified": question.review_status == "verified",
        "flagged": question.review_status == "flagged",
        "self_mark": question.self_mark,
        "has_official_scheme": bool(question.marking_scheme and question.marking_scheme.origin == "official"),
        "document_ids": paper.document_ids if paper else [],
    }
