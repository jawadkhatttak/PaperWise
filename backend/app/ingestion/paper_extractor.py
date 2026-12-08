"""Turn a new past paper (PDF or photos) into a draft for a person to check.

The draft uses the same format as data/curated/papers/*.json but is written to the
``drafts`` folder, which the importer ignores. Nothing reaches students until someone
has compared it with the original and moved the file up one folder.
"""
import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path

from PIL import Image

from app.core.config import get_settings
from app.ingestion.pdf import extract_document
from app.services import ocr
from app.services.text import fix_ocr_confusions

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}

_SECTION = re.compile(r"\bSECTION\s*[-–—:�]?\s*([ABC])\b", re.IGNORECASE)
_NUMBERED = re.compile(r"^\s*(?:Q\.?\s*)?(\d{1,2}|[ivx]{1,5})\s*[.)]\s*(.*)$", re.IGNORECASE)
_LONG_START = re.compile(r"^\s*(?:Q\s*[-.]?\s*)?(\d{1,2}|[IVX]{1,5})\s*[.):]?\s*(?=\(?[ab]\)|i\.)(.*)$")
_PART = re.compile(r"^\s*(?:\(([ab])\)|\b(i{1,2})[.)])\s*(.*)$")
_MARKS = re.compile(r"\(\s*([1-7])\s*\)\s*$|\s([1-7])\s*$")
_OPTION = re.compile(r"(?:^|\s)\(?([A-D])[.)]\s*(?=\S)")
# A numbered line that only gives instructions ("1. Attempt any EIGHT ...") is not a question.
_INSTRUCTION = re.compile(r"^(attempt|answer)\s+any\b", re.IGNORECASE)
_NOISE = re.compile(r"^(note\b|time\b|marks\b|attempt\b|answer any\b|.*www\..*|\d{1,3}$)", re.IGNORECASE)


def parse_paper_text(text: str) -> dict:
    """Split paper text into MCQs, short questions and long-question parts."""
    result: dict = {"mcq": [], "short": [], "long": []}
    section = None
    blocks: list[tuple[str, str, str, list[str]]] = []  # section, number, part, lines
    long_number = ""
    for raw in text.splitlines():
        line = fix_ocr_confusions(raw.strip())
        if not line:
            continue
        if found := _SECTION.search(line):
            section = found.group(1).upper()
            continue
        if section is None or _NOISE.match(line):
            continue
        if section == "C":
            if start := _LONG_START.match(line):
                long_number, line = start.group(1), start.group(2).strip()
            if part := _PART.match(line):
                letter = part.group(1) or {"i": "a", "ii": "b"}[part.group(2).lower()]
                blocks.append(("C", long_number or "?", letter, [part.group(3)]))
            elif blocks and blocks[-1][0] == "C":
                blocks[-1][3].append(line)
            continue
        numbered = _NUMBERED.match(line)
        if numbered and _INSTRUCTION.match(numbered.group(2)):
            continue
        if numbered and not _OPTION.match(line):
            blocks.append((section, numbered.group(1), "", [numbered.group(2)]))
        elif blocks and blocks[-1][0] == section:
            blocks[-1][3].append(line)

    for section, number, part, lines in blocks:
        body = " ".join(l for l in lines if l).strip()
        if section == "A":
            matches = list(_OPTION.finditer(body))
            if [x.group(1) for x in matches] != ["A", "B", "C", "D"]:
                continue
            ends = [x.start() for x in matches[1:]] + [len(body)]
            options = [body[x.end():end].strip() for x, end in zip(matches, ends)]
            stem = body[: matches[0].start()].strip()
            if stem and all(options):
                result["mcq"].append({"number": number, "text": stem, "options": options})
        elif section == "B" and len(body) > 8:
            result["short"].append({"number": number, "text": body})
        elif section == "C" and len(body) > 8:
            marks = _MARKS.search(body)
            value = int(marks.group(1) or marks.group(2)) if marks else None
            result["long"].append({"number": number, "part": part, "marks": value,
                                   "text": body[: marks.start()].strip() if marks else body})
    return result


def read_files(paths: list[Path], engine_name: str) -> str:
    texts = []
    for path in paths:
        if path.suffix.lower() == ".pdf":
            cache = get_settings().processed_dir / "ocr" / f"paper-{path.stem}"
            texts += [p.text for p in extract_document(path, cache, engine_name, workers=2)]
        elif path.suffix.lower() in IMAGE_TYPES:
            with Image.open(path) as image:
                if image.width * image.height > ocr.MAX_PIXELS:
                    raise ValueError(f"{path.name} is too large.")
            result = ocr.read_photo(path.read_bytes(), engine_name)
            texts.append(result.text)
        else:
            raise ValueError(f"{path.name}: use PDF, JPEG, PNG or WebP files.")
    return "\n".join(texts)


def build_draft(
    parsed: dict, level: int, subject: str, year: int, exam_type: str, files: list[str], source_url: str,
    suggest_chapter: Callable[[str], int],
) -> dict:
    paper = {
        "year": year, "exam_type": exam_type,
        "note": "Draft read automatically. Check every question, chapter and mark against the original.",
        "scans": [{"file": f, "url": source_url} for f in files],
        # [number, chapter, text, options, answer, mark_on_scan]; answers are left empty.
        "mcq": [[q["number"], suggest_chapter(q["text"]), q["text"], q["options"], None, None] for q in parsed["mcq"]],
        "short": [[q["number"], suggest_chapter(q["text"]), 4, q["text"]] for q in parsed["short"]],
        "long": [[q["number"], q["part"], suggest_chapter(q["text"]), q["marks"], q["text"]] for q in parsed["long"]],
    }
    return {"_transcription": "Automatic draft, not yet checked.", "class": level, "subject": subject,
            "source_site": "user supplied", "papers": [paper]}


def extract_paper(
    paths: list[Path], level: int, subject: str, year: int, exam_type: str, source_url: str,
    suggest_chapter: Callable[[str], int],
) -> tuple[Path, dict]:
    settings = get_settings()
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"File not found: {', '.join(missing)}")
    parsed = parse_paper_text(read_files(paths, settings.ocr_engine))
    if not any(parsed.values()):
        raise ValueError("No questions could be read. The paper needs visible SECTION A/B/C headings.")
    stem = f"{subject}_{level}_{year}_{exam_type}"
    stored = []
    folder = settings.raw_dir / "past_papers"
    folder.mkdir(parents=True, exist_ok=True)
    for index, path in enumerate(paths, 1):
        target = folder / f"{stem}_{index}{path.suffix.lower()}"
        if path.resolve() != target.resolve():
            if target.exists():
                raise FileExistsError(f"{target} already exists. Remove it or use another year or exam type.")
            shutil.copyfile(path, target)
        stored.append(f"past_papers/{target.name}")
    draft = build_draft(parsed, level, subject, year, exam_type, stored, source_url, suggest_chapter)
    output = settings.curated_dir / "papers" / "drafts" / f"{stem}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
    return output, parsed

