"""Import a textbook PDF: extract or OCR pages, structure chapters, store chunks."""
import logging
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as m
from app.ingestion.cleaning import clean_page
from app.ingestion.common import lookup, upsert, upsert_source
from app.ingestion.pdf import PageText, extract_document, file_sha256
from app.ingestion.structure import structure_chapter

log = logging.getLogger(__name__)


def validate_manifest(book: dict) -> None:
    required = {"key", "class", "subject", "curriculum", "title", "file", "page_offset", "chapters"}
    if missing := required - book.keys():
        raise ValueError(f"Textbook entry is missing: {', '.join(sorted(missing))}")
    previous = 0
    for chapter in book["chapters"]:
        if not previous < chapter["start"] <= chapter["end"]:
            raise ValueError(f"Chapter {chapter['number']} of {book['key']} has an invalid page range.")
        previous = chapter["end"]


def validate_textbook_set(books: list[dict]) -> None:
    """Editions must not share a file, and only one edition of a book may be active.

    Two active editions of the same class and subject would both be searched, so an answer could
    quote one and cite the other.
    """
    files: dict[str, str] = {}
    active: dict[tuple, str] = {}
    for book in books:
        if (other := files.setdefault(book["file"], book["key"])) != book["key"]:
            raise ValueError(f"{book['key']} and {other} use the same file {book['file']}; give each edition its own file.")
        if book.get("is_active", True):
            scope = (book["class"], book["subject"], book["curriculum"])
            if (other := active.setdefault(scope, book["key"])) != book["key"]:
                raise ValueError(
                    f"{book['key']} and {other} are both active for class {scope[0]} {scope[1]}. "
                    'Set "is_active": false on the older edition in catalog.json.'
                )


def printed_page(book: dict, pdf_page: int) -> int:
    """Printed page number of a PDF page.

    ``offset_changes`` handles scans with missing or extra pages: from the given PDF page
    onwards a different offset applies.
    """
    offset = book["page_offset"]
    for change in sorted(book.get("offset_changes", []), key=lambda c: c["from_pdf"]):
        if pdf_page >= change["from_pdf"]:
            offset = change["offset"]
    return pdf_page - offset


def apply_transcriptions(book: dict, pages: list[PageText], raw_dir: Path) -> list[PageText]:
    """Typed text replaces OCR for pages that have a transcription file.

    A missing file leaves the page as read, so the catalogue also works with another scan.
    """
    result = list(pages)
    for item in book.get("transcriptions", []):
        path = raw_dir / item["file"]
        if not path.exists():
            continue
        if not 1 <= item["pdf_page"] <= len(result):
            raise ValueError(f"{book['key']}: there is no PDF page {item['pdf_page']} to transcribe.")
        result[item["pdf_page"] - 1] = PageText(item["pdf_page"], path.read_text(encoding="utf-8"), "transcribed")
    return result


def store_textbook(session: Session, book: dict, pages: list[PageText], sha256: str | None) -> m.Textbook:
    """Replace the content of the textbook identified by ``book['key']``.

    The textbook row itself is kept, so questions linked to it (and any human review of
    them) survive a re-import.
    """
    validate_manifest(book)
    school_class = lookup(session, m.SchoolClass, level=book["class"])
    subject = lookup(session, m.Subject, code=book["subject"])
    curriculum = lookup(session, m.CurriculumVersion, code=book["curriculum"])
    earlier = session.scalar(select(m.SourceDocument).where(m.SourceDocument.key == book["file"]))
    if earlier and earlier.sha256 and sha256 and earlier.sha256 != sha256:
        log.warning("%s: the file changed (SHA-256 %s... was %s...). Its pages and passages are replaced.",
                    book["key"], sha256[:12], earlier.sha256[:12])
    source = upsert_source(
        session,
        key=book["file"], kind="textbook", title=book["title"], class_level=book["class"], subject_code=book["subject"],
        edition=book.get("academic_year"), publisher=book.get("publisher"), source_url=book.get("source_url"),
        file_path=book["file"], sha256=sha256, provenance=book.get("provenance", "user_supplied"),
        license_note=book.get("license_note", ""),
    )
    textbook = upsert(
        session, m.Textbook, {"key": book["key"]},
        {"source_document_id": source.id, "curriculum_version_id": curriculum.id, "class_id": school_class.id,
         "subject_id": subject.id, "title": book["title"], "academic_year": book.get("academic_year"),
         "noc_reference": book.get("noc"), "page_offset": book["page_offset"],
         "is_active": book.get("is_active", True)},
    )
    # Chunks first, then sections and chapters (database cascades cover the remainder).
    for model in (m.TextbookChunk, m.TextbookPage, m.TextbookChapter):
        session.execute(delete(model).where(model.textbook_id == textbook.id))
    session.expire_all()

    by_printed: dict[int, list[str]] = {}
    for page in pages:
        printed = printed_page(book, page.pdf_page)
        session.add(
            m.TextbookPage(
                textbook_id=textbook.id, pdf_page=page.pdf_page, printed_page=printed, text=page.text,
                extraction=page.extraction, confidence=page.confidence,
            )
        )
        by_printed[printed] = clean_page(page.text)

    titles = {
        c.number: c.title
        for c in session.scalars(
            select(m.CurriculumChapter).where(
                m.CurriculumChapter.curriculum_version_id == curriculum.id,
                m.CurriculumChapter.class_id == school_class.id,
                m.CurriculumChapter.subject_id == subject.id,
            )
        )
    }
    for entry in book["chapters"]:
        title = entry.get("title") or titles.get(entry["number"]) or f"Chapter {entry['number']}"
        chapter = m.TextbookChapter(
            textbook_id=textbook.id, number=entry["number"], title=title,
            start_page=entry["start"], end_page=entry["end"],
        )
        session.add(chapter)
        session.flush()
        content = [(p, by_printed[p]) for p in range(entry["start"], entry["end"] + 1) if p in by_printed]
        structure = structure_chapter(entry["number"], title, content)
        sections = []
        for position, section in enumerate(structure.sections):
            row = m.TextbookSection(
                chapter_id=chapter.id, number=section.number, title=section.title[:300],
                start_page=section.start_page, position=position,
            )
            session.add(row)
            sections.append(row)
        session.flush()
        for position, chunk in enumerate(structure.chunks):
            session.add(
                m.TextbookChunk(
                    textbook_id=textbook.id, chapter_id=chapter.id, section_id=sections[chunk.section_index].id,
                    position=position, kind=chunk.kind, text=chunk.text,
                    page_start=chunk.page_start, page_end=chunk.page_end,
                )
            )
    session.flush()
    return textbook


def import_textbook(session: Session, book: dict, workers: int = 3) -> m.Textbook:
    settings = get_settings()
    path: Path = settings.raw_dir / book["file"]
    if not path.exists():
        raise FileNotFoundError(f"Textbook file not found: {path}. Place the PDF there and run the import again.")
    pages = extract_document(path, settings.processed_dir / "ocr" / book["key"], settings.ocr_engine, workers)
    pages = apply_transcriptions(book, pages, settings.raw_dir)
    textbook = store_textbook(session, book, pages, file_sha256(path))
    log.info("Imported %s (%d pages)", book["key"], len(pages))
    return textbook
