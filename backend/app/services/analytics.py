"""Historical trends. They describe past papers and predict nothing."""
from collections import defaultdict

import numpy as np
from sqlalchemy.orm import Session

from app.db import models as m
from app.services.library import Library
from app.services.question_search import repeated_groups
from app.services.question_views import base_query, current_curriculum, mapping_for, public_question

DISCLAIMER = "These are counts from the papers loaded into PaperWise. They do not predict future examination questions."


def analytics(session: Session, library: Library, level: int, subject: str, include_model: bool = False) -> dict:
    sources = ["past_paper"] + (["model_paper"] if include_model else [])
    questions = list(
        session.scalars(
            base_query(level, subject)
            .where(m.Question.source_type.in_(sources), m.Question.review_status != "rejected")
            .order_by(m.Question.id)
        ).unique()
    )
    curriculum = current_curriculum(session)
    papers = {q.paper.key: q.paper for q in questions if q.paper}

    chapters: dict[int, dict] = {}
    topics: dict[int, dict] = {}
    for question in questions:
        mapping = mapping_for(question, curriculum.id)
        if mapping is None:
            continue
        year = question.paper.year
        marks = question.marks or 0
        chapter = chapters.setdefault(
            mapping.chapter.number,
            {"chapter": mapping.chapter.number, "title": mapping.chapter.title, "questions": 0, "marks": 0,
             "unknown_marks": 0, "by_year": defaultdict(lambda: {"questions": 0, "marks": 0})},
        )
        chapter["questions"] += 1
        chapter["marks"] += marks
        chapter["unknown_marks"] += question.marks is None
        chapter["by_year"][year]["questions"] += 1
        chapter["by_year"][year]["marks"] += marks
        if mapping.topic:
            topic = topics.setdefault(
                mapping.topic.id,
                {"topic_id": mapping.topic.id, "title": mapping.topic.title, "chapter": mapping.chapter.number,
                 "questions": 0, "marks": 0, "years": set()},
            )
            topic["questions"] += 1
            topic["marks"] += marks
            topic["years"].add(year)

    index = library.questions(session)
    questions = [q for q in questions if q.id in index]  # an index built a moment ago may lack a new one
    vectors = np.array([index.vector(q.id) for q in questions]) if questions else np.zeros((0, 1))
    repeats = []
    for members in repeated_groups(questions, vectors):
        group = sorted((questions[i] for i in members), key=lambda q: q.paper.year, reverse=True)
        years = sorted({q.paper.year for q in group})
        repeats.append(
            {"text": group[0].text, "times": len(group), "years": years, "type": group[0].question_type,
             "occurrences": [public_question(q, curriculum.id) for q in group]}
        )
    repeats.sort(key=lambda r: (-len(r["years"]), -r["times"], r["text"]))

    return {
        "disclaimer": DISCLAIMER,
        "papers": sorted(
            ({"year": p.year, "exam_type": p.exam_type, "session": p.session} for p in papers.values()),
            key=lambda p: (p["year"], p["exam_type"], p["session"] or ""),
        ),
        "total_questions": len(questions),
        "marks_note": "Marks count every printed question, including optional choices. Some 2024 parts have no printed marks.",
        "chapters": [
            {**c, "by_year": {str(y): v for y, v in sorted(c["by_year"].items())}}
            for _, c in sorted(chapters.items())
        ],
        "topics": sorted(
            ({**t, "years": sorted(t["years"])} for t in topics.values()),
            key=lambda t: (-t["questions"], -t["marks"], t["title"]),
        )[:25],
        "topics_note": "Topics are matched automatically and have not been checked by a person.",
        "repeated": repeats[:50],
    }
