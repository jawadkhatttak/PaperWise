"""Citations are built only from stored textbook records, never from model output."""
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import models as m


def chunk_citations(session: Session, chunk_ids: list[int], prefix: str = "S") -> list[dict]:
    if not chunk_ids:
        return []
    rows = session.scalars(
        select(m.TextbookChunk)
        .where(m.TextbookChunk.id.in_(chunk_ids))
        .options(
            joinedload(m.TextbookChunk.textbook).joinedload(m.Textbook.school_class),
            joinedload(m.TextbookChunk.textbook).joinedload(m.Textbook.subject),
            joinedload(m.TextbookChunk.textbook).joinedload(m.Textbook.source),
            joinedload(m.TextbookChunk.chapter),
            joinedload(m.TextbookChunk.section),
        )
    ).unique()
    by_id = {c.id: c for c in rows}
    citations = []
    for number, chunk_id in enumerate(chunk_ids, 1):
        chunk = by_id.get(chunk_id)
        if chunk is None:
            continue
        book, section = chunk.textbook, chunk.section
        section_label = None
        if section and section.title != chunk.chapter.title:
            section_label = f"{section.number} {section.title}" if section.number else section.title
        citations.append(
            {
                "ref": f"{prefix}{number}",
                "chunk_id": chunk.id,
                "textbook_id": book.id,
                "book_title": book.title,
                "academic_year": book.academic_year,
                "class_level": book.school_class.level,
                "subject": book.subject.name,
                "chapter_number": chunk.chapter.number,
                "chapter_title": chunk.chapter.title,
                "section": section_label,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "excerpt": chunk.text,
                "provenance": book.source.provenance,
            }
        )
    return citations
