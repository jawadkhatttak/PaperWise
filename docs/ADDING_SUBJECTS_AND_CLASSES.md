# Adding subjects and classes

**What this document covers.** How to add Mathematics, Biology, other sciences, and Classes 11 and 12 to PaperWise: every place found in the code that assumes Chemistry, Physics, "science" or Classes 9 and 10; step-by-step guides; how class and subject are kept apart; and how to check that nothing existing broke. Related documents: [CONTENT_INGESTION.md](CONTENT_INGESTION.md) (adding books and papers in general), [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md) (tables), [RAG_AND_AI.md](RAG_AND_AI.md) (retrieval and prompts), [DEVELOPER_MAINTENANCE.md](DEVELOPER_MAINTENANCE.md) (running and backup).

**How to read the labels**

| Label | Meaning |
|---|---|
| **Verified** | Read in the source, the data files or the database |
| **Verified by running** | A pure text function, a read-only query or a model-file inspection was run on this computer |
| **Not verified** | Needs an experiment with a real book, paper or AI model |
| **Proposal** | A suggested change. No code was changed |

Nothing here was tested by actually adding a Maths, Biology or Class 11 book.

Effort: **S** = under an hour, **M** = hours to a day, **L** = several days or more (estimates).

## 1. Short answers

| Question | Mathematics | Biology (Class 9 or 10) | Class 11 or 12 (any subject) |
|---|---|---|---|
| Is configuration plus ingestion enough for **Ask AI to run**? | The code path runs. Useful quality is unlikely without extra work (Section 4) | Yes, from reading the code (quality **Not verified**) | **No.** The API rejects the class |
| Is it enough for **all features to work well**? | **No** | **No** | **No** |

Feature by feature for a new Class 9 or 10 subject, with no code change:

| Feature | Biology | Mathematics | Needs |
|---|---|---|---|
| Subject in the dropdown, chapter lists | Works | Works | `subjects` and `syllabi` entries |
| Ask AI: retrieval, citations, page images | Expected to work | Equations are damaged | textbook |
| Written AI answers | Expected to work | Maths shown as plain text; raw LaTeX can leak | AI key |
| Deterministic calculator | None | None | code |
| Past paper search and trends | Works with hand-checked paper files | Matching can confuse different equations | paper files, textbook, `map` |
| Practice and mock exams | Works once questions are mapped and a template exists | Mock builder may reject similar-looking questions | textbook, papers, template |
| Textbook exercise questions | Depends on the book's layout (Physics currently yields **none**) | Probably none | check output |
| Marking written answers | Keyword and AI estimate; prompts say "science" | Not reliable for algebra or proofs | code |
| AI practice questions | Expected to work | Weak evidence check; explanation-style prompts | AI key, code for Maths |

## 2. How a subject and a class travel through the system

```mermaid
flowchart LR
  A["catalog.json: subjects, classes, syllabi, textbooks"] --> B["PostgreSQL rows"]
  P["data/curated/papers/*.json: class, subject"] --> B
  B --> C["library.py: meta class, subject, curriculum"]
  C --> D["where filter in each search"]
  U["Header: class buttons and subject list"] --> E["API: class_level, subject"]
  E --> D
```

