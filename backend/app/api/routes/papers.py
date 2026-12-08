"""Past-paper search, analytics and access to original documents."""
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import Library, get_library, get_session
from app.core.config import get_settings
from app.db import models as m
from app.services.analytics import analytics
from app.services.question_search import related_to, search_questions
from app.services.question_views import base_query, current_curriculum, load_options, public_question

router = APIRouter(tags=["past papers"])

MEDIA_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def _source_path(relative: str) -> Path:
    root = get_settings().raw_dir.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(404, "The original file is not available on this computer.")
    return path


def _question(session: Session, question_id: int) -> m.Question:
    question = session.scalar(select(m.Question).where(m.Question.id == question_id).options(*load_options()))
    if question is None:
        raise HTTPException(404, "Question not found.")
    return question


@router.get("/questions/search")
def search(
    q: str = Query(min_length=3, max_length=1000), class_level: int = Query(ge=9, le=10), subject: str = "chemistry",
    chapter: int | None = None, include_model: bool = True,
    session: Session = Depends(get_session), library: Library = Depends(get_library),
) -> dict:
    return search_questions(session, library, q, class_level, subject, chapter, include_model)


@router.get("/questions")
def browse(
    class_level: int | None = Query(None, ge=9, le=10), subject: str = "chemistry",
    ids: list[int] = Query(default_factory=list, max_length=500), paper_id: int | None = None,
    keys: list[str] = Query(default_factory=list, max_length=500),
    session: Session = Depends(get_session),
) -> list[dict]:
    """Questions of one paper, or specific questions (used for saved lists)."""
    curriculum = current_curriculum(session)
    if ids or keys:
        query = select(m.Question).where(m.Question.id.in_(ids) | m.Question.key.in_(keys)).options(*load_options())
    elif paper_id is not None and class_level is not None:
        query = base_query(class_level, subject).where(
            m.Question.past_paper_id == paper_id, m.Question.review_status != "rejected")
    else:
        raise HTTPException(400, "Give question ids, or a class and paper.")
    rows = session.scalars(query.order_by(m.Question.id)).unique()
    return [public_question(q, curriculum.id) for q in rows]


@router.get("/questions/{question_id}/related")
def related(question_id: int, session: Session = Depends(get_session), library: Library = Depends(get_library)) -> dict:
    question = _question(session, question_id)
    return {"question": public_question(question, current_curriculum(session).id), **related_to(session, library, question)}


@router.get("/papers")
def papers(class_level: int = Query(ge=9, le=10), subject: str = "chemistry", session: Session = Depends(get_session)) -> list[dict]:
    rows = session.scalars(
        select(m.PastPaper).join(m.SchoolClass, m.PastPaper.class_id == m.SchoolClass.id)
        .join(m.Subject, m.PastPaper.subject_id == m.Subject.id)
        .where(m.SchoolClass.level == class_level, m.Subject.code == subject)
        .options(joinedload(m.PastPaper.source)).order_by(m.PastPaper.year.desc(), m.PastPaper.exam_type)
    ).all()
    result = []
    for paper in rows:
        documents = session.scalars(select(m.SourceDocument).where(m.SourceDocument.id.in_(paper.document_ids))).all()
        result.append({
            "id": paper.id, "year": paper.year, "exam_type": paper.exam_type, "session": paper.session, "board": paper.board,
            "paper_code": paper.paper_code, "note": paper.note,
            "documents": [_document_view(d) for d in sorted(documents, key=lambda d: d.id)],
        })
    return result


def _document_view(document: m.SourceDocument) -> dict:
    return {
        "id": document.id, "kind": document.kind, "title": document.title, "year": document.year,
        "exam_type": document.exam_type, "publisher": document.publisher, "source_url": document.source_url,
        "provenance": document.provenance, "license_note": document.license_note, "class_level": document.class_level,
        "edition": document.edition, "available": (get_settings().raw_dir / document.file_path).is_file(),
        "format": Path(document.file_path).suffix.lstrip(".").lower(),
    }


@router.get("/documents")
def documents(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.scalars(select(m.SourceDocument).order_by(m.SourceDocument.class_level, m.SourceDocument.year, m.SourceDocument.id))
    return [_document_view(d) for d in rows]


def _document(session: Session, document_id: int) -> m.SourceDocument:
    document = session.get(m.SourceDocument, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


def _file_response(path: Path) -> FileResponse:
    media = MEDIA_TYPES.get(path.suffix.lower())
    if media is None:
        raise HTTPException(415, "This file type cannot be displayed.")
    return FileResponse(path, media_type=media, filename=path.name, content_disposition_type="inline",
                        headers={"X-Content-Type-Options": "nosniff"})


def _page_image(path: Path, index: int) -> Response:
    """One PDF page rendered as a picture, so it can be shown inside the app."""
    with pymupdf.open(path) as pdf:
        if not 0 <= index < pdf.page_count:
            raise HTTPException(404, "That page does not exist in this file.")
        image = pdf[index].get_pixmap(dpi=110).tobytes("jpeg", jpg_quality=80)
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/documents/{document_id}")
def document_preview(document_id: int, session: Session = Depends(get_session)) -> dict:
    """Details needed to preview a document: its title and number of pages."""
    document = _document(session, document_id)
    path = _source_path(document.file_path)
    pages = 1
    if path.suffix.lower() == ".pdf":
        with pymupdf.open(path) as pdf:
            pages = pdf.page_count
    return {**_document_view(document), "pages": pages}


@router.get("/documents/{document_id}/pages/{page}/image")
def document_page(document_id: int, page: int, session: Session = Depends(get_session)) -> Response:
    path = _source_path(_document(session, document_id).file_path)
    if path.suffix.lower() == ".pdf":
        return _page_image(path, page - 1)
    if page != 1:
        raise HTTPException(404, "That page does not exist in this file.")
    return _file_response(path)


@router.get("/documents/{document_id}/file")
def document_file(document_id: int, session: Session = Depends(get_session)) -> FileResponse:
    return _file_response(_source_path(_document(session, document_id).file_path))


@router.get("/textbooks/{textbook_id}/pages/{page}/image")
def textbook_page(textbook_id: int, page: int, session: Session = Depends(get_session)) -> Response:
    """The scanned page behind a citation, so the student can check the printed text."""
    textbook = session.get(m.Textbook, textbook_id)
    if textbook is None:
        raise HTTPException(404, "Textbook not found.")
    # Looked up rather than calculated: some scans skip pages.
    pdf_page = session.scalar(select(m.TextbookPage.pdf_page).where(
        m.TextbookPage.textbook_id == textbook.id, m.TextbookPage.printed_page == page).limit(1))
    if pdf_page is None:
        raise HTTPException(404, "That page is not in this scan of the book.")
    return _page_image(_source_path(textbook.source.file_path), pdf_page - 1)


@router.get("/analytics")
def trends(
    class_level: int = Query(ge=9, le=10), subject: str = "chemistry", include_model: bool = False,
    session: Session = Depends(get_session), library: Library = Depends(get_library),
) -> dict:
    return analytics(session, library, class_level, subject, include_model)
