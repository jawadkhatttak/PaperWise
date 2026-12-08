"""Practice, answer evaluation and mock examinations."""
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Library, LLMRouter, get_library, get_router, get_session
from app.api.schemas import (EvaluateRequest, GenerateRequest, MockCreateRequest, MockSubmitRequest, PracticeRequest)
from app.db import models as m
from app.services.evaluation.marker import evaluate
from app.services.generation import generate_questions
from app.services.mock_exam import MockExamError, build_mock_exam, exam_view, grade_mock_exam
from app.services.practice import PracticeError, practice_session
from app.services.question_views import load_options

router = APIRouter()


@router.post("/practice/session", tags=["practice"])
def start_practice(body: PracticeRequest, session: Session = Depends(get_session)) -> dict:
    try:
        return practice_session(session, body.class_level, body.subject, body.mode, body.count, body.chapters,
                                body.topics, body.years, body.types, body.sources, body.exclude_ids,
                                body.include_unchecked)
    except PracticeError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/practice/generate", tags=["practice"])
def generate(
    body: GenerateRequest, session: Session = Depends(get_session), library: Library = Depends(get_library),
    llm: LLMRouter = Depends(get_router),
) -> dict:
    try:
        return generate_questions(session, library, llm, body.class_level, body.subject, body.chapter, body.type,
                                  body.count, body.topic_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/evaluate", tags=["assessment"])
def mark(
    body: EvaluateRequest, session: Session = Depends(get_session), library: Library = Depends(get_library),
    llm: LLMRouter = Depends(get_router),
) -> dict:
    question = session.scalar(select(m.Question).where(m.Question.id == body.question_id).options(*load_options()))
    if question is None:
        raise HTTPException(404, "Question not found.")
    return asdict(evaluate(session, library, question, body.answer, llm if body.use_ai else None))


@router.get("/mock/templates", tags=["mock exams"])
def templates(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.scalars(select(m.MockExamTemplate).order_by(m.MockExamTemplate.key))
    return [
        {"key": t.key, "name": t.name, "class_level": t.school_class.level, "subject": t.subject.code,
         "duration_minutes": t.duration_minutes,
         "total_marks": t.total_marks, "verified": t.verified, "verification_note": t.verification_note,
         "source_document_id": t.source_document_id,
         "sections": [{k: s[k] for k in ("code", "title", "type", "set", "attempt", "marks_each")} for s in t.structure["sections"]]}
        for t in rows
    ]


@router.post("/mock/exams", tags=["mock exams"])
def create_exam(body: MockCreateRequest, session: Session = Depends(get_session)) -> dict:
    try:
        exam = build_mock_exam(session, body.template_key, body.include_unchecked)
        return exam_view(session, exam.id)
    except MockExamError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/mock/exams/{exam_id}", tags=["mock exams"])
def get_exam(exam_id: str, session: Session = Depends(get_session)) -> dict:
    try:
        return exam_view(session, exam_id)
    except MockExamError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/mock/exams/{exam_id}/submit", tags=["mock exams"])
def submit_exam(
    exam_id: str, body: MockSubmitRequest, session: Session = Depends(get_session),
    library: Library = Depends(get_library), llm: LLMRouter = Depends(get_router),
) -> dict:
    if any(len(answer) > 8000 for answer in body.answers.values()):
        raise HTTPException(413, "One of the answers is too long.")
    try:
        return grade_mock_exam(session, library, exam_id, body.answers, llm if body.use_ai else None)
    except MockExamError as exc:
        raise HTTPException(404, str(exc)) from exc