- The **subject code** (for example `physics`) is the identifier everywhere. It must match `^[a-z_]{2,30}$` ([schemas.py](../backend/app/api/schemas.py#L14)), so no digits, spaces or capitals.
- The **class level** is an integer. The database has no limit on it ([models.py](../backend/app/db/models.py#L23)).
- Retrieval learns the subject from the textbook's `subject` field in the catalogue, copied into each search document's metadata ([library.py](../backend/app/services/library.py#L38)).
- PaperWise **never detects the subject of a question**. The student chooses it in the header. A Biology question asked with Chemistry selected searches only Chemistry.
- No database migration is needed for a new subject or class: both are ordinary rows.

## 3. Every assumption found

### 3.1 Blockers for Class 11 and 12

| File:line | Assumption | What breaks | Required change | Effort |
|---|---|---|---|---|
| [schemas.py:6](../backend/app/api/schemas.py#L6) | `ClassLevel = Literal[9, 10]` | `/qa`, follow-up, practice and generation return HTTP 422 | code: extend | S |
| [papers.py:39](../backend/app/api/routes/papers.py#L39), [48](../backend/app/api/routes/papers.py#L48), [73](../backend/app/api/routes/papers.py#L73), [174](../backend/app/api/routes/papers.py#L174) | `ge=9, le=10` | search, browse, paper list and trends reject 11 and 12 | code: `le=12` | S |
| [cli.py:226](../backend/app/cli.py#L226) | `--class` choices `[9, 10]` | `extract-paper` refuses 11 and 12 | code | S |
| [qa.py:233](../backend/app/services/qa.py#L233) | other class is `19 - level` | For 11 it searches class 8, for 12 class 7. No crash, but the suggestion never appears | code: explicit pairs | S |
| [types.ts:1](../frontend/src/api/types.ts#L1) | `ClassLevel = 9 \| 10` | type errors | code | S |
| [Layout.tsx:36](../frontend/src/components/Layout.tsx#L36) | two hard-coded class buttons | 11 and 12 cannot be selected; `meta.classes` is sent but unused | code | S |
| [AppContext.tsx:18](../frontend/src/context/AppContext.tsx#L18) | any stored class other than 10 becomes 9 | a chosen 11 reverts to 9 after reload | code | S |
| [transfer.ts:38](../frontend/src/storage/transfer.ts#L38) | imported attempts must be class 9 or 10 | one Class 11 attempt makes the **whole progress import fail** | code | S |
| [question_views.py:30](../backend/app/services/question_views.py#L30), [qa.py:205](../backend/app/services/qa.py#L205) | one **default curriculum** for the whole app | see Section 6.2: books under a non-default curriculum are invisible to Ask AI | data (reuse the code) or code | S or L |
| [papers.py (ingestion):65](../backend/app/ingestion/papers.py#L65) | a paper without `curriculum` is `NC-2006` | wrong curriculum recorded for other syllabi | data: set `"curriculum"` on each paper | S |
| [main.py:29](../backend/app/main.py#L29), [index.html:6](../frontend/index.html#L6) | "Class 9 and 10" text | wording only | code | S |

### 3.2 Chemistry, Physics and "science" assumptions

| File:line | Assumption | What breaks for a new subject | Required change | Effort |
|---|---|---|---|---|
| [schemas.py:14](../backend/app/api/schemas.py#L14), [papers.py:39](../backend/app/api/routes/papers.py#L39) (also 48, 73, 174), [qa.py:243](../backend/app/services/qa.py#L243), [279](../backend/app/services/qa.py#L279), [cli.py:227](../backend/app/cli.py#L227) | subject defaults to `chemistry` | a request that omits `subject` silently searches Chemistry | optional: make it required | S |
| [catalog.py:91](../backend/app/ingestion/catalog.py#L91) | extra documents default to `chemistry` | a Biology specification is recorded as Chemistry | data: always set `subject` | S |
| [catalog.py:65](../backend/app/ingestion/catalog.py#L65), [curriculum.py:165](../backend/app/ingestion/curriculum.py#L165) | syllabus `format` is `chemistry` (default) or `physics` | another value raises `KeyError` if the PDF exists; the default parser may find nothing | data workaround (Section 4.2) or a new parser | S or L |
| [curriculum.py:11](../backend/app/ingestion/curriculum.py#L11), [59](../backend/app/ingestion/curriculum.py#L59), [71](../backend/app/ingestion/curriculum.py#L71), [16](../backend/app/ingestion/curriculum.py#L16) | headings "GRADES IX-X", "Chapter N" with N from 1 to 16, Chemistry footer | no topics or learning outcomes (SLOs) from other documents; chapters above 16 ignored | code | M |
| [curriculum.py:109](../backend/app/ingestion/curriculum.py#L109) | Physics "Unit - N" headings and section names | Physics layout only | code | M |
| [cleaning.py:15](../backend/app/ingestion/cleaning.py#L15) | removes running headers starting "Che...stry" only | other books keep "Biology Grade IX 12" lines in passages (**Verified by running**) | code: add patterns | S |
| [cleaning.py:16](../backend/app/ingestion/cleaning.py#L16) | any line "unit N ..." is a header | in Maths, a sentence such as "unit 3 cm ..." is deleted (**Verified by running**) | code | S |
| [cleaning.py:25](../backend/app/ingestion/cleaning.py#L25), [34](../backend/app/ingestion/cleaning.py#L34) | superscripts can be flattened; short digit or symbol lines are page numbers | x² becomes `x2`, 10⁻⁶ becomes `10−6`, ℝ becomes `R`; lines `= 25`, `+ 3`, `1/2` are deleted (**Verified by running**) | code: subject-aware cleaning | M |
| [text.py:27](../backend/app/services/text.py#L27) | OCR repairs for chemistry (`CI` to `Cl`) | geometry "∠BCI" becomes "∠BCl" (**Verified by running**); also applied to photos and paper extraction | code: apply for chemistry only | S |
| [text.py:18](../backend/app/services/text.py#L18), [4](../backend/app/services/text.py#L4) | words are `a-z` and digits; "a" is a stop word | operators, θ, π and the variable `a` are invisible to keyword search and keyword marking | code | M |
| [text.py:39](../backend/app/services/text.py#L39) | a few irregular plurals | "mitochondria" and "mitochondrion" do not match as keywords | data in code | S |
| [text.py:66](../backend/app/services/text.py#L66), [question_search.py:56](../backend/app/services/question_search.py#L56) | numbers and formulas show whether two questions differ | "x² − 5x + 6 = 0" and "x² + 5x + 6 = 0" are classed **repeated** (**Verified by running**); affects search, trends and [mock exam](../backend/app/services/mock_exam.py#L38) selection (word overlap 0.7) | code: compare expressions | M |
| [question_search.py:25](../backend/app/services/question_search.py#L25) | one Physics-motivated filler rule, thresholds chosen on these two subjects | match quality **Not verified** elsewhere | evaluate, tune | M |
| [mapping.py:21](../backend/app/ingestion/mapping.py#L21) | support thresholds calibrated for BGE on this content | questions may be marked `needs_review` and hidden from practice | evaluate, tune | M |
| [structure.py:11](../backend/app/ingestion/structure.py#L11) | headings "N.N Title" with N equal to the catalogue chapter number, no `=` | other numbering styles give one section per chapter | data or code | S to M |
| [structure.py:12](../backend/app/ingestion/structure.py#L12), [85](../backend/app/ingestion/structure.py#L85) | a lone "Exercise" heading in the last 40% of a chapter; everything after it is exercise | "Exercise 1.1" and "Review Exercise 1" are **not** detected (**Verified by running**), so exercises are searched as body text. A mid-chapter lone "Exercise" late in a chapter hides the rest from search | code | M |
| [exercises.py:20](../backend/app/ingestion/exercises.py#L20)-[28](../backend/app/ingestion/exercises.py#L28), [175](../backend/app/ingestion/exercises.py#L175) | Chemistry exercise layout: "SHORT QUESTIONS", options `(a)` or lower-case `a.`, numbered "1." ; short = 4 marks | Both current Physics books yield **0** exercise questions (**Verified by running** and in the database). The sampled chapter uses capital `A.` options and numbers without a full stop | code, per layout | M |
| [solver.py:323](../backend/app/services/solver.py#L323), [172](../backend/app/services/solver.py#L172) | text calculator only for `chemistry`; Physics formulas are registered but never read from question text | no calculation card, no computed numerical marking | code | L |
| [qa.py (routes):68](../backend/app/api/routes/qa.py#L68) | `/solver/solve` text mode calls the solver without a subject | always treated as Chemistry | code | S |
| [chemistry.py:4](../backend/app/services/chemistry.py#L4), [units.py:17](../backend/app/services/units.py#L17) | chemistry atomic masses; school science units | not used or incomplete elsewhere | code if a solver is added | M |
| [numerical.py:7](../backend/app/services/evaluation/numerical.py#L7) | an answer is a decimal number with an optional unit | `3/4`, surds, expressions, sets and matrices cannot be checked | code (symbolic checker) | L |
| [arithmetic.py:24](../backend/app/services/arithmetic.py#L24) | checks only `a ÷ b = c` and `a × b = c` in AI answers | most Maths steps are unchecked | accept, or code | L |
| [marker.py:154](../backend/app/services/evaluation/marker.py#L154) | prompt "Class 9/10 student ... science answer" | wrong framing | code: use class and subject | S |
| [written.py:99](../backend/app/services/evaluation/written.py#L99), [20](../backend/app/services/evaluation/written.py#L20) | "school science answer"; word and meaning thresholds | method marks in Maths cannot be judged | code | S to L |
| [qa.py:37](../backend/app/services/qa.py#L37), [51](../backend/app/services/qa.py#L51), [68](../backend/app/services/qa.py#L68), [84](../backend/app/services/qa.py#L84) | scan warning about units; "never LaTeX"; no tables | poor Maths answers (matrices, fractions) | code: per-subject prompt rules | M |
| [qa.py:131](../backend/app/services/qa.py#L131) | small LaTeX-to-text table | `\sqrt`, `\sum`, `\int`, `\in`, nested fractions remain raw (**Verified by running**) | code | M |
| [qa.py:307](../backend/app/services/qa.py#L307), [generation.py:95](../backend/app/services/generation.py#L95) | prompt uses `subject.title()` | `computer_science` is sent as "Computer_Science" | code: use the subject name | S |
| [generation.py:25](../backend/app/services/generation.py#L25), [46](../backend/app/services/generation.py#L46), [121](../backend/app/services/generation.py#L121) | 4-mark explanation questions; evidence compared on letters and digits | not problem-solving; formulas barely verified | code | M |
| [generation.py:105](../backend/app/services/generation.py#L105), [114](../backend/app/services/generation.py#L114) | duplicate check and generated key ignore subject | only a theoretical cross-subject clash | code: add subject | S |
| [schemas.py:20](../backend/app/api/schemas.py#L20), [Ask.tsx:154](../frontend/src/pages/Ask.tsx#L154) | answer marks 1, 2, 3, 4, 7 | other mark values rejected | code | S |
| [mock_exam.py:89](../backend/app/services/mock_exam.py#L89) | long question parts are `a` and `b` | a template with three parts raises `IndexError`; [validate_template](../backend/app/ingestion/catalog.py#L96) does not catch it | code | S |
| [mock_exam.py:70](../backend/app/services/mock_exam.py#L70), [catalog.py:96](../backend/app/ingestion/catalog.py#L96) | fixed chapter distribution per section; long section lists every part | patterns with whole-book choice or groups cannot be expressed | code | M to L |
| [papers.py (ingestion):112](../backend/app/ingestion/papers.py#L112)-[136](../backend/app/ingestion/papers.py#L136), [164](../backend/app/ingestion/papers.py#L164) | sections A = MCQ, B = short, C = long; four options | other paper layouts must be forced into this | data or code | S to L |
| [papers.py (ingestion):101](../backend/app/ingestion/papers.py#L101), [107](../backend/app/ingestion/papers.py#L107), [149](../backend/app/ingestion/papers.py#L149) | titles say BISE Peshawar; one paper per subject, class, year, type | two papers of the same year and type overwrite each other | code: add a variant to the key | S |
| [paper_extractor.py:22](../backend/app/ingestion/paper_extractor.py#L22)-[27](../backend/app/ingestion/paper_extractor.py#L27), [113](../backend/app/ingestion/paper_extractor.py#L113) | "SECTION A/B/C", options A to D, marks 1 to 7, short = 4 | other layouts give empty or wrong drafts | hand-type the JSON, or code | M |
| [analytics.py:74](../backend/app/services/analytics.py#L74) | note about "2024 parts" without marks | shown for every subject | code: wording | S |
| [ocr.py:33](../backend/app/services/ocr.py#L33) | English recognition model | no mathematical or Greek symbols (Section 4.1) | typed pages or another OCR | L |
| [AppContext.tsx:12](../frontend/src/context/AppContext.tsx#L12), [Layout.tsx:38](../frontend/src/components/Layout.tsx#L38), [PastPapers.tsx:115](../frontend/src/pages/PastPapers.tsx#L115) | default and fallback Chemistry; "molarity" placeholder | cosmetic | optional | S |
| [Markdown.tsx](../frontend/src/components/Markdown.tsx) | no maths typesetting | formulas shown as text | code and new packages | M |
| [evaluate.py:53](../backend/app/evaluate.py#L53), [111](../backend/app/evaluate.py#L111) | evaluation cases default to Chemistry; numerical set is Chemistry only | a new case without `"subject"` is tested against Chemistry | data | S |
| [test_corpus.py:51](../backend/tests/test_corpus.py#L51), [83](../backend/tests/test_corpus.py#L83) | chapter ranges and mock keys for two subjects | new content is not covered by tests | code (tests) | S |
| [conftest.py:100](../backend/tests/conftest.py#L100), frontend `progress.test.ts`, `transfer.test.ts` | Chemistry Class 9 test data | no cross-subject test | code (tests) | M |

The frontend list is also in [FILE_REFERENCE_FRONTEND.md](FILE_REFERENCE_FRONTEND.md) section 15.

### 3.3 Chapter numbers across classes

**Verified** in the database: Chemistry uses chapters 1-8 (Class 9) and 9-16 (Class 10); Physics uses 1-9 and 10-18. The code does not require this continuation:

- `curriculum_chapters` is unique per curriculum, class, subject and number ([models.py](../backend/app/db/models.py#L104)), so numbering may restart in each class.
- One exception: inside a **single** `syllabi` block, a dictionary keyed only by number ([catalog.py](../backend/app/ingestion/catalog.py#L41)) is used to attach parsed topics and SLOs. If numbers repeat across classes in one block, all chapter rows and catalogue `topics` are still created, but PDF-parsed topics and SLOs go only to the later chapter. **Use one `syllabi` block per class** when numbers restart, and do not parse one shared PDF for both.
- The number in the textbook entry, the syllabus, paper files and mock templates must all agree. [mapping.py](../backend/app/ingestion/mapping.py#L50) matches on class, subject and number. Section headings must start with the same number ([structure.py](../backend/app/ingestion/structure.py#L44)).

## 4. Add Mathematics

### 4.1 What is special about Mathematics

| Area | Finding | Status |
|---|---|---|
| OCR characters | The cached recognition model `en_PP-OCRv3` lists 95 characters: ASCII letters, digits and punctuation. It has no √ ∫ ∑ π θ ≤ ≥ ≠ ± × ÷ ² ³ ∠ ∈ ∪ ∩ → | **Verified by running** (model metadata) |
| Layout | OCR returns text lines only. [reading_order](../backend/app/services/ocr.py#L110) has no concept of fractions, matrices or exponents | Verified; extent of damage **Not verified** |
| Digital PDFs | A page with 80 or more characters of text skips OCR ([pdf.py](../backend/app/ingestion/pdf.py#L41)). The text order of equations depends on the PDF | **Not verified** |
| Cleaning | Superscripts flattened, short formula lines dropped (Section 3.2). This also runs on typed transcriptions | Verified |
| Retrieval | Keyword search ignores operators and Greek letters. The embedding model (`BAAI/bge-small-en-v1.5`) is a general English text model; how well it finds formulas | **Not verified** |
| Chunk size | The 230-word limit assumes ordinary prose fits 512 model tokens ([structure.py](../backend/app/ingestion/structure.py#L8)). Symbol-heavy text may be truncated | **Not verified** |
| Answers | Prompts forbid LaTeX; the interface cannot display it | Verified |
| Calculator and marking | None for Maths; algebra cannot be checked | Verified |
| Matching | Sign changes are invisible to the "repeated" test | Verified |
| Photo questions | Same OCR engine, so students must retype equations | Verified (same model) |

Changing `OCR_ENGINE` to `easyocr` or `tesseract` is supported ([ocr.py](../backend/app/services/ocr.py#L100)) but needs extra installs; both are text OCR, and whether either reads school equations is **Not verified**.

**Recommendation (future).** Experiment before building: take 10 varied pages, run ingestion on a copy of the installation, and compare `textbook_pages.text` and `textbook_chunks.text` with the page images. Decide between (a) typed or reviewed page text using the existing `transcriptions` feature, written in ASCII such as `x^2`, `sqrt(x)`; or (b) a maths-aware OCR step producing LaTeX, plus changes to cleaning, tokenising, prompts and rendering. (b) is **L**.

Proposals (not applied):

```python
# PROPOSAL, backend/app/ingestion/cleaning.py: keep formulas for symbolic subjects
def clean_line(line: str, subject: str = "chemistry") -> str:
    if subject == "mathematics":
        return line.strip()          # no NFKC, no short-line removal, no chemistry repairs
    ...                              # existing behaviour unchanged
```

Callers that would pass the subject: [textbooks.py](../backend/app/ingestion/textbooks.py#L95), [exercises.py](../backend/app/ingestion/exercises.py#L146), [evaluate.py](../backend/app/evaluate.py#L87). For display, a typical route is the packages `remark-math` and `rehype-katex` in `Markdown.tsx`, then relaxing the "never LaTeX" rule and skipping `plain_maths` for Maths. Question text, options and citations would need the same renderer.

### 4.2 Steps for Mathematics (Class 9 example)

All values below containing `EXAMPLE` or `.invalid` are **invented placeholders**. Replace them with facts read from your own book and documents.

**Step 0. Back up.** Copy the `data` folder and take a database backup (see [DEVELOPER_MAINTENANCE.md](DEVELOPER_MAINTENANCE.md)). Record the baseline in Section 7.

**Step 1. Add files** under `data/raw`, with names that are unique (the relative path is the document's key):

```text
data/raw/textbooks/mathematics_9_EXAMPLE.pdf
data/raw/past_papers/math9_2099_objective.jpg
data/raw/past_papers/math9_2099_subjective.jpg
```

**Step 2. Edit `data/curated/catalog.json`.** Add these objects to the existing arrays; do not replace the arrays.

In `subjects`:

```json
{ "code": "mathematics", "name": "Mathematics", "is_active": false }
```

Keep `is_active` false until you have checked the content. The dropdown then shows "(coming later)" and disables it. Set it true and run `import-catalog` to enable.

In `syllabi` (the `document` key is required; if the file does not exist, [the importer](../backend/app/ingestion/catalog.py#L57) logs a warning and uses only the chapters and topics written here):

```json
{
  "curriculum": "NC-2006",
  "subject": "mathematics",
  "document": { "file": "official/EXAMPLE_no_syllabus_file.pdf", "title": "EXAMPLE placeholder syllabus" },
  "chapters": [
    { "class": 9, "number": 1, "title": "EXAMPLE Chapter One", "weight": 6,
      "topics": [["1.1", "EXAMPLE topic A"], ["1.2", "EXAMPLE topic B"]] },
    { "class": 9, "number": 2, "title": "EXAMPLE Chapter Two", "weight": 6, "topics": [] }
  ]
}
```

Without SLOs, AI question generation still runs and searches by topic or chapter title ([generation.py](../backend/app/services/generation.py#L83)). To import SLOs from a real PDF you need a parser in `curriculum.py` and a `"format"` naming it.

```python
# PROPOSAL, curriculum.py: let a syllabus say "format": "none" instead of using a missing file
parsers = {"chemistry": parse_curriculum_text, "physics": parse_physics_text, "none": lambda text: {}}
```

In `textbooks` (all fields shown; `key`, `class`, `subject`, `curriculum`, `title`, `file`, `page_offset` and `chapters` are required by [validate_manifest](../backend/app/ingestion/textbooks.py#L18)):

```json
{
  "key": "mathematics-9-EXAMPLE",
  "class": 9,
  "subject": "mathematics",
  "curriculum": "NC-2006",
  "title": "EXAMPLE Mathematics Textbook, Grade IX",
  "publisher": "EXAMPLE Publisher",
  "academic_year": "2098-99",
  "noc": "EXAMPLE-NOC-0000",
  "file": "textbooks/mathematics_9_EXAMPLE.pdf",
  "source_url": "https://example.invalid/book",
  "provenance": "user_supplied",
  "license_note": "EXAMPLE: personal use only.",
  "page_offset": 7,
  "chapters": [
    { "number": 1, "start": 1, "end": 20 },
    { "number": 2, "start": 21, "end": 44 }
  ]
}
```

- `page_offset` = PDF page number minus the number printed on that page.
- `start` and `end` are **printed** page numbers, in ascending order without overlap.
- Optional: `offset_changes` (`[{"from_pdf": 50, "offset": 9}]`), `transcriptions` (`[{"pdf_page": 12, "file": "textbooks/EXAMPLE_page_012.txt"}]`), `exercise_answer_key` (`{"units": {"1": "ABCD"}, "suspect": {}}`).

**Step 3. Run from the `backend` folder.**

> **Warning: these commands write to the real database and to `data/`.** `import-textbooks` deletes and rebuilds the chapters, pages and passages of each book it imports. It also replaces unreviewed exercise questions.

```powershell
.venv\Scripts\python.exe -m app.cli import-catalog                                    # subject, chapters, topics
.venv\Scripts\python.exe -m app.cli import-textbooks --key mathematics-9-EXAMPLE      # OCR (cached), passages, exercises
```

Inspect before going on. Compare page text with the page images:

```powershell
$env:PGOPTIONS='-c default_transaction_read_only=on'
& '..\.pg\pgsql\bin\psql.exe' -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c "select ch.number, c.page_start, c.kind, left(c.text,200) from textbook_chunks c join textbooks t on t.id=c.textbook_id join textbook_chapters ch on ch.id=c.chapter_id where t.key='mathematics-9-EXAMPLE' order by c.page_start limit 20"
Remove-Item Env:PGOPTIONS    # otherwise later commands in this window stay read-only
```

A wrong catalogue value raises an error only after OCR ([textbooks.py](../backend/app/ingestion/textbooks.py#L143)); the cache in `data/processed/ocr/<key>` means a rerun is quick. If you replace the PDF, delete that cache folder first.

**Step 4. Past papers.** Either draft one (printed `SECTION A/B/C` layout; Maths equations will need retyping).

> **Warning:** this copies your file into `data/raw/past_papers` and writes a draft to `data/curated/papers/drafts`. Nothing is imported until you check the draft and move it up one folder.

```powershell
.venv\Scripts\python.exe -m app.cli extract-paper ..\data\raw\EXAMPLE_paper.pdf --class 9 --subject mathematics --year 2099 --exam-type annual --source-url "https://example.invalid/paper"
```

Always pass `--subject`; the default is `chemistry`. Run it after the textbook is imported, or chapter suggestions are 0. Or write `data/curated/papers/mathematics_9_past.json` by hand (array order is fixed, see [import_past_file](../backend/app/ingestion/papers.py#L90)):

```json
{
  "class": 9,
  "subject": "mathematics",
  "source_site": "EXAMPLE site",
  "papers": [
    {
      "year": 2099,
      "exam_type": "annual",
      "curriculum": "NC-2006",
      "scans": [
        { "file": "past_papers/math9_2099_objective.jpg", "url": "https://example.invalid/o" },
        { "file": "past_papers/math9_2099_subjective.jpg", "url": "https://example.invalid/s" }
      ],
      "mcq":   [[1, 1, "EXAMPLE: which value equals 2 + 2?", ["3", "4", "5", "6"], "B", null]],
      "short": [["1", 1, 4, "EXAMPLE short question text."]],
      "long":  [["2", "a", 2, 4, "EXAMPLE long question part text."]]
    }
  ]
}
```

MCQ: `[number, chapter, text, four options, answer or null, option marked on the scan or null, optional note]`. Short: `[number, chapter, marks, text]`. Long: `[number, part, chapter, marks, text]`. List the objective sheet before the subjective sheet ([documents.ts](../frontend/src/components/documents.ts#L10)).

Model papers with marking schemes use the other format ([import_model_file](../backend/app/ingestion/papers.py#L141)). Only there can you supply `"numeric": [{"label": "x", "value": 4, "unit": "", "marks": 2}]` for exact numeric checking, or `"self_mark": true` for constructions and graphs.

**Step 5. Exam pattern** (optional; without it Mock Exams says none is configured). Add to `data/curated/mock_templates.json` → `templates`. Section marks (`attempt × marks_each`) must add up to `total_marks`:

```json
{
  "key": "EXAMPLE-mathematics-9", "name": "EXAMPLE Mathematics pattern, Class 9",
  "class": 9, "subject": "mathematics", "curriculum": "NC-2006",
  "verified": false, "verification_note": "EXAMPLE: not checked against an official specification.",
  "total_marks": 10,
  "sections": [
    { "code": "A", "title": "MCQ", "type": "mcq", "minutes": 5, "marks_each": 1, "set": 2, "attempt": 2, "chapters": { "1": 1, "2": 1 } },
    { "code": "B", "title": "Short", "type": "short", "minutes": 20, "marks_each": 4, "set": 2, "attempt": 1, "chapters": { "1": 1, "2": 1 } },
    { "code": "C", "title": "Long", "type": "long", "minutes": 15, "marks_each": 4, "set": 1, "attempt": 1,
      "questions": [[ { "chapter": 2, "marks": 4 } ]] }
  ]
}
```

A pattern shows as verified only if `verified` is true **and** `source_file` names an imported source document ([catalog.py](../backend/app/ingestion/catalog.py#L131)). Register a specification in `extra_documents` with `file`, `kind`, `title`, `class` and `subject`.

**Step 6. Import, index, map.**

> **Warning: writes to the database and `data/index`.**

```powershell
.venv\Scripts\python.exe -m app.cli import-papers      # reloads every file in data/curated/papers, then applies reviews
.venv\Scripts\python.exe -m app.cli import-templates
.venv\Scripts\python.exe -m app.cli index              # re-embeds the whole corpus because it changed
.venv\Scripts\python.exe -m app.cli map                # chapter mapping and practice eligibility, all questions
.venv\Scripts\python.exe -m app.cli status
```

`ingest` runs setup, catalogue, all textbooks, papers, templates, index and map in that order.

**Step 7. Restart and check.** To try the subject in the interface, set `is_active` to true and run `import-catalog` again. Restart the server: it keeps its search indexes in memory ([library.py](../backend/app/services/library.py#L118)) and a separate CLI run does not refresh them. Reload the browser. No frontend change or rebuild is needed to see a new subject, because the dropdown comes from `/api/meta`.

**Why practice may be empty.** [map_questions](../backend/app/ingestion/mapping.py#L50) marks a question `needs_review` (not eligible) if its chapter number does not exist, if the question is flagged, or if textbook text in that chapter does not support it. With other subjects' books loaded, papers for a subject **without a textbook** all become `needs_review`. Check with `review list`; approve with `review approve <id>`. MCQs without an answer are also excluded.

## 5. Add Biology

Biology is mostly prose, so it fits the current design far better. Follow Section 4.2 with `biology` in place of `mathematics`:

| What | Change |
|---|---|
| `catalog.json` | `{ "code": "biology", "name": "Biology", "is_active": false }`; a `syllabi` block; textbook entry with key such as `biology-9-EXAMPLE` and file `textbooks/biology_9_EXAMPLE.pdf` |
| Files | PDF in `data/raw/textbooks`, scans in `data/raw/past_papers`, `data/curated/papers/biology_9_past.json`, optional mock template |
| Commands | `import-catalog`, `import-textbooks --key biology-9-EXAMPLE`, `import-papers`, `import-templates`, `index`, `map`, `status`, restart |
| Recommended code | Biology header pattern in `cleaning.py`; neutral wording in `marker.py` and `written.py` (they already say "science", which is acceptable for Biology, but "Class 9/10" is not for 11 or 12) |
| Check carefully | exercise parser output; tables and two-column pages in OCR; labels inside diagrams entering passages; scientific names |

Limits (**Verified** unless stated):

- Figures are not understood. Students can open the page image, but a diagram's content is not searchable beyond text that OCR reads from it.
- "Draw and label" questions can be self-marked only in model-paper files (`self_mark`). Past-paper files have no field for it; without a marking scheme they get an AI estimate from textbook passages, or self-assessment.
- No calculator, which Biology rarely needs.
- Retrieval quality, exercise parsing and marking quality are **Not verified**. Write evaluation cases (Section 7) with `"subject": "biology"`.

**Is configuration plus ingestion enough?** For asking questions: yes, according to the code, for Class 9 or 10 under the default curriculum. For all features: no. Exercise questions depend on layout, past papers must be transcribed and checked by hand, mock exams need a pattern you write, and marking of diagrams is limited.

**Other sciences** (for example `computer_science`, general science): the same steps. The code works with any valid subject code. Program code listings would suffer from the same line cleaning and whitespace collapsing as formulas (**Not verified**). Subjects in Urdu or other right-to-left scripts are **Not implemented**: OCR, tokenising and prompts are English only.

## 6. Classes 11 and 12

### 6.1 Does the architecture support them?

**The data model does; the application does not.** Tables, index metadata and search filters take any integer class. The API, command line and interface allow only 9 and 10. Status: **Not implemented**.

Limitations:

1. API validation rejects 11 and 12 (Section 3.1).
2. The interface cannot select them, resets a stored 11 to 9, and rejects progress imports containing them.
3. The other-class suggestion pairs only 9 and 10.
4. `extract-paper` refuses them.
5. One default curriculum for the whole application (6.2).
6. The syllabus parsers read only the IX-X documents.
7. Chapter numbering that restarts needs separate `syllabi` blocks (Section 3.3).
8. Exam patterns: three section types, two parts per long question, fixed chapter distribution, 1/2/3/4/7 mark options in Ask AI.
9. Paper keys and titles assume one BISE Peshawar paper per subject, class, year and exam type.
10. Prompts say "BISE Peshawar" and, in one place, "Class 9/10". "Match the level of a Class 11 student" and "no advanced terminology" ([qa.py](../backend/app/services/qa.py#L51)) may need adjusting.
11. Similarity thresholds were chosen on Class 9 and 10 material; behaviour on longer, denser books is **Not verified**.
12. All passages are embedded again whenever any text changes ([retrieval.py](../backend/app/services/retrieval.py#L67)), and every search scores the whole corpus before filtering. Fine at the current size; speed with many more books is **Not verified**.

### 6.2 The single default curriculum

- Ask AI keeps only passages whose textbook curriculum equals the default ([qa.py](../backend/app/services/qa.py#L205)).
- Chapter lists, question mapping and practice eligibility also use the default ([question_views.py](../backend/app/services/question_views.py#L30)).
- Therefore a Class 11 book tagged with a second, non-default curriculum imports successfully but Ask AI finds nothing, and its chapters do not appear.
- Making the new curriculum the default would hide Classes 9 and 10 instead.

| Option | How | Trade-off |
|---|---|---|
| A. Data only | Register all new books, syllabi, papers and templates under the existing code `NC-2006`; optionally broaden its `name` (shown in the footer) | Quick (**S**). Inaccurate if the new books follow another curriculum |
| B. Code | Choose the curriculum per class and subject, for example a table `(class, subject) -> curriculum`, and pass level and subject to `current_curriculum` everywhere | Correct (**L**): touches retrieval, meta, mapping, practice, mocks, analytics, review |

Which curriculum the current Class 11 and 12 books follow is **Not verified**. The catalogue lists a 2026 curriculum as reported but unconfirmed.

### 6.3 Code changes (proposals, not applied)

```python
# PROPOSAL, api/schemas.py
ClassLevel = Literal[9, 10, 11, 12]
# PROPOSAL, api/routes/papers.py (four places)
class_level: int = Query(ge=9, le=12)
# PROPOSAL, cli.py
extract.add_argument("--class", dest="class_level", type=int, required=True, choices=[9, 10, 11, 12])
# PROPOSAL, services/qa.py, in _other_class
other = {9: 10, 10: 9, 11: 12, 12: 11}.get(level)
if other is None:
    return None
```

```ts
// PROPOSAL, api/types.ts
export type ClassLevel = 9 | 10 | 11 | 12
export const CLASS_LEVELS: ClassLevel[] = [9, 10, 11, 12]
// PROPOSAL, context/AppContext.tsx
classLevel: CLASS_LEVELS.includes(stored.classLevel) ? stored.classLevel : 9,
// PROPOSAL, components/Layout.tsx
options={(meta?.classes ?? []).map((c) => ({ value: c.level, label: c.name }))}
// PROPOSAL, storage/transfer.ts
CLASS_LEVELS.includes(r.classLevel as ClassLevel) && isText(r.subject),
```

Then add `{"level": 11, "name": "Class 11"}` and 12 to `classes` in `catalog.json`, run `import-catalog`, and rebuild the interface (`npm run build` in `frontend`). Also update `index.html`, `main.py` wording and the marker prompt.

### 6.4 How class and subject isolation is enforced now

There is **no single gate** and no database-level separation. Each query applies its own filter.

| Path | Filter | Location | Curriculum filtered? |
|---|---|---|---|
| Ask AI and follow-up passages | class, subject, curriculum, not exercise, optional chapter | [qa.py:207](../backend/app/services/qa.py#L207) | Yes |
| Marking scheme under an answer | class, subject, model papers | [qa.py:216](../backend/app/services/qa.py#L216) | No |
| Past-paper search and close questions | class, subject, source | [question_search.py:74](../backend/app/services/question_search.py#L74), then SQL `base_query` | No (index) |
| Related questions | the question's own class and subject | [question_search.py:138](../backend/app/services/question_search.py#L138) | No (index) |
| Paper list and one paper's questions | SQL | [papers.py:73](../backend/app/api/routes/papers.py#L73), [question_views.py:37](../backend/app/services/question_views.py#L37) | No |
| Practice, mock exams | SQL class and subject plus relevance | [question_views.py:47](../backend/app/services/question_views.py#L47) | Yes (relevance) |
| Trends and repeats | SQL; repeats require same class and subject | [question_search.py:171](../backend/app/services/question_search.py#L171) | No |
| Marking references | the question's class and subject | [marker.py:49](../backend/app/services/evaluation/marker.py#L49) | No |
| AI question generation | class, subject, chapter | [generation.py:87](../backend/app/services/generation.py#L87) | No |
| Mapping support check | class, subject, chapter | [mapping.py:67](../backend/app/ingestion/mapping.py#L67) | No |
| Paper-draft chapter suggestion | class, subject | [cli.py:70](../backend/app/cli.py#L70) | No |

The main filter:

```python
meta["class"] == level and meta["subject"] == subject and meta["curriculum"] == current
and meta["kind"] != "exercise" and (chapter is None or meta["chapter"] == chapter)
```

It is applied before results are ranked into the output: [HybridIndex.search](../backend/app/services/retrieval.py#L104) builds the allowed set first, and both the meaning-based and keyword lists are limited to it.

Intentional or notable crossings:

- The **other-class suggestion** searches the other class of the same subject and returns only a chapter reference, never its passages.
- `GET /api/questions?ids=...` or `?keys=...` returns questions of **any** class and subject, for saved lists ([papers.py](../backend/app/api/routes/papers.py#L55)).
- `chunk_citations` trusts the ids it is given; safety depends on the search that produced them.
- Follow-up trusts the client's conversation. The interface keeps one chat per class and subject ([Ask.tsx](../frontend/src/pages/Ask.tsx#L54)); the server does not check where earlier messages came from.
- The AI's **general knowledge** answers are limited only by the prompt, not by any filter. Such answers are labelled in the interface.
- The curriculum filter is missing outside Ask AI passages and practice. With two textbooks for one class and subject under different curricula, the "No" rows could mix them.
- Keyword scoring statistics (BM25) are computed over **all** documents ([retrieval.py](../backend/app/services/retrieval.py#L61)). New content cannot appear in another subject's results, but it can slightly change their **ranking**.

### 6.5 Testing that nothing leaks

Existing coverage is thin: one [class filter test](../backend/tests/test_retrieval.py#L21) on an in-memory index, one [other-class test](../backend/tests/test_qa.py#L125), and one [calculator subject test](../backend/tests/test_physics.py#L89). **No automated test of cross-subject retrieval was found.**

1. Database consistency (read-only). All three returned 0 on the current database:

```sql
select count(*) from questions q join past_papers p on p.id=q.past_paper_id
 where q.class_id<>p.class_id or q.subject_id<>p.subject_id;
select count(*) from questions q join textbooks t on t.id=q.textbook_id
 where q.class_id<>t.class_id or q.subject_id<>t.subject_id;
select count(*) from question_topic_mappings x join questions q on q.id=x.question_id
 join curriculum_chapters c on c.id=x.chapter_id
 where q.class_id<>c.class_id or q.subject_id<>c.subject_id;
```

2. Proposal: a test using the existing fixtures (not written or run):

```python
# PROPOSAL, backend/tests/test_isolation.py
import copy
from app.ingestion.catalog import import_catalog
from app.ingestion.pdf import PageText
from app.ingestion.textbooks import store_textbook
from app.services.qa import AnswerService
from app.services.llm import LLMRouter
from tests.conftest import BOOK, CATALOG

def test_search_never_crosses_class_or_subject(seeded, library):
    catalog = copy.deepcopy(CATALOG)
    catalog["subjects"].append({"code": "biology", "name": "Biology", "is_active": True})
    catalog["syllabus"] = {"curriculum": "NC-2006", "subject": "biology",
        "document": {"file": "none.pdf", "title": "none"},
        "chapters": [{"class": 9, "number": 1, "title": "Test chapter"}]}
    import_catalog(seeded, catalog)
    book = {**BOOK, "key": "test-bio-9", "subject": "biology", "file": "textbooks/bio.pdf",
            "chapters": [{"number": 1, "start": 1, "end": 1}]}
    store_textbook(seeded, book, [PageText(3, "Molarity zebra word appears in this biology page.", "text_layer")], None)
    library.refresh()
    service = AnswerService(library, LLMRouter([]))
    for subject, level in [("chemistry", 9), ("biology", 9), ("biology", 10)]:
        hits = service.retrieve(seeded, "molarity zebra", level, subject, None)
        metas = {d.id: d.meta for d in library.chunks(seeded).documents}
        assert all(metas[h.id]["subject"] == subject and metas[h.id]["class"] == level for h in hits)
        assert bool(hits) == (level == 9)
```

3. On real content: for every subject and class, send the same set of broad questions to `/api/qa` and `/api/questions/search` and assert that every returned citation and question carries the requested `class_level` and `subject`. Do this with no AI key configured, so nothing is sent outside. This is a suggestion; no such script exists.

## 7. Verify that Physics and Chemistry still work

Record a baseline **before** adding anything, then repeat afterwards.

| Command (from `backend`) | What it tells you | Writes? |
|---|---|---|
| `.venv\Scripts\python.exe -m app.cli status` | counts; save the output | reads only |
| `.venv\Scripts\python.exe -m app.cli evaluate` | retrieval, citations, coverage, numerical, matching, marker scores | **Overwrites** `data/processed/evaluation_report.json`: copy the old one first |
| `.venv\Scripts\python.exe -m pytest -m "not models and not corpus"` | logic tests | **Erases and rebuilds** the `paperwise_test` database only |
| `.venv\Scripts\python.exe -m pytest -m corpus` | real content: chapter coverage, retrieval target, citations, numericals, four mock exams | rolls back database changes; may rebuild `data/index` |
| `npm test` and `npm run build` (in `frontend`) | interface tests and type check | `build` replaces `frontend/dist` |

- The retrieval evaluation set has 101 cases: 64 without a subject (treated as Chemistry) and 37 Physics. The numerical set tests Chemistry only. The out-of-scope set also runs against Chemistry.
- Compare top-3 retrieval per subject, not only the total; the report lists `misses`.
- Add cases for the new subject to `data/curated/eval/retrieval.json` with `"class"`, `"subject"`, `"question"` and `"pages"`, found by reading the book rather than by using the retriever.
- Add the new subject to the parametrised lists in [test_corpus.py](../backend/tests/test_corpus.py#L51).
- By hand: in both old subjects ask one question, open a cited page, search past papers, start practice and a mock exam.
- If you changed shared code (`cleaning.py`, `text.py`, `exercises.py`, `structure.py`), keep old behaviour behind a subject condition. Otherwise re-importing changes the old books' passages too.

## 8. Suggested order of work

1. **Biology Class 9** as a trial (data only), with evaluation cases. It exposes the layout assumptions cheaply.
2. Small fixes: neutral prompts, subject name instead of code, three-part mock questions, header patterns, an isolation test.
3. **Classes 11 and 12**: decide the curriculum question first, then the changes in 6.3.
4. **Mathematics**: run the OCR experiment before writing code.

## Files to explore

1. [catalog.json](../data/curated/catalog.json): what a subject, syllabus and textbook look like.
2. [catalog.py](../backend/app/ingestion/catalog.py) and [textbooks.py](../backend/app/ingestion/textbooks.py): how entries become rows.
3. [library.py](../backend/app/services/library.py): the metadata every search filters on.
4. [qa.py](../backend/app/services/qa.py#L204): main filter, other-class rule, prompts.
5. [cleaning.py](../backend/app/ingestion/cleaning.py), [text.py](../backend/app/services/text.py), [exercises.py](../backend/app/ingestion/exercises.py): subject-sensitive text rules.
6. [schemas.py](../backend/app/api/schemas.py) and [Layout.tsx](../frontend/src/components/Layout.tsx): the class limits.

## Practice exercise

Read-only. Using [cleaning.py](../backend/app/ingestion/cleaning.py), predict what `clean_line` returns for these four lines: `= 25`, `x² + 1`, `Unit 3 Matrices and Determinants`, `Biology Grade IX 12`. Then, using [qa.py](../backend/app/services/qa.py#L232), say which class `_other_class` would search for a Class 12 student.

<details><summary>Answer</summary>

- `= 25` returns an empty string: four characters, only digits, spaces and symbols.
- `x² + 1` returns `x2 + 1`: the superscript is flattened and the line is kept because it contains a letter.
- `Unit 3 Matrices and Determinants` returns an empty string: it matches the "unit N ..." header pattern.
- `Biology Grade IX 12` is returned unchanged: only a Chemistry header pattern exists.
- `19 - 12 = 7`, so it searches Class 7, finds nothing, and suggests nothing.

</details>
