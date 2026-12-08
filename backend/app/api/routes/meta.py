"""Catalogue data the interface needs: classes, subjects, chapters and system status."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import LLMRouter, get_router, get_session
from app.db import models as m
from app.services.question_views import current_curriculum

router = APIRouter(tags=["catalogue"])


@router.get("/health")
def health(session: Session = Depends(get_session)) -> dict:
    session.execute(select(1))
    return {"status": "ok"}


@router.get("/meta")
def meta(
    session: Session = Depends(get_session), llm: LLMRouter = Depends(get_router)
) -> dict:
    curriculum = current_curriculum(session)
    subjects = session.scalars(select(m.Subject).order_by(m.Subject.id)).all()
    classes = session.scalars(select(m.SchoolClass).order_by(m.SchoolClass.level)).all()
    chapters = session.scalars(
        select(m.CurriculumChapter)
        .where(m.CurriculumChapter.curriculum_version_id == curriculum.id)
        .options(selectinload(m.CurriculumChapter.topics), selectinload(m.CurriculumChapter.school_class),
                 selectinload(m.CurriculumChapter.subject))
        .order_by(m.CurriculumChapter.number)
    ).all()
    counts: dict[int, dict[str, int]] = {}
    rows = session.execute(
        select(m.QuestionTopicMapping.chapter_id, m.Question.question_type, func.count())
        .join(m.Question, m.Question.id == m.QuestionTopicMapping.question_id)
        .join(m.QuestionRelevance, (m.QuestionRelevance.question_id == m.Question.id)
              & (m.QuestionRelevance.curriculum_version_id == curriculum.id))
        .where(m.QuestionTopicMapping.curriculum_version_id == curriculum.id,
               m.QuestionRelevance.status.in_(m.PRACTICE_ELIGIBLE),
               m.Question.review_status.in_(("unreviewed", "verified")),
               # Practice leaves out multiple choice questions that have no stored answer.
               ~((m.Question.question_type == "mcq") & m.Question.answer_key.is_(None)))
        .group_by(m.QuestionTopicMapping.chapter_id, m.Question.question_type)
    )
    for chapter_id, kind, number in rows:
        counts.setdefault(chapter_id, {})[kind] = number
    textbooks = session.scalars(
        select(m.Textbook).where(m.Textbook.is_active)
        .options(selectinload(m.Textbook.school_class), selectinload(m.Textbook.subject), selectinload(m.Textbook.source))
    ).all()
    years = session.execute(
        select(m.SchoolClass.level, m.Subject.code, m.PastPaper.year)
        .join(m.SchoolClass, m.PastPaper.class_id == m.SchoolClass.id)
        .join(m.Subject, m.PastPaper.subject_id == m.Subject.id)
        .distinct().order_by(m.PastPaper.year)
    ).all()
    return {
        "curriculum": {"code": curriculum.code, "name": curriculum.name, "note": curriculum.note},
        "classes": [{"level": c.level, "name": c.name} for c in classes],
        "subjects": [{"code": s.code, "name": s.name, "is_active": s.is_active} for s in subjects],
        "chapters": [
            {
                "id": c.id, "class_level": c.school_class.level, "subject": c.subject.code, "number": c.number,
                "title": c.title, "weight_marks": c.weight_marks, "question_counts": counts.get(c.id, {}),
                "topics": [{"id": t.id, "code": t.code, "title": t.title} for t in c.topics],
            }
            for c in chapters
        ],
        "textbooks": [
            {"id": t.id, "class_level": t.school_class.level, "subject": t.subject.code, "title": t.title,
             "academic_year": t.academic_year, "document_id": t.source_document_id, "provenance": t.source.provenance}
            for t in textbooks
        ],
        "paper_years": [{"class_level": level, "subject": code, "year": year} for level, code, year in years],
        "ai": {"configured": llm.configured, "providers": llm.describe()},
    }


@router.get("/chapters/{chapter_id}/outcomes")
def outcomes(chapter_id: int, session: Session = Depends(get_session)) -> list[dict]:
    chapter = session.get(m.CurriculumChapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "Chapter not found.")
    return [{"code": o.code, "category": o.category, "text": o.text, "level": o.cognitive_level} for o in chapter.outcomes]
