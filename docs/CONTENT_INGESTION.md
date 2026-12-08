# Content ingestion: textbooks and past papers

**What this document covers.** How a textbook PDF and a past paper get into PaperWise, step by step, as the code on disk does it today: preparing files, the metadata in `data/curated/catalog.json`, text extraction and OCR (optical character recognition, reading text from a picture of a page), page numbers, chunking (cutting the book into short passages), embeddings (lists of numbers that represent the meaning of a passage), the database, the search indexes, verification, yearly past papers, replacing a book, duplicates, removal, backup and rollback. Adding the Mathematics or Biology subjects and Classes 11 and 12 to the whole application is covered in [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md); table layouts are in [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md).

Status words used here: **Implemented**, **Partially implemented**, **Not implemented**, **Recommendation (future)**. **Not verified** means the statement could not be confirmed from code or data. Nothing that writes was run while preparing this document.

All `app.cli` commands are run from the `backend` folder (PowerShell). The database must be running (`.\scripts\db.ps1 start` from the project root).

```powershell
.venv\Scripts\python.exe -m app.cli <command>
```

## Read this first: traps

| Trap | Consequence | Where |
|---|---|---|
| The OCR cache is looked up by book key and page number only | A new PDF under the same key silently reuses the **old** text | [pdf.py](../backend/app/ingestion/pdf.py#L86) |
| The paper OCR cache is looked up by the input file **name** | Two different PDFs both called `scan.pdf` share cached text | [paper_extractor.py](../backend/app/ingestion/paper_extractor.py#L90) |
| Past-paper keys do not include the paper code | Two papers with the same subject, class, year and exam type overwrite each other | [papers.py](../backend/app/ingestion/papers.py#L107) |
| Exercise keys are built from chapter and question **number** | In a new edition, number 3 may be a different question under the same key | [exercises.py](../backend/app/ingestion/exercises.py#L155) |
| The textbook answer key lives in `catalog.json` | An old key is attached to a new edition's questions without any warning | [exercises.py](../backend/app/ingestion/exercises.py#L142) |
| A paper entry may carry `"session": "reappear"` (lower case, hyphens) so two papers of one year and exam type do not collide; a textbook entry may carry `"is_active": false` to retire an edition | Give a new edition its own `key` and `file`, set the old one inactive, then `import-textbooks --key <new>`, `index`, `map` | [papers.py](../backend/app/ingestion/papers.py), [textbooks.py](../backend/app/ingestion/textbooks.py) |
| A running server rechecks the database every few seconds and rebuilds an index whose content changed | No restart needed after an import (restart after code or `.env` changes) | [library.py](../backend/app/services/library.py#L77) |
| There is no delete command | Removing content needs manual SQL | [cli.py](../backend/app/cli.py#L208) |
| Papers, reviews, evaluation sets and source files are ignored by git | Git cannot restore them; back them up yourself | [.gitignore](../.gitignore) |

## The pipeline at a glance

```mermaid
flowchart TD
    A["PDF in data/raw/textbooks"] --> C["import-textbooks"]
    B["catalog.json entry"] --> D["import-catalog: subjects, classes, chapters"]
    D --> C
    C --> E["extract_document: text layer or OCR"]
    E --> F["Cache: data/processed/ocr/KEY/page_NNNN.json"]
    F --> G["apply_transcriptions"]
    G --> H["store_textbook: pages, chapters, sections, chunks"]
    H --> I["import_exercises and apply_reviews"]
    I --> J["index: embeddings, FAISS files"]
    J --> K["map: topic mappings and relevance"]
    K --> L["Restart the server, then verify"]
    P["Past paper files"] --> Q["extract-paper: draft JSON"]
    Q --> R["A person checks and moves the file"]
    R --> S["import-papers"]
    S --> J
```

---

## Part A. Scenario: "I obtained a new Class 11 Biology textbook PDF"

### A0. What currently fails

**Class 11 and Biology are not supported end to end.** The textbook importer itself does not restrict class or subject, but the application around it does.

| Step | Class 11 / Biology today |
|---|---|
| Add class 11 and `biology` in `catalog.json`, run `import-catalog` | **Implemented** for the class, subject and chapter rows |
| Read learning outcomes from a Biology syllabus PDF | **Not implemented.** [curriculum.py](../backend/app/ingestion/curriculum.py#L165) has only `chemistry` and `physics` readers. If the document file is present, another `format` value raises `KeyError`. The default `chemistry` reader looks for IX-X headings and chapters 1 to 16, so on an XI-XII document it would probably import nothing, without an error (**Not verified** on a real file) |
| `import-textbooks` (extract, OCR, chunk, store) | **Implemented** generically. **Not verified** on Biology or Class 11 |
| Cleaning and exercise parsing | **Partially implemented**: tuned for the current Chemistry and Physics books |
| `index`, `map` | **Implemented** generically, with the curriculum condition in A3 |
| Asking, searching or practising **Class 11** in the web app or API | **Not implemented.** The API accepts only 9 and 10 ([schemas.py](../backend/app/api/schemas.py#L6), [papers.py](../backend/app/api/routes/papers.py#L39)) and answers other values with a validation error. The frontend type is `9 \| 10` |
| `extract-paper --class 11` | **Fails**: [cli.py](../backend/app/cli.py#L226) allows only 9 and 10 |

So today you can load a Class 11 Biology book into the database and test its retrieval from Python (A12), but a student cannot use it. See [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md) for the code changes.

**Recommendation (future):** try new content on a copy of the project with its own database (`DATABASE_URL`) and its own `DATA_DIR` setting ([config.py](../backend/app/core/config.py#L12)) before touching the working one.

### A1. Back up

Do Part H before anything else.

### A2. Prepare the file and put it in place

- Use **one PDF per book**, pages upright, complete and in order. Page through it and note missing or repeated pages.
- A page is treated as scanned, and OCRed, only when its text layer has **fewer than 80 characters and the page contains an image** ([pdf.py](../backend/app/ingestion/pdf.py#L41)). A scan carrying a long hidden text layer or a long text watermark (80 characters or more) is **not** OCRed; only that layer is read.
- The default OCR recognition model is an English one ([ocr.py](../backend/app/services/ocr.py#L28)). Urdu text support is **Not implemented**. Scanned formulas, subscripts and diagrams are read imperfectly.
- Password-protected PDFs: no handling in the code; behaviour **Not verified**.
- Copy the file to `data/raw/textbooks/`, with a simple descriptive name such as `biology_11_kptbb.pdf`. The catalog `file` value is relative to `data/raw` ([textbooks.py](../backend/app/ingestion/textbooks.py#L140)).
- If you have no right to redistribute the book, keep it out of any published repository (`data/raw/` is already ignored by git).

### A3. Metadata: every catalog field the code reads

All of this is in `data/curated/catalog.json`, read by [catalog.py](../backend/app/ingestion/catalog.py#L18).

**`subjects[]`, `classes[]`, `curriculum_versions[]`**

| Field | Required | Notes |
|---|---|---|
| `subjects[].code` | yes | For example `biology`. The API accepts lower-case letters and `_`, 2 to 30 characters |
| `subjects[].name`, `subjects[].is_active` | yes | `is_active: false` shows the subject as "coming later" and disabled |
| `classes[].level`, `classes[].name` | yes | For example `11`, `"Class 11"` |
| `curriculum_versions[].code`, `name` | yes | |
| `curriculum_versions[].is_default`, `effective_from_year`, `effective_to_year`, `note` | no | Every key except `code` is passed to the database model, so a misspelt key stops the import |

**Important:** exactly one curriculum should be the default. Question answering retrieves only chunks whose curriculum is the default one ([qa.py](../backend/app/services/qa.py#L204)), and `map` maps only to default-curriculum chapters. A book filed under a non-default curriculum is imported but never used to answer. The default is global, not per class or subject.

**`syllabi[]`** (chapters and learning outcomes; [catalog.py](../backend/app/ingestion/catalog.py#L37))

| Field | Required | Notes |
|---|---|---|
| `curriculum`, `subject` | yes | Codes defined above |
| `format` | no | `chemistry` (default) or `physics` |
| `document.file`, `document.title` | the `document` object, `file` and (if the file exists) `title` are needed | `url`, `publisher` optional. If the file is missing, a warning is logged and only the catalog chapters and topics are stored |
| `chapters[].class`, `number`, `title` | yes | `(curriculum, class, subject, number)` identifies a chapter |
| `chapters[].weight` | no | Stored as `weight_marks` |
| `chapters[].topics` | no | List of `[code, title]` pairs; topic mapping uses them |

A single `syllabus` object is read only if `syllabi` is absent or empty. When the document is parsed, the learning outcomes of each parsed chapter are deleted and re-inserted.

**`textbooks[]`** ([textbooks.py](../backend/app/ingestion/textbooks.py#L18))

| Field | Required | Meaning |
|---|---|---|
| `key` | yes | Permanent identifier, for example `biology-11-kptbb`. Names the OCR cache folder and begins every exercise question key |
| `class`, `subject`, `curriculum` | yes | Must exist already (run `import-catalog`), otherwise `LookupError`, raised only **after** extraction and OCR |
| `title`, `file` | yes | `file` relative to `data/raw` |
| `page_offset` | yes | PDF page number minus printed page number (A4) |
| `chapters[].number`, `start`, `end` | yes | **Printed** page numbers (A5) |
| `chapters[].title` | no | Otherwise the curriculum chapter title, otherwise `Chapter N` |
| `academic_year` | no | Edition shown in citations (max 20 characters) |
| `publisher`, `noc`, `source_url`, `license_note` | no | Stored for display and provenance |
| `provenance` | no | `official`, `third_party` or `user_supplied` (default) |
| `offset_changes[]` | no | `{from_pdf, offset}`: a different offset from that PDF page onwards |
| `transcriptions[]` | no | `{pdf_page, file}`: a typed UTF-8 text file replaces that page's text. A **missing file is ignored without a warning** |
| `exercise_answer_key.units` | no | `{"3": "abcd..."}`: chapter number to a string of answer letters, one per multiple choice question |
| `exercise_answer_key.suspect` | no | `{"3-5": "reason"}`: printed answers you doubt; the question is flagged |

Keys such as `back_matter`, `_scan_note` and `exercise_answer_key.note` are **not read** by any code.

**`extra_documents[]`** (reference files that are only listed): `file`, `kind`, `title` required; `class`, `year`, `url` optional; `subject` **defaults to `chemistry`**, so set it for other subjects. Missing files are skipped.

A shape for the new entry (values are placeholders):

```json
{
  "key": "biology-11-example",
  "class": 11,
  "subject": "biology",
  "curriculum": "NC-2006",
  "title": "Example Biology, Grade XI",
  "academic_year": "2099-00",
  "file": "textbooks/biology_11_example.pdf",
  "provenance": "user_supplied",
  "page_offset": 10,
  "chapters": [
    {"number": 1, "title": "Example chapter one", "start": 1, "end": 24},
    {"number": 2, "title": "Example chapter two", "start": 25, "end": 51}
  ]
}
```

Check which curriculum the real book follows; `NC-2006` above only illustrates the field.

### A4. Page numbers and how to find `page_offset`

PaperWise keeps two numbers per page: `pdf_page` (position in the file, first page = 1) and `printed_page` (the number printed on the paper). [`printed_page()`](../backend/app/ingestion/textbooks.py#L29) computes `printed = pdf_page - offset`. Both are stored in `textbook_pages`. Chunks and citations use **printed** numbers; the page preview looks up the matching `pdf_page` in that table ([papers.py](../backend/app/api/routes/papers.py#L159)). The numbers are never read from the page image: if your offset is wrong, every citation is wrong.

To find the offset:

1. Open the PDF in a viewer that shows the position in the file (1 for the first page).
2. Go to a page with a clearly printed number. `offset = position - printed number`. In the loaded Class 9 Chemistry book, PDF page 7 is printed page 1, so the offset is 6.
3. Repeat at the **first page of every chapter** and near the last page.
4. If the difference changes part-way, a page is missing or extra. Add `offset_changes`. The loaded Physics 9 entry's `_scan_note` gives a real case: with two printed pages missing after PDF page 71, the offset drops from 8 to 6 (`{"from_pdf": 72, "offset": 6}`).

Front matter gets zero or negative printed numbers and falls outside every chapter. If your offsets give two PDF pages the same printed number, chunking keeps only the later one and the preview picks one of them.

### A5. Chapter page ranges

Take them from the contents page, then confirm on the pages themselves. Rules enforced by [`validate_manifest`](../backend/app/ingestion/textbooks.py#L18): chapters in ascending order, `start` at least 1, `start <= end`, and no overlap. Not checked: gaps (those pages are stored but never searchable) and an `end` beyond the last page. Leave glossary, index and answer pages outside the ranges. Use the same chapter numbers as the syllabus chapters, because question mapping joins on class, subject and chapter number.

### A6. Run the import

> **Warning: these commands write to the database, `data/processed` and `data/index`.**

```powershell
.venv\Scripts\python.exe -m app.cli import-catalog                           # subjects, classes, curricula, chapters
.venv\Scripts\python.exe -m app.cli import-textbooks --key biology-11-example --workers 3
.venv\Scripts\python.exe -m app.cli index                                    # build the search indexes
.venv\Scripts\python.exe -m app.cli map                                      # topic mappings and relevance
```

Then stop and restart the server.

- `import-textbooks` without `--key` re-imports **every** book in the catalog (cached text is reused, but all chunks are replaced).
- A book whose file is not in `data/raw` is reported as skipped ([cli.py](../backend/app/cli.py#L40)).
- `ingest` runs `setup`, `import-catalog`, all textbooks, all papers, exam patterns, `index` and `map` ([cli.py](../backend/app/cli.py#L111)).
- Each book is one database transaction (extraction, storage, exercises, reviews). An error rolls back that book's database changes; the OCR cache files remain.

### A7. Text extraction, OCR and the cache

[`extract_document`](../backend/app/ingestion/pdf.py#L82):

1. Each page is handled by `extract_page`: text layer via PyMuPDF, or render at 150 DPI and OCR it. The engine is the `OCR_ENGINE` setting: `rapidocr` (default); `easyocr` and `tesseract` are optional and need extra installation.
2. OCR boxes are put in reading order by [`reading_order`](../backend/app/services/ocr.py#L110), which tries to keep columns apart. A confidence value (average over boxes) is stored for OCR pages.
3. Every page, including text-layer pages, is written to `data/processed/ocr/<key>/page_0001.json` with `pdf_page`, `text`, `extraction`, `confidence`. Files are written atomically, so an interrupted run resumes.
4. A page whose cache file exists is **never read again**. The file hash, OCR engine and resolution are not compared. A SHA-256 of the PDF is stored in `source_documents` but nothing compares it with the old one.
5. The first run may download the OCR model from Hugging Face. The README reports about 80 minutes for four scanned books on one laptop.

> **Warning:** delete `data/processed/ocr/<key>` whenever the PDF changes in any way, including inserting a page (all later cache files would be shifted). Deleting it means re-running OCR.

To correct a badly read page, type it into a text file under `data/raw` and add a `transcriptions` entry. Transcriptions are applied after the cache, so they need no cache deletion; re-run the import. The stored `extraction` becomes `transcribed`.

### A8. Cleaning, sections and chunking

`textbook_pages.text` stores the page text before cleaning. Chunking uses [`clean_page`](../backend/app/ingestion/cleaning.py#L39):

- normalises Unicode so subscript and superscript digits become plain digits;
- removes watermark and header patterns, including **any line of the form "unit N ..."** with up to 60 further characters;
- applies chemistry-specific OCR repairs ([text.py](../backend/app/services/text.py#L27)), for example capital `CI` after a letter or digit becomes `Cl`. Check Biology text for unwanted changes;
- drops lines of up to four digits or punctuation marks.

[`structure_chapter`](../backend/app/ingestion/structure.py#L54) then works one chapter at a time:

| Rule | Value or behaviour |
|---|---|
| Chunk size | target 170 words (ends at a sentence end), hard limit about 230, overlap about 30 words of whole lines |
| Section heading | a line like `3.2 Title` whose first number equals the chapter number. Books numbered otherwise get one section per chapter |
| Summary / exercise detection | only in the last 40% of a chapter's pages, by headings such as "Summary", "Key points", "Exercise", "Review exercise", "Multiple choice questions" |
| After an exercise heading | **everything to the chapter's end** is marked `exercise`, and exercise chunks are excluded from answering |
| Chapter boundaries | chunks never cross them |

A false exercise heading therefore hides part of a chapter. Check exercise chunk counts (A12).

### A9. Exercise questions

[`import_exercises`](../backend/app/ingestion/exercises.py#L136) parses end-of-chapter multiple choice, short and long questions from the stored page text. **Partially implemented**: an MCQ is kept only when options a, b, c, d are each read once in order; written items only when 15 to 600 characters long. The loaded Physics books currently have **no** exercise questions in the database (cause **Not verified**), so do not expect any from a new layout without checking. A textbook answer letter is attached only when the printed question number was read. All start as `unreviewed` (or `flagged` if listed in `suspect`). The count printed by the command is the number parsed.

### A10. Database insertion

[`store_textbook`](../backend/app/ingestion/textbooks.py#L58):

| Table | What happens |
|---|---|
| `source_documents` | Inserted or updated; identified by the `file` path |
| `textbooks` | Inserted or updated; identified by `key`. The row (and its id) is **kept** on re-import |
| `textbook_pages`, `textbook_chunks`, `textbook_chapters` | All rows of this book deleted, then re-inserted. Sections go with their chapters (database cascade). Chunks get **new ids** |
| `questions` | Exercise questions added, updated or removed by key (Part D) |

### A11. Embeddings and search indexes

There is no separate embedding step in the database: vectors are computed when an index is built.

- [`chunk_documents`](../backend/app/services/library.py#L17) turns each chunk of an **active** textbook into "chapter title > section title" plus the text, tagged with class, subject, chapter, kind and curriculum.
- [`HybridIndex`](../backend/app/services/retrieval.py#L45) embeds them with `EMBEDDING_MODEL` (default `BAAI/bge-small-en-v1.5`) and stores a FAISS (vector search library) index in `data/index/textbook_chunks.faiss` with `textbook_chunks.json`. Questions get `questions.faiss` and `questions.json`.
- The `.json` file holds a **fingerprint** (hash of model name, ids and texts). If it matches, the saved vectors are reused; otherwise **all** documents are embedded again. There is no incremental update.
- The keyword index (BM25, word-overlap ranking) is built in memory every time and not saved.
- `index` builds both ([cli.py](../backend/app/cli.py#L93)). They are also built lazily on first use, but a server that has already loaded them does not notice outside changes. **Restart it.** Otherwise new content is missing from search and the trends page can fail, because [analytics.py](../backend/app/services/analytics.py#L56) asks the old index for new question ids.
- The 230-word limit is intended to fit the model's 512-token limit ([structure.py](../backend/app/ingestion/structure.py#L8)). Whether long biological terms stay within it is **Not verified**.

`map` ([mapping.py](../backend/app/ingestion/mapping.py#L26)) then links each question to a curriculum chapter and topic and sets its relevance. A question without a relevance row never appears in practice or mock exams. Its similarity thresholds were calibrated for the current model and books.

### A12. Verify extraction and retrieval

Read-only SQL, from the project root. The first line makes the session read-only. Replace the key.

```powershell
$env:PGOPTIONS='-c default_transaction_read_only=on'
$psql = '.\.pg\pgsql\bin\psql.exe'
$db = @('-h','127.0.0.1','-p','5433','-U','paperwise','-d','paperwise')

# Chunks per chapter; look for zero chunks or unusually many exercise chunks
& $psql @db -c "select c.number, c.start_page, c.end_page, count(k.id) chunks, count(k.id) filter (where k.kind='exercise') exercise from textbook_chapters c join textbooks t on t.id=c.textbook_id left join textbook_chunks k on k.chapter_id=c.id where t.key='biology-11-example' group by c.id order by c.number"

# Page mapping and the start of each chapter's first page; compare with the PDF
& $psql @db -c "select c.number, p.pdf_page, p.printed_page, p.extraction, regexp_replace(left(p.text,80), '\s+', ' ', 'g') from textbook_chapters c join textbooks t on t.id=c.textbook_id join textbook_pages p on p.textbook_id=t.id and p.printed_page=c.start_page where t.key='biology-11-example' order by c.number"

# Worst OCR pages
& $psql @db -c "select p.pdf_page, p.printed_page, round(p.confidence::numeric,3), length(p.text) from textbook_pages p join textbooks t on t.id=p.textbook_id where t.key='biology-11-example' order by p.confidence nulls last limit 15"

Remove-Item Env:PGOPTIONS   # otherwise later commands in this window stay read-only
```

`.venv\Scripts\python.exe -m app.cli status` prints counts and changes nothing.

**Retrieval check that writes nothing.** `Library(persist=False)` builds the index in memory only. It works for Class 11 although the API does not. It embeds every chunk of every active book, so it is slow: a test run with a Class 9 Chemistry question worked and took more than three minutes on this machine. Set `$env:PGOPTIONS` as above if you want the database session read-only too. From `backend`, start `.venv\Scripts\python.exe`, paste this, and press Enter on an empty line:

```python
from app.db.session import session_scope
from app.services.library import Library
from app.services.citations import chunk_citations

with session_scope() as s:
    index = Library(persist=False).chunks(s)
    hits = index.search("YOUR QUESTION", k=5, where=lambda d: d["class"] == 11
                        and d["subject"] == "biology" and d["kind"] != "exercise")
    for c in chunk_citations(s, [h.id for h in hits]):
        print(c["chapter_number"], c["page_start"], c["page_end"], c["excerpt"][:100])
```

This filter does not check the curriculum, but the app does (A3), so also confirm the book's curriculum is the default.

**Visual check** (classes the API serves, and the page-image route for any imported book): with the server running, open `http://127.0.0.1:8000/api/textbooks/<textbook id>/pages/<printed page>/image` and compare the printed number on the picture.

**Evaluation sets** (`data/curated/eval/`, read by [evaluate.py](../backend/app/evaluate.py#L29)):

| File | Case fields |
|---|---|
| `retrieval.json` | `class`, `subject` (default chemistry), `question`, `pages` (printed pages that answer it) |
| `out_of_scope.json` | `class`, `question` (subject defaults to chemistry) |
| `numerical.json` | `question`, `answers` |
| `matching.json` | `a`, `b`, `label` |

Each file is `{"cases": [...]}` and all four must exist. For a new book, add retrieval cases whose pages you found by reading the book, not by asking the search. Note that `out_of_scope.json` contains a biology question as an off-subject example for Chemistry.

> **Warning:** `.venv\Scripts\python.exe -m app.cli evaluate` overwrites `data/processed/evaluation_report.json`, may rewrite index files and may download a reranker model. Copy the old report first if you want to compare. Do not add `--llm` unless you mean to call your AI provider.

The result is a score across all books; read the `misses` list in the report for your cases. The target is the right page in the top three for at least 85% of cases.

---

## Part B. Adding past papers each year

### B1. Draft with `extract-paper` (optional)

> **Warning:** copies files into `data/raw/past_papers`, writes a draft, and may write the OCR cache and index files.

```powershell
.venv\Scripts\python.exe -m app.cli extract-paper C:\papers\obj.pdf C:\papers\subj.pdf --class 9 --subject chemistry --year 2099 --exam-type annual --source-url "https://example.org/page"
```

Arguments ([cli.py](../backend/app/cli.py#L224)): one or more files (PDF, JPEG, PNG, WebP); `--class` 9 or 10 (required); `--subject` (default `chemistry`); `--year` (required); `--exam-type` `annual` (default), `supplementary` or `unspecified`; `--source-url`.

What [`extract_paper`](../backend/app/ingestion/paper_extractor.py#L120) does:

- Reads all files in the order given. Give the objective sheet first.
- Needs visible `SECTION A/B/C` headings.
- **Silently drops** any multiple choice question whose four options A to D were not all read. Count the questions against the original.
- Leaves MCQ answers empty, sets every short question to 4 marks, may leave long-part marks as `null`.
- Suggests each chapter from the closest textbook passage; `0` means none was found (for example, no book loaded for that subject).
- Copies files to `data/raw/past_papers/<subject>_<class>_<year>_<type>_<n>.<ext>` and writes `data/curated/papers/drafts/<subject>_<class>_<year>_<type>.json`.

Cautions:

- PDF text is cached in `data/processed/ocr/paper-<input file name without extension>`. Give each new PDF a unique name, or delete that folder.
- If a target copy already exists, the command stops (earlier files in the list may already have been copied). If you instead pass the stored copies as input, it runs again and **overwrites the draft, including your edits**.
- WebP is accepted here, but the document viewer serves only PDF, JPEG and PNG ([papers.py](../backend/app/api/routes/papers.py#L19)). Convert WebP files first.

The importer reads only `data/curated/papers/*.json`, not the `drafts` subfolder.

### B2. Check by hand

- [ ] Every question present, once, with the printed number; no two items with the same number in a section.
- [ ] Wording, formulas, signs, units and all options match the original.
- [ ] Chapter numbers correct (no `0`).
- [ ] Marks correct, no `null` where the paper prints marks.
- [ ] Long parts have the right question number (the parser writes `?` if it could not read it) and part letter.
- [ ] `year`, `exam_type`, `paper_code`, `note`, `scans`, `source_site` correct; draft note replaced.
- [ ] `answer_source` set honestly (B4).
- [ ] `curriculum` set if the paper does not belong to `NC-2006`.

### B3. JSON format (fake example)

All values below are invented. `scans` files must exist under `data/raw`.

```json
{
  "class": 9,
  "subject": "chemistry",
  "source_site": "example.org",
  "answer_source": "unofficial_web",
  "papers": [
    {
      "year": 2099,
      "exam_type": "annual",
      "paper_code": "FAKE-01",
      "curriculum": "NC-2006",
      "note": "Invented example.",
      "scans": [
        {"file": "past_papers/chemistry_9_2099_annual_1.pdf", "url": "https://example.org/obj"},
        {"file": "past_papers/chemistry_9_2099_annual_2.pdf", "url": "https://example.org/subj"}
      ],
      "mcq": [
        [1, 5, "Invented question one?", ["Red", "Blue", "Green", "Black"], "B", null],
        [2, 6, "Invented question two?", ["One", "Two", "Three", "Four"], "C", "A", "The marked bubble looks wrong."]
      ],
      "short": [
        ["1", 5, 4, "Invented short question."]
      ],
      "long": [
        ["2", "a", 6, 4, "Invented long question, part a."],
        ["2", "b", 6, 3, "Invented long question, part b."]
      ]
    }
  ]
}
```

| List | Items, in order |
|---|---|
| `mcq` | number, chapter, text, `[A,B,C,D]`, answer or `null`, mark seen on scan or `null`, then optional notes. All six first items are required |
| `short` | number, chapter, marks, text (exactly four) |
| `long` | question number, part, chapter, marks, text (exactly five) |

A note, or a scan mark that differs from the answer, **flags** the question and keeps it out of normal practice. Validation ([`validate_question`](../backend/app/ingestion/papers.py#L27)) checks only: non-empty text, four distinct options, answer A to D or `null`, and rubric marks not exceeding question marks plus one. Chapter numbers, duplicate numbers and existence of files are **not** checked. All paper files import in one transaction: one bad file cancels the whole run.

**Scans and document ids.** Each scan becomes a `source_documents` row identified by its path (missing files are accepted and shown as unavailable). `past_papers.document_ids` lists those row ids in `scans` order. The question card opens the **first** for Section A and the **last** for other sections ([documents.ts](../frontend/src/components/documents.ts)), so put the objective sheet first; middle files are not linked from questions. The ids are database numbers and differ between installations. A title says "objective" or "subjective" only if the file path contains that word, otherwise "full paper".

**Official model papers** use a different shape, chosen when the file has a top-level `paper` key ([`import_model_file`](../backend/app/ingestion/papers.py#L141)): `paper` with `year`, `exam_type`, `label`, `paper_pdf`, `paper_url`, `scheme_pdf`, `scheme_url` (optional `curriculum`); `mcq` items `[number, chapter, text, options, answer, optional note]`; `written` objects with `section`, `q`, `part`, `chapter`, `marks`, `text`, `rubric` (`[marks, label, expected]` lists) and optional `numeric`, `self_mark`, `flagged`, `scheme_note`. Use this shape only with a real official marking scheme: its answers are labelled `official_marking_scheme`.

### B4. Answer keys

| Kind | Where the answer comes from |
|---|---|
| Past paper | The `mcq` answer field. Label via top-level `answer_source`, which **defaults to `unofficial_ai`** even if you typed the answers yourself. Values listed in [models.py](../backend/app/db/models.py#L219): `official_marking_scheme`, `textbook_answer_key`, `unofficial_ai`, `unofficial_web`, `teacher_review`, `ai_generated`, `none` |
| Model paper | Official marking scheme, including written rubrics |
| Textbook exercise | `exercise_answer_key` in the catalog |

An MCQ without an answer is not used in normal practice.

### B5. `reviews.json`

`data/curated/reviews.json` holds decisions that survive re-imports and database rebuilds ([reviews.py](../backend/app/ingestion/reviews.py#L41)):

```json
{"decisions": [
  {"key": "chemistry-9-2099-annual-A-2", "decision": "approve", "answer": "C", "note": "Reason shown to students."}
]}
```

| Field | Meaning |
|---|---|
| `decision` | `approve` (verified), `reject`, `hold` (flagged), `release` (usable, not marked as checked) |
| `answer` | New MCQ answer. Source becomes `teacher_review` (`unofficial_ai` for release) unless `keep_source` is true |
| `also_accept` | Other correct letters |
| `points` | `[{"index": 0, "expected": "..."}]` corrections to a marking scheme |
| `note` | Replaces the question's answer note |

The whole file is applied after every textbook import and paper import. Unknown keys are counted as `missing`, not reported individually. One invalid entry (bad decision, approving an MCQ with no answer, a missing marking point) raises an error and **rolls back the import that was running**. Do not put personal names in a file you might share.

The `review` command ([cli.py](../backend/app/cli.py#L134)) changes **only the database**. `review list` and `review show <id>` are read-only; `approve`, `reject`, `set` and `apply` write. An approval or rejection survives re-import but not a database rebuild, a `reviews.json` entry for the same key overrides it, and relevance set with `--relevance` is stored nowhere else.

### B6. Import

Move the checked file from `drafts` to `data/curated/papers/`, then:

> **Warning: writes to the database and index files.**

```powershell
.venv\Scripts\python.exe -m app.cli import-papers   # all files, then reviews.json
.venv\Scripts\python.exe -m app.cli index
.venv\Scripts\python.exe -m app.cli map
```

Restart the server. Verify (read-only; set `$psql` and `$db` as in A12):

```powershell
& $psql @db -c "select q.question_type, q.review_status, r.status, count(*) from questions q join past_papers p on p.id=q.past_paper_id left join question_relevance r on r.question_id=q.id where p.key='chemistry-9-2099-annual' group by 1,2,3 order by 1,2,3"
```

---

## Part C. Replacing a textbook with a newer edition

Choose first:

| Choice | Effect |
|---|---|
| **Same `key`** (replace) | The book row is reused; old pages and chunks are removed. Exercise keys may now point to different questions |
| **New `key`** (new book) | The old book **stays active**, so both editions are searched together. There is no command to retire it (Part F). Exercise questions exist twice |

### Procedure (same key)

> **Warning: deletes cached text and replaces database content. Back up first.**

1. Back up (Part H). Keep the old PDF under another name outside the catalog path.
2. Save the new PDF and set `file`.
3. Delete `data/processed/ocr/<key>`.
4. In the catalog redo `page_offset`, `offset_changes`, every chapter range and number, `academic_year`, `noc`, `source_url`, `provenance`.
5. Remove old `transcriptions` entries (otherwise old typed pages overwrite new ones).
6. Remove or re-transcribe `exercise_answer_key`.
7. Check `reviews.json` entries and database-reviewed exercise questions for this book (query in Part D). Remove or update stale ones.
8. Run `import-catalog` (if chapters changed), `import-textbooks --key <key>`, `index`, `map`; restart the server.
9. Update page numbers in `retrieval.json`, then verify (A12).

### What is and is not regenerated

| Item | After re-import |
|---|---|
| Pages, chapters, sections, chunks | **Automatic**: deleted and rebuilt, new ids |
| Unreviewed and flagged exercise questions | **Automatic**: same key is overwritten in place (same id); keys no longer found are **deleted**, with their mappings, relevance, marking schemes and mock-exam entries |
| `source_documents` row | Updated; if the file path changed, a new row is added and the old one remains |
| Index files and vectors | Rebuilt by `index` (or lazily). A running server needs a restart |
| Topic mappings and relevance | Refreshed by `map`, **except** rows marked as manually reviewed |
| **OCR cache** | **Not** regenerated: delete it |
| **Transcriptions**, **offsets**, chapter ranges | **Not** updated: edit the catalog |
| **Exercise answer key** | **Not** updated: old letters attach to new questions |
| **Verified or rejected exercise questions** | **Not** touched, even if the new book's question with that number differs; that new question is then not imported. Also kept if the number disappeared |
| `reviews.json` | Applied again by key. If a `release` or `approve` entry hits an MCQ that now has no answer and gives none, the import fails and rolls back |
| `also_accepted` on a question without a review entry | Not cleared by the exercise import |
| AI-generated questions for this book | Kept unchanged; their stored passage id and page refer to the old book |
| **Evaluation page numbers** | **Not** updated; scores become meaningless until you fix them |
| **Chat history citations** (in the browser) | Keep old excerpt and page numbers; "View page" shows that printed number in the **new** scan. Browsers may cache page images for a day ([papers.py](../backend/app/api/routes/papers.py#L128)) |
| Bookmarks, revision lists, attempts (browser) | Refer to question keys and hold old copies of text; the same key may now be another question |
| **Mock exams** | Saved exams point to question ids on the server: updated questions change under them, deleted ones disappear from the server copy, while the browser keeps its old copy. Exam patterns are unaffected |
| Curriculum chapters and outcomes | Changed only by `import-catalog` |

The README's replacement steps cover the cache, offsets and transcriptions, but not the answer key, restarting the server, evaluation pages or reused exercise numbers.

### Do a textbook's questions survive re-import?

**Yes**, because the `textbooks` row is kept and only its pages and chapters are deleted ([textbooks.py](../backend/app/ingestion/textbooks.py#L82); tested in [test_database.py](../backend/tests/test_database.py#L51)). Deleting the textbook row itself would delete its exercise and AI-generated questions (database cascade). Survival is by key, with the limits in the table above.

---

## Part D. Question keys, duplicates and collisions

### How keys are built

| Source | Key | Code |
|---|---|---|
| Past paper | `{subject}-{class}-{year}-{exam_type}-A-{number}`, `...-B-{number}`, `...-C-{number}{part}` | [papers.py](../backend/app/ingestion/papers.py#L107) |
| Model paper | `{subject}-{class}-{year}-model-A-{number}`, `...-{section}-{q}-{part}` | [papers.py](../backend/app/ingestion/papers.py#L149) |
| Textbook exercise | `{textbook key}-ex-{chapter}-{mcq\|short\|long}-{number}` | [exercises.py](../backend/app/ingestion/exercises.py#L155) |
| AI-generated | `ai-` plus 20 characters of a hash of class, chapter and text | [generation.py](../backend/app/services/generation.py#L114) |

`questions.key` is unique and imports are "upsert by key" (update if present, otherwise insert; [common.py](../backend/app/ingestion/common.py#L19)). The JSON file name plays no part.

Reviewed exercise questions of a book (read-only):

```powershell
& $psql @db -c "select q.key, q.review_status from questions q join textbooks t on t.id=q.textbook_id where t.key='chemistry-10-kptbb' and q.review_status in ('verified','rejected') order by 1"
```

### What happens to duplicates and changes

| Situation | Result |
|---|---|
| Same file imported again | Rows updated; ids kept |
| Same number twice in one paper section | The later one **silently overwrites** the earlier; the printed count includes both |
| Two files, or two papers, with the same subject, class, year and exam type (for example two groups) | One paper row; same numbers overwritten (files are read in name order), the rest merged. `paper_code` does not separate them |
| A backup copy such as `x copy.json` left in `papers/` | Imported too; the later name wins. Keep copies elsewhere |
| JSON file renamed | No effect |
| `year`, `exam_type`, subject or class edited | New paper and questions are created; the **old ones remain** |
| Question removed or renumbered in the JSON | The old row **remains** (paper import never deletes) |
| Rubric removed from the JSON | The old marking scheme remains |
| Scan file renamed | New document row; the old row remains |
| Text or options changed for a verified or rejected question | Text and options **are updated**, status and answer are kept ([papers.py](../backend/app/ingestion/papers.py#L46)). If options were reordered, the kept letter is wrong |
| Same real question in different years | Stored separately; grouped as repeated on the trends page; practice avoids identical wording within a session |
| Duplicate exercise number in a chapter | The first parsed wins |
| Textbook key renamed in the catalog | A second book; old one stays active; old review keys no longer match |
| Same PDF under two keys | Both searched; duplicate passages |

**Recommendation (future):** reject duplicate keys during import, include a paper code or group in the key, and report database questions that no longer exist in any file.

---

## Part E. Outdated papers and curriculum relevance

Do not delete an old paper only because the syllabus changed. Each question has a relevance status per curriculum: `current`, `modified`, `moved`, `out_of_syllabus`, `needs_review` ([models.py](../backend/app/db/models.py#L12)).

| Feature | Effect of `out_of_syllabus` or `needs_review` |
|---|---|
| Practice and mock exams | Excluded ([`eligible_query`](../backend/app/services/question_views.py#L47)); `needs_review` is included only if unchecked questions are requested |
| Past-paper search, related questions, questions under an answer, trends | **Still shown**; these filter on review status or source, not relevance |

- `map` assigns only `current` or `needs_review`, by chapter number and textbook support. It never decides `out_of_syllabus`.
- To set it, per question: `.venv\Scripts\python.exe -m app.cli review set <id> --relevance out_of_syllabus --note "reason"` (**writes**). Manual rows are not overwritten by `map`, and are lost if the database is rebuilt.
- There is no bulk or year-wide setting (**Not implemented**).
- A reviewed row also blocks `map` from refreshing that question's topic mapping.
- For a new curriculum version see [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md). Chapter renumbering has no translation table.

---

## Part F. Removing content

**Not implemented.** The parser in [cli.py](../backend/app/cli.py#L208) defines `setup`, `import-catalog`, `import-textbooks`, `import-papers`, `import-templates`, `extract-paper`, `index`, `map`, `ingest`, `status`, `review`, `evaluate` and `serve`. None removes content, and the API has no delete route. Removing a catalog entry or JSON file leaves the database rows in place. Options:

| Goal | Method |
|---|---|
| Hide questions | `review reject <id>` or a `reject` entry in `reviews.json`, then `index` and restart. Excluded from practice, search and trends, but a saved list that asks for the key still receives it ([papers.py](../backend/app/api/routes/papers.py#L55)) |
| Retire a textbook but keep it | Set `textbooks.is_active` to false by SQL. No command sets it, and re-import does not change it. It leaves search, answering and the book list; **its questions stay**, and page images still work |
| Delete permanently | SQL, below |

> **Danger: permanent deletion. Back up first, stop the server, and take the entry out of `catalog.json` or the file out of `data/curated/papers`, otherwise the next import recreates it. These statements are derived from the schema and were not run.**

```sql
BEGIN;
-- One past paper: also deletes its questions, schemes, mappings, relevance and mock-exam entries
DELETE FROM past_papers WHERE key = 'chemistry-9-2099-annual';
-- A textbook: also deletes pages, chapters, chunks, exercise and AI questions
-- DELETE FROM textbooks WHERE key = 'biology-11-example';
-- Check the reported row counts, then COMMIT; or ROLLBACK;
```

`source_documents` rows are not removed by these cascades; they stay listed until deleted separately, and the database refuses to delete one that is still referenced. After deleting, run `index`, restart, and remove `reviews.json` entries and evaluation cases that referred to the content. Files in `data/raw` and cache folders are never deleted by the application.

---

## Part G. Verification checklist

- [ ] Backup made and its location noted.
- [ ] Old OCR cache folder removed if a PDF changed.
- [ ] `import-catalog` ran without a missing-document warning you did not expect.
- [ ] Import output shows a sensible passage and exercise count, nothing "Skipped".
- [ ] Every chapter has chunks; exercise chunks are a small share.
- [ ] Printed page numbers match the PDF at each chapter start and at the end of the book.
- [ ] Low-confidence pages read and transcribed where needed.
- [ ] Exercise questions and their answers spot-checked against the page.
- [ ] Paper question counts per section match the original; no unexpected `flagged` or `needs_review`.
- [ ] `index` and `map` run; server restarted.
- [ ] Original scans open from a question card.
- [ ] Retrieval questions return the right pages; evaluation pages updated.
- [ ] Optional: `.venv\Scripts\python.exe -m pytest -m corpus` in `backend` checks the real database inside a transaction that is rolled back ([test_corpus.py](../backend/tests/test_corpus.py)). Several of its tests expect exactly the current Chemistry and Physics content, and it may write index files.

---

## Part H. Backup and rollback

There is no backup command in the application (**Not implemented**). The commands below use the bundled PostgreSQL tools and were **not run** while writing this document. Run them from the project root, with the server stopped and the database running.

### Backup

```powershell
$stamp  = Get-Date -Format 'yyyyMMdd-HHmm'
$backup = "..\PaperWise-backups\$stamp"                    # outside the project
New-Item -ItemType Directory -Force $backup | Out-Null
& .\.pg\pgsql\bin\pg_dump.exe -h 127.0.0.1 -p 5433 -U paperwise -Fc -f "$backup\paperwise.dump" paperwise
Copy-Item -Recurse data\curated, data\processed, data\index $backup
Copy-Item -Recurse data\raw $backup                        # large; needed if you will change source files
```

Check that `$LASTEXITCODE` was 0 after `pg_dump` and that the dump file is not empty. Student progress lives in the browser: export it from the Progress page.

### Rollback

> **Danger: overwrites the current database and files.** Everything written after the backup is lost, including mock exams and generated questions.

1. Stop the server.
2. Put the files back. Move the damaged folder aside first, so that newly added files do not survive in it. Example for curated data:

```powershell
$backup = "..\PaperWise-backups\<stamp>"
Move-Item data\curated "$backup\curated.broken"      # keep it outside the project
Copy-Item -Recurse "$backup\curated" data\curated
```

Do the same for the OCR cache (`data\processed`) and, if changed, `data\raw`.

3. Restore the database:

```powershell
& .\.pg\pgsql\bin\pg_restore.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise --clean --if-exists --single-transaction "$backup\paperwise.dump"
```

4. From `backend` run `.venv\Scripts\python.exe -m app.cli index`, start the server and verify (Part G).

If only one import went wrong, restoring the catalog or paper files and re-importing is **not** a full rollback: imports do not delete added papers or questions. Restore the database.

## Files to explore

1. [cli.py](../backend/app/cli.py): the commands and their order.
2. [textbooks.py](../backend/app/ingestion/textbooks.py): manifest, page numbers, storage.
3. [pdf.py](../backend/app/ingestion/pdf.py): extraction and the cache.
4. [structure.py](../backend/app/ingestion/structure.py) and [cleaning.py](../backend/app/ingestion/cleaning.py): chunking.
5. [exercises.py](../backend/app/ingestion/exercises.py): exercise keys and stale deletion.
6. [papers.py](../backend/app/ingestion/papers.py) and [reviews.py](../backend/app/ingestion/reviews.py): paper import and decisions.
7. [paper_extractor.py](../backend/app/ingestion/paper_extractor.py): drafts.
8. [library.py](../backend/app/services/library.py) and [retrieval.py](../backend/app/services/retrieval.py): indexes.

## Practice exercise

Without changing anything: the Physics 9 entry has `page_offset` 8 and transcriptions for PDF pages 72 and 73. Predict the printed page numbers and extraction methods of PDF pages 71 to 74, then check in the database. Why would pointing this entry at the 270-page original scan, with nothing else changed, be wrong?

```powershell
$env:PGOPTIONS='-c default_transaction_read_only=on'
& .\.pg\pgsql\bin\psql.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c "select p.pdf_page, p.printed_page, p.extraction from textbook_pages p join textbooks t on t.id=p.textbook_id where t.key='physics-9-kptbb' and p.pdf_page between 71 and 74 order by 1"
Remove-Item Env:PGOPTIONS
```

<details><summary>Answer</summary>

PDF 71 is printed 63 (OCR), 72 is printed 64 (`transcribed`), 73 is printed 65 (`transcribed`), 74 is printed 66 (OCR).

The original scan lacks printed pages 64 and 65. With offset 8 throughout, every page from PDF 72 onwards would be labelled two pages too low, so `offset_changes` (`from_pdf` 72, `offset` 6) would be needed. The transcription entries would have to be removed, or they would replace two real, different pages with the typed text. And the OCR cache folder would have to be deleted, because it is matched by page position and would otherwise supply the text of the 272-page file.

</details>
