"""Checks the shape of a curated paper file before anything is written to the database.

Questions are stored as positional rows to keep the files short, so a missing or swapped value is
easy to make and hard to see. The messages below name the paper, the section and the row.
"""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

LETTERS = ("A", "B", "C", "D")


def _row(row: Any, label: str, minimum: int) -> list:
    if not isinstance(row, list) or len(row) < minimum:
        raise ValueError(f"{label} row must be a list of at least {minimum} values: {row!r}"[:200])
    return row


def _is_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_mcq(row: list, answer_at: int) -> None:
    number, chapter, text, options, answer = row[0], row[1], row[2], row[3], row[answer_at]
    if not _is_number(number) or not _is_number(chapter):
        raise ValueError(f"MCQ {number!r}: number and chapter must be whole numbers.")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"MCQ {number}: the question text is empty.")
    if not (isinstance(options, list) and len(options) == 4 and all(isinstance(o, str) and o.strip() for o in options)):
        raise ValueError(f"MCQ {number}: it needs four non-empty options.")
    if answer is not None and answer not in LETTERS:
        raise ValueError(f"MCQ {number}: the answer must be A, B, C, D or null, not {answer!r}.")


class Scan(BaseModel):
    file: str = Field(min_length=1)
    url: str = Field(min_length=1)


class PastPaperEntry(BaseModel):
    model_config = ConfigDict(extra="allow")
    year: int = Field(ge=1990, le=2100, strict=True)
    exam_type: str = Field(min_length=1)
    session: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    curriculum: str | None = None
    scans: list[Scan] = Field(min_length=1)
    mcq: list[list] = []
    short: list[list] = []
    long: list[list] = []

    @field_validator("mcq")
    @classmethod
    def _mcq(cls, rows):
        for row in rows:
            _check_mcq(_row(row, "MCQ", 6), 4)
            if row[5] is not None and row[5] not in LETTERS:
                raise ValueError(f"MCQ {row[0]}: the marked option must be A, B, C, D or null.")
        return rows

    @field_validator("short")
    @classmethod
    def _short(cls, rows):
        for row in rows:
            number, chapter, marks, text = _row(row, "Short question", 4)[:4]
            if not (isinstance(number, str) and _is_number(chapter) and (marks is None or _is_number(marks))
                    and isinstance(text, str) and text.strip()):
                raise ValueError(f"Short question {number!r}: expected [number as text, chapter, marks, text].")
        return rows

    @field_validator("long")
    @classmethod
    def _long(cls, rows):
        for row in rows:
            number, part, chapter, marks, text = _row(row, "Long question", 5)[:5]
            if not (isinstance(number, str) and isinstance(part, str) and _is_number(chapter)
                    and (marks is None or _is_number(marks)) and isinstance(text, str) and text.strip()):
                raise ValueError(f"Long question {number!r}: expected [number, part, chapter, marks, text].")
        return rows


class PastFile(BaseModel):
    model_config = ConfigDict(extra="allow")
    class_level: int = Field(alias="class", ge=1, le=12)
    subject: str = Field(min_length=1)
    papers: list[PastPaperEntry] = Field(min_length=1)


class ModelPaper(BaseModel):
    model_config = ConfigDict(extra="allow")
    year: int = Field(ge=1990, le=2100, strict=True)
    label: str
    paper_pdf: str
    paper_url: str
    scheme_pdf: str
    scheme_url: str
    curriculum: str | None = None


class ModelFile(BaseModel):
    model_config = ConfigDict(extra="allow")
    class_level: int = Field(alias="class", ge=1, le=12)
    subject: str = Field(min_length=1)
    paper: ModelPaper
    mcq: list[list] = []
    written: list[dict] = []

    @field_validator("mcq")
    @classmethod
    def _mcq(cls, rows):
        for row in rows:
            _check_mcq(_row(row, "MCQ", 5), 4)
        return rows

    @field_validator("written")
    @classmethod
    def _written(cls, items):
        for item in items:
            label = f"Written {item.get('section')}-{item.get('q')}-{item.get('part')}"
            if item.get("section") not in ("B", "C"):
                raise ValueError(f"{label}: section must be B or C.")
            if not (_is_number(item.get("chapter")) and _is_number(item.get("marks")) and str(item.get("text", "")).strip()):
                raise ValueError(f"{label}: chapter, marks and text are required.")
            if not item.get("rubric"):
                raise ValueError(f"{label}: a marking scheme (rubric) is required.")
        return items


def check_paper_file(data: dict, name: str = "paper file") -> None:
    """Raise PaperValidationError (imported lazily to avoid a cycle) with a readable list of problems."""
    from app.ingestion.papers import PaperValidationError

    model = ModelFile if "paper" in data else PastFile
    try:
        model.model_validate(data)
    except ValidationError as error:
        problems = [
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg'].removeprefix('Value error, ')}" for e in error.errors()
        ]
        raise PaperValidationError(f"{name} is not valid:\n  " + "\n  ".join(problems[:10])) from error
