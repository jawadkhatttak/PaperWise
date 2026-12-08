"""Build and mark mock examinations from a configurable, source-backed template."""
import random
import uuid
from collections import defaultdict
from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import models as m
from app.services.evaluation.marker import evaluate
from app.services.library import Library
from app.services.llm import LLMRouter
from app.services.question_search import overlap
from app.services.question_views import current_curriculum, eligible_query, mapping_for, public_question

# Real questions first, then textbook exercises, then generated ones.
SOURCE_PRIORITY = {"past_paper": 0, "model_paper": 0, "textbook_exercise": 1, "ai_generated": 2}


class MockExamError(ValueError):
    pass


class _Bank:
    def __init__(self, questions: list[m.Question], curriculum_id: int, rng: random.Random) -> None:
        self.by_chapter: dict[int, list[m.Question]] = defaultdict(list)
        rng.shuffle(questions)
        for question in sorted(questions, key=lambda q: SOURCE_PRIORITY[q.source_type]):
            if mapping := mapping_for(question, curriculum_id):
                self.by_chapter[mapping.chapter.number].append(question)
        self.used: list[m.Question] = []
        self.rng = rng

    def take(self, chapter: int, predicate) -> m.Question | None:
        options = [
            q for q in self.by_chapter.get(chapter, [])
            if predicate(q) and all(q.id != u.id and overlap(q.text, u.text) < 0.7 for u in self.used)
        ]
        if not options:
            return None
        # Mix past papers and model papers rather than always using the same few.
        best = SOURCE_PRIORITY[options[0].source_type]
        choice = self.rng.choice([q for q in options if SOURCE_PRIORITY[q.source_type] == best])
        self.used.append(choice)
        return choice


def build_mock_exam(session: Session, template_key: str, include_unchecked: bool = False, rng: random.Random | None = None) -> m.MockExam:
    template = session.scalar(select(m.MockExamTemplate).where(m.MockExamTemplate.key == template_key))
    if template is None:
        raise MockExamError("Unknown mock exam pattern.")
    rng = rng or random.Random()
    level = template.school_class.level
    subject = session.get(m.Subject, template.subject_id).code
    questions = list(session.scalars(eligible_query(session, level, subject, include_unchecked)).unique())
    bank = _Bank(questions, current_curriculum(session).id, rng)
    exam = m.MockExam(id=str(uuid.uuid4()), template_id=template.id, warnings=[])
    warnings: list[str] = []
    position = 0

    def add(question: m.Question, section: str, group: int, part: str | None, marks: int) -> None:
        nonlocal position
        position += 1
        exam.items.append(
            m.MockExamQuestion(question_id=question.id, section=section, group_number=group, part=part,
                               marks=marks, position=position)
        )

    for section in template.structure["sections"]:
        code = section["code"]
        if section["type"] == "long":
            for group, parts in enumerate(section["questions"], 1):
                for index, spec in enumerate(parts):
                    chapter, marks = spec["chapter"], spec["marks"]
                    question = (
                        bank.take(chapter, lambda q: q.question_type == "long" and q.marks == marks)
                        or bank.take(chapter, lambda q: q.question_type == "long" and q.marks is None)
                        or bank.take(chapter, lambda q: q.question_type in ("long", "short"))
                    )
                    if question is None:
                        warnings.append(f"Section {code}: no {marks}-mark part available for chapter {chapter}.")
                        continue
                    if question.marks != marks:
                        warnings.append(
                            f"Section {code} question {group}: a part originally worth "
                            f"{question.marks or 'unstated'} marks is used for {marks} marks."
                        )
                    add(question, code, group, "ab"[index], marks)
        else:
            group = 0
            for chapter, needed in section["chapters"].items():
                for _ in range(needed):
                    question = bank.take(
                        int(chapter),
                        lambda q: q.question_type == section["type"]
                        and (section["type"] != "mcq" or q.answer_key is not None),
                    )
                    if question is None:
                        warnings.append(f"Section {code}: not enough questions for chapter {chapter}.")
                        continue
                    group += 1
                    add(question, code, group, None, section["marks_each"])
    if not exam.items:
        raise MockExamError("There are no questions to build this exam. Import papers and run the curriculum mapping.")
    exam.warnings = warnings
    session.add(exam)
    session.commit()
    return exam


