"""PDF extraction, scanned-page detection, cleaning, chunking and exercise parsing."""
import pymupdf
import pytest

from app.ingestion.cleaning import clean_line, join_lines
from app.ingestion.curriculum import parse_curriculum_text
from app.ingestion.paper_extractor import build_draft, parse_paper_text
from app.ingestion.exercises import item_number, parse_exercises, parse_mcq, split_printed_answer
from app.ingestion.pdf import extract_document, extract_page, is_scanned
from app.ingestion.structure import MAX_WORDS, match_heading, structure_chapter

SENTENCE = "Molarity is the number of moles of solute dissolved in one litre of solution."


def make_pdf(path):
    """Page 1 has real text; page 2 is a picture of text, like a scan."""
    document = pymupdf.open()
    for _ in range(2):
        document.new_page(width=600, height=300)
    document[0].insert_text((40, 80), SENTENCE, fontsize=13)
    document[0].insert_text((40, 110), "The formula of water is H2O and of sulphuric acid is H2SO4.", fontsize=13)
    scan = pymupdf.open()
    page = scan.new_page(width=600, height=300)
    page.insert_text((40, 90), "Diffusion is the mixing of particles.", fontsize=22)
    page.insert_text((40, 150), "Ink spreads in water.", fontsize=22)
    document[1].insert_image(document[1].rect, pixmap=page.get_pixmap(dpi=150))
    document.save(path)


def test_detects_scanned_pages_and_extracts_text(tmp_path):
    make_pdf(tmp_path / "book.pdf")
    with pymupdf.open(tmp_path / "book.pdf") as document:
        assert not is_scanned(document[0])
        assert is_scanned(document[1])
        page = extract_page(document, 0, None)
        assert page.extraction == "text_layer" and "H2SO4" in page.text and page.pdf_page == 1
        with pytest.raises(RuntimeError):
            extract_page(document, 1, None)


@pytest.mark.models
def test_ocr_fallback_reads_scanned_page_and_caches(tmp_path):
    make_pdf(tmp_path / "book.pdf")
    pages = extract_document(tmp_path / "book.pdf", tmp_path / "cache", workers=1)
    assert pages[1].extraction == "rapidocr"
    assert "diffusion is the mixing of particles" in pages[1].text.lower()  # spaces between words survive
    assert pages[1].confidence > 0.8
    stamp = (tmp_path / "cache" / "page_0002.json").stat().st_mtime_ns
    extract_document(tmp_path / "book.pdf", tmp_path / "cache", workers=1)
    assert (tmp_path / "cache" / "page_0002.json").stat().st_mtime_ns == stamp


def test_cleaning_removes_noise_but_keeps_chemistry():
    for noise in ("awaz e inqilab.com", "NOT FOR SALE", "NOTFORSALE", "Chemistry Grade IX 37 NOT FOR SALE", "Unit-1 Fundamentals of Chemistry", "42"):
        assert clean_line(noise) == "", noise
    assert clean_line("2H₂ + O₂ → 2H₂O  at 25°C") == "2H2 + O2 → 2H2O at 25°C"
    assert clean_line("[CO2] = 0.15Omol/dm³ at 150OK") == "[CO2] = 0.150mol/dm3 at 1500K"
    assert clean_line("O2 and CO are gases") == "O2 and CO are gases"
    assert clean_line("HCI, NaCI and AICI3 are chlorides") == "HCl, NaCl and AlCl3 are chlorides"
    assert clean_line("ACID rain and CIRCLE") == "ACID rain and CIRCLE"


def test_join_repairs_hyphenation():
    assert join_lines(["the equili-", "brium constant", "pH -", "7"]) == "the equilibrium constant pH - 7"


def test_headings_belong_to_their_chapter():
    assert match_heading("6.2 Saturated Solutions", 6) == ("6.2", "Saturated Solutions")
    assert match_heading("1.2.3 Relative Atomic Mass", 1) == ("1.2.3", "Relative Atomic Mass")
    assert match_heading("6.023 x 10 particles", 1) is None
    assert match_heading("2.5 grams of the salt were dissolved in water, then,", 2) is None


def test_chunking_tracks_sections_pages_and_exercises():
    long_line = "This sentence has exactly ten words so counting stays easy."
    pages = [
        (1, ["6.1 Solutions"] + [long_line] * 30),
        (2, ["6.2 Molarity"] + [long_line] * 5),
        (3, [long_line] * 3),
        (4, ["EXERCISE", "i. Why?", long_line]),
    ]
    result = structure_chapter(6, "Solutions", pages)
    assert [s.title for s in result.sections] == ["Solutions", "Solutions", "Molarity", "Exercise"]
    assert all(len(c.text.split()) <= MAX_WORDS + 40 for c in result.chunks)
    first = [c for c in result.chunks if c.section_index == 1]
    assert len(first) >= 2, "a long section is split"
    assert first[1].text.split()[:10] == long_line.split(), "chunks overlap by whole lines"
    molarity = next(c for c in result.chunks if c.section_index == 2)
    assert (molarity.page_start, molarity.page_end) == (2, 3)
    assert molarity.text.startswith("6.2 Molarity.")
    assert result.chunks[-1].kind == "exercise"


