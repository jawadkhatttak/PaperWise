"""Split a textbook chapter into sections and retrieval chunks, tracking printed pages."""
import re
from dataclasses import dataclass, field

from app.ingestion.cleaning import join_lines

TARGET_WORDS = 170
MAX_WORDS = 230  # keeps a chunk inside the embedding model's 512-token limit
OVERLAP_WORDS = 30

_HEADING = re.compile(r"^(\d{1,2})\s?\.\s?(\d{1,2})(?:\s?\.\s?(\d{1,2}))?\s?[.:]?\s+([A-Z(][^=]{2,90})$")
_EXERCISE = re.compile(
    r"^\W*(review\s*)?(exercises?|multiple\s*choice\s*questions?|encircle\s+the\s+correct.*|"
    r"choose\s+the\s+correct\s+answer.*)\W*$",
    re.IGNORECASE,
)
_SUMMARY = re.compile(r"^\W*(key\s*points?|summary(\s+of\s+.*)?|summary\s*and\s*key\s*terms)\W*$", re.IGNORECASE)


@dataclass
class Section:
    number: str | None
    title: str
    start_page: int


@dataclass
class Chunk:
    section_index: int
    kind: str  # body | summary | exercise
    text: str
    page_start: int
    page_end: int


@dataclass
class ChapterStructure:
    sections: list[Section] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)


def match_heading(line: str, chapter: int) -> tuple[str, str] | None:
    match = _HEADING.match(line)
    if not match or int(match.group(1)) != chapter:
        return None
    title = match.group(4).strip(" .:-")
    # A sentence that merely starts with a number is not a heading.
    if len(title.split()) > 12 or title.endswith((",", ";")):
        return None
    number = ".".join(part for part in match.groups()[:3] if part)
    return number, title


def structure_chapter(number: int, title: str, pages: list[tuple[int, list[str]]]) -> ChapterStructure:
    """``pages`` is a list of (printed page number, cleaned lines) in reading order."""
    result = ChapterStructure([Section(None, title, pages[0][0] if pages else 1)])
    if not pages:
        return result
    first, last = pages[0][0], pages[-1][0]
    kind = "body"
    buffer: list[tuple[int, str]] = []
    carried = 0  # words in the buffer that already belong to the previous chunk

    def words() -> int:
        return sum(len(line.split()) for _, line in buffer)

    def flush(keep_overlap: bool) -> None:
        nonlocal buffer, carried
        if buffer and words() > carried:
            result.chunks.append(
                Chunk(len(result.sections) - 1, kind, join_lines([l for _, l in buffer]), buffer[0][0], buffer[-1][0])
            )
        tail: list[tuple[int, str]] = []
        if keep_overlap:
            for page, line in reversed(buffer):
                if sum(len(l.split()) for _, l in tail) + len(line.split()) > OVERLAP_WORDS:
                    break
                tail.insert(0, (page, line))
        buffer = tail
        carried = words()

    for page, lines in pages:
        for line in lines:
            # Exercises and summaries sit near the end of a chapter.
            late = page >= first + (last - first) * 0.6
            if late and kind != "exercise" and _EXERCISE.match(line):
                flush(False)
                kind = "exercise"
                result.sections.append(Section(None, "Exercise", page))
                continue
            if late and kind == "body" and _SUMMARY.match(line):
                flush(False)
                kind = "summary"
                result.sections.append(Section(None, "Summary", page))
                continue
            heading = match_heading(line, number) if kind == "body" else None
            if heading:
                flush(False)
                result.sections.append(Section(heading[0], heading[1], page))
                # Keep the heading inside the chunk so it is searchable.
                buffer.append((page, f"{heading[0]} {heading[1]}."))
                continue
            buffer.append((page, line))
            count = words()
            if count >= MAX_WORDS or (count >= TARGET_WORDS and line.rstrip().endswith((".", "?", ":"))):
                flush(True)
    flush(False)
    return result