def _load(session: Session, exam_id: str) -> m.MockExam:
    exam = session.scalar(
        select(m.MockExam).where(m.MockExam.id == exam_id)
        .options(selectinload(m.MockExam.items).selectinload(m.MockExamQuestion.question))
    )
    if exam is None:
        raise MockExamError("This mock exam no longer exists. Start a new one.")
    return exam


def exam_view(session: Session, exam_id: str) -> dict:
    exam = _load(session, exam_id)
    template, curriculum = exam.template, current_curriculum(session)
    sections = []
    for spec in template.structure["sections"]:
        sections.append(
            {
                "code": spec["code"], "title": spec["title"], "type": spec["type"], "attempt": spec["attempt"],
                "set": spec["set"], "marks_each": spec["marks_each"],
                "items": [
                    {"item_id": i.id, "group": i.group_number, "part": i.part, "marks": i.marks,
                     "question": public_question(i.question, curriculum.id)}
                    for i in exam.items if i.section == spec["code"]
                ],
            }
        )
    return {
        "id": exam.id, "template_key": template.key, "name": template.name, "class_level": template.school_class.level,
        "duration_minutes": template.duration_minutes, "total_marks": template.total_marks,
        "verified_pattern": template.verified, "verification_note": template.verification_note,
        "warnings": exam.warnings, "sections": sections,
    }


def grade_mock_exam(
    session: Session, library: Library, exam_id: str, answers: dict[int, str], router: LLMRouter | None = None
) -> dict:
    exam = _load(session, exam_id)
    template, curriculum = exam.template, current_curriculum(session)
    total, available, pending = 0.0, 0.0, 0.0
    sections, by_chapter = [], defaultdict(lambda: {"awarded": 0.0, "available": 0.0})
    for spec in template.structure["sections"]:
        groups: dict[int, list[m.MockExamQuestion]] = defaultdict(list)
        for item in exam.items:
            if item.section == spec["code"]:
                groups[item.group_number].append(item)
        attempted = [g for g, items in sorted(groups.items()) if any(answers.get(i.id, "").strip() for i in items)]
        counted = set(attempted[: spec["attempt"]])
        results, section_total, section_pending = [], 0.0, 0.0
        for group, items in sorted(groups.items()):
            for item in items:
                answer = answers.get(item.id, "")
                result = evaluate(session, library, item.question, answer, router if answer.strip() else None)
                scale = item.marks / result.max_marks if result.max_marks else 1.0
                awarded = None if result.marks_awarded is None else round(result.marks_awarded * scale * 2) / 2
                if not answer.strip():
                    awarded = 0.0
                data = asdict(result)
                data.update(
                    item_id=item.id, group=group, part=item.part, max_marks=item.marks, marks_awarded=awarded,
                    answer=answer, counted=group in counted,
                    extra_attempt=group in attempted and group not in counted,
                    question=public_question(item.question, curriculum.id),
                )
                for point in data["breakdown"]:
                    point["marks"] = round(point["marks"] * scale, 2)
                    point["awarded"] = round(point["awarded"] * scale, 2)
                results.append(data)
                if group in counted:
                    if awarded is None:
                        section_pending += item.marks
                    else:
                        section_total += awarded
                        mapping = mapping_for(item.question, curriculum.id)
                        if mapping:
                            by_chapter[mapping.chapter.number]["awarded"] += awarded
                            by_chapter[mapping.chapter.number]["available"] += item.marks
        maximum = spec["attempt"] * spec["marks_each"]
        sections.append(
            {"code": spec["code"], "title": spec["title"], "awarded": section_total, "maximum": maximum,
             "pending_self_marking": section_pending, "attempted": len(attempted), "required": spec["attempt"],
             "results": results}
        )
        total, available, pending = total + section_total, available + maximum, pending + section_pending
    return {
        "exam_id": exam.id, "name": template.name, "class_level": template.school_class.level,
        "total_awarded": total, "total_marks": available, "pending_self_marking": pending,
        "sections": sections,
        "chapters": [{"chapter": c, **v} for c, v in sorted(by_chapter.items())],
        "notice": "MCQs are checked exactly. Written marks are estimates, not an examiner's marks. "
        "If you attempted more questions than required, only the first ones in paper order are counted.",
    }
