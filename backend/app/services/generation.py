"""AI-generated practice questions grounded in textbook passages and curriculum SLOs."""
import hashlib
import logging
import random
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.services.citations import chunk_citations
from app.services.library import Library
from app.services.llm import LLMRouter, LLMUnavailable
from app.services.question_search import overlap
from app.services.question_views import current_curriculum, public_question

log = logging.getLogger(__name__)

_SYSTEM = """You write practice questions for Class {level} {subject} students (BISE Peshawar).
Use only the numbered textbook passages and keep within the listed student learning outcomes.
Write {count} question(s) of type "{type}". {rules}
Every question needs "ref" (the passage number) and "evidence": a sentence copied exactly from that passage that
proves the answer. Do not invent facts. Reply with JSON only: {{"questions": [{schema}]}}"""

_RULES = {
    "mcq": ("Each has four distinct options and exactly one correct answer.",
            '{"text":"","options":["","","",""],"answer":"A","ref":"S1","evidence":""}'),
    "short": ("Each is worth 4 marks with a marking scheme whose marks add up to 4.",
              '{"text":"","points":[{"marks":2,"label":"","expected":""}],"ref":"S1","evidence":""}'),
    "long": ("Each is worth 4 marks and asks for explanation, with a marking scheme whose marks add up to 4.",
             '{"text":"","points":[{"marks":1,"label":"","expected":""}],"ref":"S1","evidence":""}'),
}


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def validate_generated(item: dict, question_type: str, passages: dict[str, str]) -> dict | None:
    """Reject anything malformed or whose evidence is not literally in the cited passage."""
    try:
        text = str(item["text"]).strip()
        ref = str(item["ref"]).strip("[] ")
        evidence = str(item["evidence"]).strip()
        passage = passages[ref]
        if len(text) < 10 or len(_words(evidence).split()) < 5 or _words(evidence) not in _words(passage):
            return None
        cleaned = {"text": text, "ref": ref, "evidence": evidence}
        if question_type == "mcq":
            options = [str(o).strip() for o in item["options"]]
            answer = str(item["answer"]).strip().upper()
            if len(options) != 4 or len({o.lower() for o in options}) != 4 or not all(options) or answer not in "ABCD" or len(answer) != 1:
                return None
            cleaned.update(options=options, answer=answer)
        else:
            points = [{"marks": float(p["marks"]), "label": str(p["label"])[:120], "expected": str(p["expected"]).strip()}
                      for p in item["points"]]
            if not points or any(p["marks"] <= 0 or not p["expected"] for p in points) or abs(sum(p["marks"] for p in points) - 4) > 0.01:
                return None
            cleaned.update(points=points)
        return cleaned
    except (KeyError, TypeError, ValueError):
        return None


def generate_questions(
    session: Session, library: Library, router: LLMRouter, level: int, subject: str, chapter: int,
    question_type: str = "mcq", count: int = 5, topic_id: int | None = None, rng: random.Random | None = None,
) -> dict:
    if not router.configured:
        raise LLMUnavailable("Generating questions needs an AI provider. Add a free API key to the .env file.")
    curriculum = current_curriculum(session)
    row = session.scalar(
        select(m.CurriculumChapter).join(m.SchoolClass, m.CurriculumChapter.class_id == m.SchoolClass.id)
        .join(m.Subject, m.CurriculumChapter.subject_id == m.Subject.id)
        .where(m.CurriculumChapter.curriculum_version_id == curriculum.id, m.SchoolClass.level == level,
               m.Subject.code == subject, m.CurriculumChapter.number == chapter)
    )
    if row is None:
        raise ValueError("That chapter is not in the current curriculum.")
    rng = rng or random.Random()
    topic = next((t for t in row.topics if t.id == topic_id), None)
    outcomes = rng.sample(list(row.outcomes), min(6, len(row.outcomes)))
    query = topic.title if topic else " ".join(o.text for o in outcomes[:3]) or row.title
    hits = library.chunks(session).search(
        query, k=12 if topic is None else 5,
        where=lambda meta: meta["class"] == level and meta["subject"] == subject and meta["chapter"] == chapter and meta["kind"] != "exercise",
    )
    if not hits:
        raise ValueError("No textbook text is available for this chapter, so grounded questions cannot be generated.")
    selected = hits if topic else rng.sample(hits, min(5, len(hits)))
    citations = chunk_citations(session, [h.id for h in selected])
    passages = {c["ref"]: c["excerpt"] for c in citations}
    rules, schema = _RULES[question_type]
    system = _SYSTEM.format(level=level, subject=subject.title(), count=count, type=question_type, rules=rules, schema=schema)
    prompt = (
        f"Chapter {chapter}: {row.title}" + (f"\nTopic: {topic.title}" if topic else "")
        + "\nStudent learning outcomes:\n" + "\n".join(f"- {o.text}" for o in outcomes)
        + "\n\nPassages:\n" + "\n\n".join(f"[{r}] {t}" for r, t in passages.items())
    )
    data, result = router.complete_json(system, prompt, max_tokens=8192)

    school_class = session.scalar(select(m.SchoolClass).where(m.SchoolClass.level == level))
    subject_row = session.scalar(select(m.Subject).where(m.Subject.code == subject))
    existing = list(session.scalars(select(m.Question.text).where(
        m.Question.class_id == school_class.id, m.Question.subject_id == subject_row.id,
        m.Question.original_chapter == chapter)))
    created, rejected = [], 0
    for raw in list(data.get("questions", []))[:count]:
        item = validate_generated(raw, question_type, passages) if isinstance(raw, dict) else None
        if item is None or any(overlap(item["text"], text) > 0.85 for text in existing):
            rejected += 1
            continue
        citation = next(c for c in citations if c["ref"] == item["ref"])
        key = "ai-" + hashlib.sha256(f"{level}{chapter}{item['text']}".encode()).hexdigest()[:20]
        if session.scalar(select(m.Question.id).where(m.Question.key == key)):
            rejected += 1
            continue
        question = m.Question(
            key=key, source_type="ai_generated", textbook_id=citation["textbook_id"], class_id=school_class.id,
            subject_id=subject_row.id, question_type=question_type, text=item["text"], options=item.get("options"),
            marks=1 if question_type == "mcq" else 4, answer_key=item.get("answer"),
            answer_source="ai_generated", original_chapter=chapter, source_page=citation["page_start"],
            evidence={"chunk_id": citation["chunk_id"], "quote": item["evidence"], "model": result.model,
                      "outcomes": [o.code for o in outcomes]},
        )
        if "points" in item:
            question.marking_scheme = m.MarkingScheme(points=item["points"], origin="ai_generated", note="AI-generated marking scheme.")
        question.topic_mappings.append(m.QuestionTopicMapping(
            curriculum_version_id=curriculum.id, chapter_id=row.id, topic_id=topic_id if topic else None, method="generated"))
        question.relevance.append(m.QuestionRelevance(
            curriculum_version_id=curriculum.id, status="current", method="generated",
            note="Generated from the current textbook chapter."))
        session.add(question)
        existing.append(item["text"])
        created.append(question)
    session.commit()
    library.refresh()
    for question in created:
        session.refresh(question)
    return {"questions": [public_question(q, curriculum.id) for q in created], "rejected": rejected, "model": result.model}
