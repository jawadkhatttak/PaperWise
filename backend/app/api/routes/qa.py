from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import Library, LLMRouter, get_library, get_router, get_session
from app.api.schemas import FollowUpRequest, QARequest, SolveRequest
from app.core.config import get_settings
from app.services import ocr, solver
from app.services.qa import AnswerService

router = APIRouter(tags=["questions and answers"])


@router.post("/qa")
def ask(
    body: QARequest,
    session: Session = Depends(get_session),
    library: Library = Depends(get_library),
    llm: LLMRouter = Depends(get_router),
) -> dict:
    """Answer a question, with its textbook pages and the closest past-paper questions."""
    service = AnswerService(library, llm)
    return asdict(service.answer(
        session, body.question.strip(), body.class_level, body.subject, body.chapter, body.marks))


@router.post("/qa/follow-up")
def follow_up(
    body: FollowUpRequest,
    session: Session = Depends(get_session),
    library: Library = Depends(get_library),
    llm: LLMRouter = Depends(get_router),
) -> dict:
    """Continue a conversation, for example "explain that more simply". Nothing is stored."""
    service = AnswerService(library, llm)
    messages = [m.model_dump() for m in body.messages]
    return asdict(service.follow_up(session, messages, body.class_level, body.subject))


@router.post("/ocr")
def read_photo(file: UploadFile) -> dict:
    """Read printed text from a photo. Nothing is stored; the student edits the text before asking."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The image is larger than {get_settings().max_upload_mb} MB.")
    try:
        return asdict(ocr.read_photo(data, get_settings().ocr_engine))
    except ocr.InvalidImage as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/solver/formulas")
def formulas(subject: str | None = None) -> list[dict]:
    return [
        {"id": f.id, "subject": f.subject, "title": f.title, "expression": f.expression,
         "variables": [{"symbol": v.symbol, "name": v.name, "dimension": v.dimension} for v in f.variables]}
        for f in solver.FORMULAS.values() if subject in (None, f.subject)
    ]


@router.post("/solver/solve")
def solve(body: SolveRequest) -> list[dict]:
    try:
        if body.formula_id:
            return [asdict(solver.solve(body.formula_id, body.inputs))]
        solutions = solver.solve_text(body.text or "")
    except solver.SolverError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not solutions:
        raise HTTPException(422, "The values could not be read unambiguously. Choose a formula and enter them.")
    return [asdict(s) for s in solutions]
