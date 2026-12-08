"""Parse the IX-X curriculum PDFs into topics and student learning outcomes.

The Chemistry and Physics documents are laid out differently, so each has its own reader.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

_CHAPTER = re.compile(r"^Chapter\s*(\d{1,2})\b\s*:?\s*(.*)$", re.IGNORECASE)
_TOPIC = re.compile(r"^(\d{1,2}\.\d{1,2}(?:\.\d{1,2})?)\.?\s+(.+)$")
_LEVEL = re.compile(r"\(\s*([A-Za-z]+(?:ing|dge|ion))\s*\)\W*$")
_CATEGORY = re.compile(r"^(UNDERSTANDING|SKILLS|SOCIETY,? ?TECHNOLOGY.*SCIENCE)\s*:?$", re.IGNORECASE)
_BULLET = re.compile(r"^[-•▪●◦‣∙·*]\s*")
_FOOTER = re.compile(r"National Curriculum for Chemistry IX-X", re.IGNORECASE)


@dataclass
class ParsedOutcome:
    category: str
    text: str
    level: str | None


@dataclass
class ParsedChapter:
    topics: list[tuple[str, str]] = field(default_factory=list)  # (code, title)
    outcomes: list[ParsedOutcome] = field(default_factory=list)


def parse_curriculum_text(text: str) -> dict[int, ParsedChapter]:
    chapters: dict[int, ParsedChapter] = {}
    mode: str | None = None
    current: int | None = None
    category = ""
    bullet: list[str] = []
    open_topic = False

    def finish_bullet() -> None:
        nonlocal bullet
        if bullet and current and category:
            joined = " ".join(bullet).strip()
            level = _LEVEL.search(joined)
            body = joined[: level.start()].strip() if level else joined
            # Bullet glyphs come from a private-use symbol font.
            body = re.sub(r"^[\W_-]+", "", body)
            if len(body.split()) >= 3:
                chapters[current].outcomes.append(
                    ParsedOutcome(category, body.rstrip(". ") + ".", level.group(1).title() if level else None)
                )
        bullet = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or _FOOTER.search(line):
            continue
        upper = " ".join(line.upper().split())
        if upper == "GRADES IX-X CONTENTS":
            mode, current = "contents", None
            continue
        if upper == "GRADES IX-X LEARNING OUTCOMES":
            mode, current = "outcomes", None
            continue
        if mode == "outcomes" and ("PRACTICALS" in upper and upper == line.upper() and len(upper) < 60):
            finish_bullet()
            break
        if mode is None:
            continue
        chapter = _CHAPTER.match(line)
        if chapter and 1 <= int(chapter.group(1)) <= 16:
            finish_bullet()
            current, category, open_topic = int(chapter.group(1)), "", False
            chapters.setdefault(current, ParsedChapter())
            continue
        if current is None:
            continue
        if mode == "contents":
            topic = _TOPIC.match(line)
            if topic and int(topic.group(1).split(".")[0]) == current:
                chapters[current].topics.append((topic.group(1), " ".join(topic.group(2).split())))
                open_topic = True
            elif open_topic and chapters[current].topics and chapters[current].topics[-1][1].endswith(("and", ",", "Gram")):
                code, title = chapters[current].topics[-1]
                chapters[current].topics[-1] = (code, f"{title} {line}")
            continue
        heading = _CATEGORY.match(line)
        if heading:
            finish_bullet()
            name = heading.group(1).upper()
            category = "Society, Technology and Science" if name.startswith("SOCIETY") else name.title()
            continue
        if not category or upper.startswith("STUDENTS WILL BE ABLE"):
            continue
        if _BULLET.match(line):
            finish_bullet()
            bullet = [_BULLET.sub("", line)] if _BULLET.sub("", line) else []
            continue
        bullet.append(line)
        if _LEVEL.search(line):
            finish_bullet()
    finish_bullet()
    for chapter in chapters.values():
        seen: set[str] = set()
        chapter.topics = [t for t in chapter.topics if not (t[0] in seen or seen.add(t[0]))]
    return chapters


_UNIT = re.compile(r"^unit\s*[#\u2013\u2014-]\s*(\d{1,2})\b", re.IGNORECASE)
_PHYSICS_FOOTER = re.compile(r"National Curriculum for Physics IX-X", re.IGNORECASE)


def parse_physics_text(text: str) -> dict[int, ParsedChapter]:
    """Learning outcomes per unit. This document does not number its topics."""
    chapters: dict[int, ParsedChapter] = {}
    current: int | None = None
    category = ""
    bullet: list[str] = []

    def finish_bullet() -> None:
        nonlocal bullet
        if bullet and current and category:
            body = " ".join(" ".join(bullet).split()).strip()
            if len(body.split()) >= 3:
                chapters[current].outcomes.append(ParsedOutcome(category, body.rstrip(".; ") + ".", None))
        bullet = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or _PHYSICS_FOOTER.search(line):
            continue
        if line.upper().startswith("LIST OF PRACTICAL") and current:
            break
        unit = _UNIT.match(line)
        if unit:
            finish_bullet()
            current, category = int(unit.group(1)), ""
            chapters.setdefault(current, ParsedChapter())
            continue
        # Headings carry a decorative symbol in front of them.
        heading = re.sub(r"^[^A-Za-z\u2022]+", "", line).lower() if not line[0].isdigit() else ""
        if re.match(r"section\s*\d", heading):
            finish_bullet()
            current = None
        elif current is None:
            continue
        elif re.match(r"understanding\b\W*$", heading):
            finish_bullet()
            category = "Understanding"
        elif heading.startswith("investigation skills"):
            finish_bullet()
            category = "Skills"
        elif heading.startswith("science, technology"):
            finish_bullet()
            category = "Society, Technology and Science"
        elif line.startswith("\u2022"):
            finish_bullet()
            bullet = [line.lstrip("\u2022 ")]
        elif bullet and not heading.startswith("the students will"):
            bullet.append(line)
    finish_bullet()
    return chapters


def parse_curriculum_pdf(path: Path, layout: str = "chemistry") -> dict[int, ParsedChapter]:
    parsers = {"chemistry": parse_curriculum_text, "physics": parse_physics_text}
    with pymupdf.open(path) as document:
        return parsers[layout]("\n".join(page.get_text(sort=True) for page in document))
