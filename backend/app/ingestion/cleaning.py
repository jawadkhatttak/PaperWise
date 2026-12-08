"""Clean extracted page text without destroying formulas, units or numbering."""
import re
import unicodedata

from app.services.text import fix_ocr_confusions

# Watermarks, stamps and running headers that are not part of the textbook content.
_NOISE = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"a?waz\s*[eé]?\s*inqi?lab(\.com)?",
        r"inqilab\.com",
        r"scanned\s+with\s+camscanner",
        r"not\s*for\s*sale",
        r"^\s*che\w*stry\W*(grade|class)?\W*(ix|x|1x|lx|jx|tx)\b\W*\d{0,3}\W*$",
        r"^\s*unit\s*[-–:]?\s*\d{1,2}\s+.{0,60}$",
        r"free\s+from\s+government",
    )
]
_SUPERSCRIPT_UNITS = str.maketrans({"³": "3", "²": "2"})


def normalise(text: str) -> str:
    """Unicode normalisation that keeps sub/superscript digits readable (H₂O -> H2O)."""
    return unicodedata.normalize("NFKC", text.translate(_SUPERSCRIPT_UNITS)).replace("­", "")


def clean_line(line: str) -> str:
    line = normalise(line).strip()
    for pattern in _NOISE:
        line = pattern.sub("", line)
    line = fix_ocr_confusions(line)
    # Drop lines that are only a page number or stray punctuation.
    if re.fullmatch(r"[\d\W_]{0,4}", line):
        return ""
    return line


def clean_page(text: str) -> list[str]:
    return [cleaned for raw in text.splitlines() if (cleaned := clean_line(raw))]


def join_lines(lines: list[str]) -> str:
    """Join wrapped lines into running text, repairing words hyphenated across lines."""
    text = ""
    for line in lines:
        if text.endswith("-") and len(text) > 1 and text[-2].isalpha() and line[:1].islower():
            text = text[:-1] + line
        else:
            text = f"{text} {line}" if text else line
    return text
