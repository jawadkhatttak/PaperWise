"""Practice sessions: chapter, topic, past-paper, weak-topic and random modes."""
import random
from collections import defaultdict

from sqlalchemy.orm import Session

from app.db import models as m
from app.services.question_views import current_curriculum, eligible_query, mapping_for, public_question

MODES = ("chapter", "topic", "past_paper", "weak", "random")


class PracticeError(ValueError):
    pass


def practice_session(
    session: Session,
    level: int,
    subject: str,
    mode: str,
    count: int = 10,
    chapters: list[int] | None = None,
    topics: list[int] | None = None,
    years: list[int] | None = None,
    types: list[str] | None = None,
    sources: list[str] | None = None,
    exclude_ids: list[int] | None = None,
    include_unchecked: bool = False,
    rng: random.Random | None = None,
) -> dict:
    if mode not in MODES:
        raise PracticeError(f"Unknown practice mode '{mode}'.")
    if mode in ("chapter", "weak") and not (chapters or topics):
        raise PracticeError(
            "Choose at least one chapter." if mode == "chapter"
            else "There are no weak topics yet. Answer some practice questions first."
        )
    if mode == "topic" and not topics:
        raise PracticeError("Choose at least one topic.")
    rng = rng or random.Random()
    curriculum = current_curriculum(session)
    query = eligible_query(session, level, subject, include_unchecked)
    if mode == "past_paper":
        # Actual examination papers by default; official model papers only when asked for.
        sources = [s for s in sources or [] if s in ("past_paper", "model_paper")] or ["past_paper"]
    if sources:
        query = query.where(m.Question.source_type.in_(sources))
    if types:
        query = query.where(m.Question.question_type.in_(types))
    questions = list(session.scalars(query).unique())

    def keep(question: m.Question) -> bool:
        # A multiple choice question without a stored answer cannot be checked.
        if question.question_type == "mcq" and question.answer_key is None and not include_unchecked:
            return False
        mapping = mapping_for(question, curriculum.id)
        if mode == "past_paper" and years and question.paper.year not in years:
            return False
        if mode in ("chapter", "topic", "weak", "past_paper") and (chapters or topics):
            if mapping is None:
                return False
            return mapping.chapter.number in (chapters or []) or mapping.topic_id in (topics or [])
        return True

    pool = [q for q in questions if keep(q)]
    rng.shuffle(pool)
    seen = set(exclude_ids or [])
    pool.sort(key=lambda q: q.id in seen)  # unseen questions first (stable sort keeps the shuffle)

    if mode == "weak":
        # Take turns between the weak chapters so one large chapter does not dominate.
        buckets: dict[int, list[m.Question]] = defaultdict(list)
        for question in pool:
            buckets[mapping_for(question, curriculum.id).chapter.number].append(question)
        pool = []
        while any(buckets.values()):
            for key in list(buckets):
                if buckets[key]:
                    pool.append(buckets[key].pop(0))

    # Avoid asking the same wording twice in one session.
    chosen, texts = [], set()
    for question in pool:
        marker = " ".join(question.text.lower().split())
        if marker not in texts:
            chosen.append(question)
            texts.add(marker)
        if len(chosen) == count:
            break
    if mode == "past_paper" and years and len(years) == 1:
        chosen.sort(key=lambda q: (q.section_label or "", q.id))
    return {
        "questions": [public_question(q, curriculum.id) for q in chosen],
        "available": len(pool),
        "requested": count,
    }