def test_mcq_parsing_requires_four_clean_options():
    assert parse_mcq("The molar mass of HNO3 is: (a) 60 (b) 100 (c) 63 (d)98") == ("The molar mass of HNO3 is:", ["60", "100", "63", "98"])
    assert parse_mcq("The molar mass of HNO3 is: (a) 60 bIodine (c) 63 (d)98") is None
    assert parse_mcq("Which is a gas? (a) air (b) air (c) iron (d) salt") is None


def test_exercise_items_keep_printed_numbers():
    pages = [(9, ["EXERCISE", "Choose the correct option.", "i. First question here?", "(a) one (b) two (c) three (d) four",
                  "ii. Broken options question?", "(a) one two (c) three (d) four",
                  "iii. Third question here?", "(a) red (b) blue (c) green (d) pink",
                  "SHORT QUESTIONS", "i. What is a short question about?", "Project Work", "ii. Not a question"])]
    items = parse_exercises(pages)
    assert [(i.kind, i.number) for i in items] == [("mcq", 1), ("mcq", 3), ("short", 1)]
    assert all(i.numbered for i in items)
    assert item_number("Vili") is None and item_number("viii") == 8


def test_numbered_sub_parts_stay_with_their_question():
    pages = [(9, ["EXERCISE", "SHORT QUESTIONS", "i. Classify the following mixtures", "(v) Mayonnaise and milk",
                  "ii. Calculate the mass of ice. (Ans: 90g)"])]
    items = parse_exercises(pages)
    assert [i.number for i in items] == [1, 2]
    assert "Mayonnaise" in items[0].text
    assert split_printed_answer(items[1].text) == ("Calculate the mass of ice.", "90g")


def test_curriculum_parser_reads_topics_and_outcomes():
    sample = """GRADES IX-X CONTENTS
Chapter 6  Solutions
  6.1  Solution, Solute and Solvent
  6.2  Concentration Units
GRADES IX-X LEARNING OUTCOMES
Chapter 6  Solutions
Major Concepts
  6.1  Solution, Solute and Solvent
LEARNING OUTCOMES
 UNDERSTANDING:
 Students will be able to:
  Define the terms solution and solute. (Remembering)
  Explain the formation of solutions and give an example of
  each. (Understanding)
 SKILLS:
  Prepare a molar solution of a salt. (Applying)
LIST OF PRACTICALS
"""
    chapter = parse_curriculum_text(sample)[6]
    assert chapter.topics == [("6.1", "Solution, Solute and Solvent"), ("6.2", "Concentration Units")]
    assert [(o.category, o.level) for o in chapter.outcomes] == [
        ("Understanding", "Remembering"), ("Understanding", "Understanding"), ("Skills", "Applying")]
    assert chapter.outcomes[1].text == "Explain the formation of solutions and give an example of each."


PAPER = """MODEL PAPER CHEMISTRY CLASS 9
SECTION-A
Time: 20 Minutes  Marks: 12
1. Which one of the following is homogeneous mixture?
A. Smoke
B. Air
C. Fog
D. Smog
2. The gram molecular mass of HNO3 is: A. 60 B. 100 C. 63 D. 98
SECTION-B
1. Attempt any EIGHT of the following short questions.
i. Differentiate between atomic number and mass number
with an example of each.
ii. Write electronic configuration of Na, Cl.
SECTION-C
Marks: 21
NOTE: Attempt any THREE of following questions.
Q.2 (a) Describe Rutherford atomic model. (4)
(b) Calculate molecular mass of benzene. (3)
Q3: (a) Define electronegativity and write its trends. (3)
"""


def test_draft_extraction_reads_all_three_sections():
    parsed = parse_paper_text(PAPER)
    assert [q["number"] for q in parsed["mcq"]] == ["1", "2"]
    assert parsed["mcq"][1]["options"] == ["60", "100", "63", "98"]
    assert [q["number"] for q in parsed["short"]] == ["i", "ii"]
    assert parsed["short"][0]["text"].endswith("with an example of each.")
    assert [(q["number"], q["part"], q["marks"]) for q in parsed["long"]] == [("2", "a", 4), ("2", "b", 3), ("3", "a", 3)]


def test_draft_leaves_answers_empty_for_a_person():
    draft = build_draft(parse_paper_text(PAPER), 9, "chemistry", 2025, "annual", ["past_papers/x.pdf"], "", lambda text: 1)
    paper = draft["papers"][0]
    assert all(row[4] is None for row in paper["mcq"]) and "Check every question" in paper["note"]
    assert paper["long"][0] == ["2", "a", 1, 4, "Describe Rutherford atomic model."]
