"""Import subjects, classes, curriculum versions, SLOs and mock exam templates."""
import json
import logging
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as m
from app.ingestion.common import lookup, upsert, upsert_source
from app.ingestion.curriculum import parse_curriculum_pdf
from app.ingestion.pdf import file_sha256

log = logging.getLogger(__name__)


def load_catalog() -> dict:
    return json.loads((get_settings().curated_dir / "catalog.json").read_text(encoding="utf-8"))


def import_catalog(session: Session, catalog: dict | None = None) -> None:
    catalog = catalog or load_catalog()
    raw = get_settings().raw_dir
    for item in catalog["subjects"]:
        upsert(session, m.Subject, {"code": item["code"]}, {"name": item["name"], "is_active": item["is_active"]})
    for item in catalog["classes"]:
        upsert(session, m.SchoolClass, {"level": item["level"]}, {"name": item["name"]})
    for item in catalog["curriculum_versions"]:
        upsert(session, m.CurriculumVersion, {"code": item["code"]}, {k: v for k, v in item.items() if k != "code"})

    for syllabus in catalog.get("syllabi") or [catalog["syllabus"]]:
        _import_syllabus(session, raw, syllabus)
    session.flush()


def _import_syllabus(session: Session, raw: Path, syllabus: dict) -> None:
    """Chapters, topics and learning outcomes of one subject in one curriculum."""
    curriculum = lookup(session, m.CurriculumVersion, code=syllabus["curriculum"])
    subject = lookup(session, m.Subject, code=syllabus["subject"])
    chapters: dict[int, m.CurriculumChapter] = {}
    for item in syllabus["chapters"]:
        school_class = lookup(session, m.SchoolClass, level=item["class"])
        chapters[item["number"]] = upsert(
            session, m.CurriculumChapter,
            {"curriculum_version_id": curriculum.id, "class_id": school_class.id,
             "subject_id": subject.id, "number": item["number"]},
            {"title": item["title"], "weight_marks": item.get("weight")},
        )
        # Topics listed in the catalogue, for syllabus documents that do not number them.
        for position, (code, title) in enumerate(item.get("topics", [])):
            upsert(session, m.CurriculumTopic, {"chapter_id": chapters[item["number"]].id, "code": code},
                   {"title": title, "position": position})

    document = syllabus["document"]
    path = raw / document["file"]
    if not path.exists():
        log.warning("Curriculum document missing (%s): topics and SLOs were not imported.", path)
        return
    upsert_source(
        session, key=document["file"], kind="curriculum", title=document["title"], subject_code=subject.code,
        publisher=document.get("publisher"), source_url=document.get("url"), file_path=document["file"],
        sha256=file_sha256(path), provenance="official",
    )
    for number, parsed in parse_curriculum_pdf(path, syllabus.get("format", "chemistry")).items():
        chapter = chapters.get(number)
        if chapter is None:
            continue
        for position, (code, title) in enumerate(parsed.topics):
            upsert(session, m.CurriculumTopic, {"chapter_id": chapter.id, "code": code},
                   {"title": title[:300], "position": position})
        session.execute(delete(m.LearningOutcome).where(m.LearningOutcome.chapter_id == chapter.id))
        for position, outcome in enumerate(parsed.outcomes, 1):
            session.add(
                m.LearningOutcome(
                    chapter_id=chapter.id, code=f"{subject.code[0].upper()}{number}-{position:02d}",
                    category=outcome.category,
                    text=outcome.text, cognitive_level=outcome.level, position=position,
                )
            )


def import_extra_documents(session: Session, catalog: dict | None = None) -> None:
    catalog = catalog or load_catalog()
    raw = get_settings().raw_dir
    for doc in catalog.get("extra_documents", []):
        path = raw / doc["file"]
        if path.exists():
            upsert_source(
                session, key=doc["file"], kind=doc["kind"], title=doc["title"], class_level=doc.get("class"),
                subject_code=doc.get("subject", "chemistry"), year=doc.get("year"), source_url=doc.get("url"),
                file_path=doc["file"], sha256=file_sha256(path), provenance="official",
            )


def validate_template(template: dict) -> None:
    """The section marks must add up, so a typo cannot silently change the exam pattern."""
    total = 0
    for section in template["sections"]:
        total += section["attempt"] * section["marks_each"]
        if section["type"] == "long":
            if len(section["questions"]) != section["set"]:
                raise ValueError(f"{template['key']} section {section['code']}: wrong number of long questions.")
            for parts in section["questions"]:
                if sum(p["marks"] for p in parts) != section["marks_each"]:
                    raise ValueError(f"{template['key']} section {section['code']}: part marks do not add up.")
        elif sum(section["chapters"].values()) != section["set"]:
            raise ValueError(f"{template['key']} section {section['code']}: chapter distribution does not add up.")
    if total != template["total_marks"]:
        raise ValueError(f"{template['key']}: sections add up to {total}, not {template['total_marks']}.")


def import_templates(session: Session, templates: list[dict] | None = None) -> int:
    if templates is None:
        path = get_settings().curated_dir / "mock_templates.json"
        templates = json.loads(path.read_text(encoding="utf-8"))["templates"]
    for template in templates:
        validate_template(template)
        source = session.scalar(select(m.SourceDocument).where(m.SourceDocument.key == template.get("source_file")))
        upsert(
            session, m.MockExamTemplate, {"key": template["key"]},
            {
                "name": template["name"],
                "class_id": lookup(session, m.SchoolClass, level=template["class"]).id,
                "subject_id": lookup(session, m.Subject, code=template["subject"]).id,
                "curriculum_version_id": lookup(session, m.CurriculumVersion, code=template["curriculum"]).id,
                "source_document_id": source.id if source else None,
                "duration_minutes": sum(s.get("minutes", 0) for s in template["sections"]),
                "total_marks": template["total_marks"],
                # A template without its source document is never presented as verified.
                "verified": bool(template.get("verified")) and source is not None,
                "verification_note": template.get("verification_note", ""),
                "structure": {"sections": template["sections"]},
            },
        )
    return len(templates)
