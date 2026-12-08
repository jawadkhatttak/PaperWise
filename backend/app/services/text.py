"""Tokenisation shared by keyword search, question matching and answer marking."""
import re

STOPWORDS = frozenset(
    """a an and any are as at be been by can could did do does for from give given had has have how in into is it
    its me more of on one or our please should some such than that the their them then there these they this those
    to was we were what when where which who whom why will with would you your also about write explain define
    describe discuss mention state briefly short note following between two three four five each example examples
    help proper""".split()
)

# Instruction words say how to answer, not what is being tested.
INSTRUCTION_WORDS = frozenset(
    "differentiate distinguish compare calculate find draw list identify classify interpret elaborate sketch "
    "answer support reason different brief".split()
)

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")
_FORMULA = re.compile(r"\b(?:[A-Z][a-z]?\d*|\((?:[A-Z][a-z]?\d*)+\)\d*){2,}\b|\b[A-Z][a-z]?\d+\b")


def normalise_formulas(text: str) -> str:
    return text.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉⁺⁻²³", "0123456789+-23"))


def fix_ocr_confusions(line: str) -> str:
    """Repair the usual OCR mistakes in chemistry text without touching ordinary words."""
    # Letter O read inside a number: 0.12Omol, 150OK.
    line = re.sub(r"(?<=\d)[Oo](?=\d|\s?mol|\s?K\b|\s?dm|\s?cm)", "0", line)
    line = re.sub(r"(?<=\d\.)[Oo](?=\d)", "0", line)
    # Capital I read for the l of Cl and Al: HCI, NaCI2, AICl3.
    line = re.sub(r"(?<=[A-Za-z0-9)])CI(?![A-Za-z])", "Cl", line)
    line = re.sub(r"\bAI(?=C[lI]|[23(])", "Al", line)
    line = re.sub(r"(?<=Al)CI(?![a-z])", "Cl", line)
    return re.sub(r"[ \t]{2,}", " ", line).strip()


IRREGULAR_PLURALS = {"radii": "radius", "nuclei": "nucleus", "formulae": "formula", "spectra": "spectrum"}
# Spellings that differ between questions and the textbooks (the Class 9 book prints "Daniel cell").
SPELLING_VARIANTS = {"daniell": "daniel"}


def stem(token: str) -> str:
    """Very light suffix stripping: plurals and common verb endings."""
    if token in IRREGULAR_PLURALS:
        return IRREGULAR_PLURALS[token]
    if token in SPELLING_VARIANTS:
        return SPELLING_VARIANTS[token]
    for suffix, minimum, replacement in (("ies", 5, "y"), ("sses", 6, "ss"), ("ing", 6, ""), ("ed", 5, ""), ("s", 4, "")):
        if len(token) >= minimum and token.endswith(suffix) and not (suffix == "s" and token.endswith(("ss", "us", "is"))):
            return token[: -len(suffix)] + replacement
    return token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in (m.group(0).lower() for m in _TOKEN.finditer(normalise_formulas(text))) if t not in STOPWORDS]


def content_set(text: str) -> set[str]:
    return set(tokens(text))


def core_words(text: str) -> set[str]:
    """The words that name what a question is about."""
    words = content_set(text)
    return words - INSTRUCTION_WORDS or words


def entities(text: str) -> set[str]:
    """Numbers and chemical formulas: two questions that differ in these are not the same question."""
    clean = normalise_formulas(text)
    formulas = {m.group(0) for m in _FORMULA.finditer(clean)}
    return formulas | {m.group(0).rstrip("0").rstrip(".") if "." in m.group(0) else m.group(0) for m in _NUMBER.finditer(clean)}


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9(])|\n+", text.strip())
    return [p.strip(" -*•") for p in parts if len(p.strip(" -*•")) > 1]
