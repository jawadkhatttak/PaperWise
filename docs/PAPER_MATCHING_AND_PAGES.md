# Past-paper matching, page references and document previews

**What this document covers:** two parts of PaperWise. Part A explains how it finds repeated, similar
and related past-paper questions, with every threshold and limit. Part B explains how original files
are stored, how textbook page numbers survive from the scan to a citation, and how pages are shown in
the browser. Everything was read from the code on disk. Statements marked **Not verified** were not
checked by running anything. Related documents: [RAG_AND_AI.md](RAG_AND_AI.md) (embeddings,
retrieval, prompts), [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md) (tables),
[CONTENT_INGESTION.md](CONTENT_INGESTION.md) (adding books and papers).

Terms used throughout:

| Term | Meaning here |
|---|---|
| Embedding | A list of numbers for a text, made by the model `BAAI/bge-small-en-v1.5` (setting `embedding_model`) |
| Semantic similarity (`dense`) | Cosine similarity of two embeddings. Higher means closer in meaning |
| BM25 | A keyword score that favours rare words shared with the query |
| Token | A lower-cased, lightly stemmed word with stop words removed ([`tokens`](../backend/app/services/text.py#L52)) |
| Core words | The set of tokens minus instruction words such as "calculate" or "differentiate" ([`core_words`](../backend/app/services/text.py#L60)) |
| Entities | Numbers and chemical formulae found by two regular expressions ([`entities`](../backend/app/services/text.py#L66)) |

---

# Part A: past-paper question matching

## A1. Is there exact matching?

**Not implemented.** No search, "related" or "repeated" feature compares question strings for
equality. The label **Repeated** is a rule on *word sets*, numbers and formulae, plus (sometimes)
semantic similarity. Word order, punctuation, stop words and instruction words are ignored.

The only text-equality checks near this area serve other purposes: practice avoids showing the same
lower-cased wording twice in one session ([practice.py](../backend/app/services/practice.py)), and
saved lists look questions up by their stable `key`.

| Idea | How it is implemented |
|---|---|
| "Repeated" (closest to exact) | Same entities **and** high core-word overlap |
| "Similar" | High semantic similarity, or medium similarity with half the words shared |
| "Related" | A looser mix of meaning, share of searched words, and words appearing close together |

## A2. The pieces

```mermaid
flowchart TD
    DB[("PostgreSQL: questions")] -->|"question_documents(): all not rejected"| IDX["questions index: FAISS vectors + BM25"]
    Q["Search text or a question"] --> IDX
    META["Metadata filter: class, subject, source_type, chapter"] --> IDX
    IDX -->|"candidate ids and dense score"| LOAD["SELECT those ids: base_query()"]
    LOAD --> REL["relation(): words, entities, similarity"]
    REL --> EXTRA["Caller rules: named, share, thresholds, caps"]
    EXTRA --> VIEW["public_question(): year, section, number, document_ids"]
    DB -->|"direct query, past papers"| AN["analytics(): repeated_groups()"]
    IDX -->|"stored vectors only"| AN
    AN --> VIEW
```

### The question index

[`question_documents`](../backend/app/services/library.py#L54) loads every question whose
`review_status` is not `rejected` (all sources, including textbook exercises and AI-generated ones).
The indexed text is the question plus its MCQ options
([`question_search_text`](../backend/app/services/library.py#L50)). Each entry carries `class`,
`subject`, `chapter` (this is `original_chapter`), `source_type` and `type`.

[`HybridIndex.search`](../backend/app/services/retrieval.py#L93):

1. Applies the metadata filter **first**, so the limits below count only allowed questions.
2. Ranks by semantic similarity (FAISS `IndexFlatIP`, an exact comparison with every vector). The
   query gets the BGE query prefix ([embeddings.py](../backend/app/services/embeddings.py)).
3. Ranks by BM25, keeping scores above 0. Word rarity is computed over the whole question index, not
   only the filtered class and subject.
4. Takes the top `candidates=40` of each ranking and merges them by *reciprocal rank fusion*
   (each list adds `1 / (60 + position)`; `RRF_K = 60`).
5. Returns the first `k`. `mode="dense"` skips BM25, so it can return **at most 40**, whatever `k` is.

No reranker is used for questions. The index is built on first use, held in memory and saved in
`data/index/`; the vectors are rebuilt when a fingerprint of model name, ids and texts changes.

## A3. `relation()`: the shared classifier

[`relation`](../backend/app/services/question_search.py#L48) receives the query text, the candidate's
**question text without options**, and a similarity. `shared` is the Jaccard overlap of the two
core-word sets (common words divided by all words,
[`overlap`](../backend/app/services/question_search.py#L43)).

| Label | Rule (checked in this order) |
|---|---|
| `repeated` | entities identical **and** (`shared >= 0.75`, or `similarity >= 0.93` and `shared >= 0.6`) |
| `similar` | `similarity >= 0.85`, or (`shared >= 0.5` and `similarity >= 0.75`) |
| `related` | `similarity >= 0.74`, or (`same_chapter` and `similarity >= 0.68`) |
| none | otherwise |

Notes:

- With `shared >= 0.75` and equal entities, **similarity is not consulted at all**.
- Two texts with no numbers or formulae have equal (empty) entity sets.
- No caller passes `same_chapter`, so the `0.68` same-chapter branch never runs.

## A4. The four features that use it

| Feature | Function | Sources | How candidates are found | Cap |
|---|---|---|---|---|
| Past Papers search | [`search_questions`](../backend/app/services/question_search.py#L93) | past + model (model optional) | hybrid, `k=60` | 20 repeated, 15 similar, 30 related |
| Questions under an Ask AI answer | [`close_questions`](../backend/app/services/question_search.py#L113) | past + model | hybrid, `k=60` | 6 in total |
| "Find repeats and related" | [`related_to`](../backend/app/services/question_search.py#L133) | past + model | dense only, effectively 40 | all repeats, 8 similar, 8 related |
| Trends: appeared more than once | [`repeated_groups`](../backend/app/services/question_search.py#L158) | past (model optional) | direct database query, every pair compared | 50 groups |

Which technique is used where:

| Use | Semantic similarity | Keywords | Metadata filter | Direct database query |
|---|---|---|---|---|
| Search | yes | BM25 + word rules | class, subject, source, chapter | loads the candidate ids |
| Under an answer | yes | BM25 + word rules | class, subject, source | loads the candidate ids |
| Related to one question | yes | `relation()` words only | class, subject, source | loads question and candidates |
| Repeated groups | yes (stored vectors) | `relation()` words only | none (index not searched) | class, subject, source, not rejected |
| Marking scheme under an answer | yes | none | class, subject, model paper | loads the row and scheme |
| Paper list, one paper's questions, saved keys | no | no | no | yes, only this |
| Past-paper practice | no | no | no | yes, then Python filters by year and chapter |

### A4.1 Search (`GET /api/questions/search`)

Route: [papers.py](../backend/app/api/routes/papers.py#L37). `q` is 3 to 1000 characters,
`class_level` 9 or 10, `subject` defaults to `chemistry`, `chapter` optional, `include_model`
defaults to true.

For each candidate, [`_matches`](../backend/app/services/question_search.py#L66) computes:

- `kind` = `relation(query, question text, dense)`.
- `topic_words`: core words of the query minus "type" and "kind" (and "work" in "how does ... work").
- `share`: fraction of the topic words found in the question or its options.
- `named`: [`mentions`](../backend/app/services/question_search.py#L34) is true when there are 1 to 4
  topic words and all appear within a window of (number of words + 1) tokens of the question text.
- `rank = dense + 0.15 * share + 0.1 * named`, used to order results.

`repeated` and `similar` are kept as classified. Every other candidate's label is **recomputed**; it
is `related` if any of these holds, otherwise dropped:

| Condition | Constant |
|---|---|
| `named` | |
| `share == 1` | |
| `dense >= 0.72` | `RELATED_MEANING` |
| `share >= 0.5` and `dense >= 0.60` | `PARTLY` |

A result beyond its group's cap (`MOST_SHOWN`) is discarded, not moved down a group. The page shows
10 at a time, filling Repeated first, then Similar, then Related
([PastPapers.tsx](../frontend/src/pages/PastPapers.tsx#L20)).

### A4.2 Questions under an answer

[`AnswerService.answer`](../backend/app/services/qa.py#L251) always attaches `past_questions`.
[`follow_up`](../backend/app/services/qa.py#L316) attaches them only when the answer succeeded and the
newest message is itself the topic that found textbook passages.

Candidates are ordered repeated, similar, then the rest (best rank first inside each). One is "close"
if it is repeated or similar, or `named`, or `share == 1`, or `dense >= 0.74` (`CLOSE_MEANING`), or
`share >= 0.5` and `dense >= 0.68`. Rejected questions are skipped; the first 6 are returned, MCQs
included. The chapter selected on Ask AI is **not** applied here. The interface shows 3, offers the
rest, hides ones already listed earlier in the conversation, and links to
`/papers?q=...` to run the full search.

### A4.3 Related to one question (`GET /api/questions/{id}/related`)

The search query is the question plus options. The similarity used for classification is then
recomputed between the two **stored** vectors (`own @ other`). `related` results below `0.76`
(`OTHER_VERSIONS_RELATED`) are dropped. There is no chapter filter. All repeats among the candidates
are kept; similar and related stop at 8.

### A4.4 Repeated groups (Trends)

[`analytics`](../backend/app/services/analytics.py#L15) loads past-paper questions (model papers only
if `include_model`). [`repeated_groups`](../backend/app/services/question_search.py#L158) puts two
questions together only if they have the same class and subject, are both MCQ or both not MCQ, and
`relation()` says `repeated`. A question joins a group only if it repeats **every** member, which
stops chains of small changes. The first suitable group wins, so results depend on database id order.
Groups are sorted by number of distinct years, then size. Two appearances in the same year also count.

### A4.5 Marking scheme lookup

[`_scheme`](../backend/app/services/qa.py#L215) takes the 3 nearest model-paper questions (dense
only) and returns the first with similarity `>= 0.90` (`SCHEME_MATCH`) and an official scheme. It
checks neither words nor numbers.

## A5. Where year, exam type, section and number come from

They are **typed into the curated JSON files** in `data/curated/papers/` and copied by
[papers.py](../backend/app/ingestion/papers.py#L90). Nothing is detected from the file at import.

| Value | Source | Stored in |
|---|---|---|
| Year, exam type, paper code, note | the paper entry in the JSON | `past_papers` |
| Board | database default `BISE Peshawar` | `past_papers.board` |
| Section (past papers) | which list the question is in: `mcq` = A, `short` = B, `long` = C, fixed in code | `questions.section_label` |
| Section (model papers) | MCQs fixed as A; written items have a `section` field | same |
| Number | the first element of each entry; long parts become `number(part)` | `questions.question_number` |
| Chapter | a number in each entry (AI-assigned according to the JSON notes and PROJECT_STATUS) | `questions.original_chapter` |

Question keys look like `<subject>-<class>-<year>-<exam type>-<section>-<number>`.

The draft tool [`extract_paper`](../backend/app/ingestion/paper_extractor.py#L120) is different: it
reads `SECTION A/B/C` headings from OCR text, takes year and exam type from command arguments, and
writes a **draft** that the importer ignores until a person moves it.

[`public_question`](../backend/app/services/question_views.py#L73) sends these values to the browser,
where [`sourceLine`](../frontend/src/components/QuestionCard.tsx#L11) prints them. Exam types `model`
and `unspecified` are left out of that line.

## A6. Which sheet contains a question?

**Partially implemented.** A paper stores an ordered list of files, `past_papers.document_ids`, in the
order of the JSON `scans` list (model papers: question paper, then marking scheme). A question stores
**no document id**. The browser guesses in
[`paperDocuments`](../frontend/src/components/documents.ts#L6):

| Case | Files offered |
|---|---|
| Model paper | first = "original paper", others = "marking scheme" |
| One file (for example the 2025 PDFs) | that file |
| Two or more files, past paper | Section A: **first** file. Any other section: **last** file |

This works for the current 2021-2024 data because each paper lists the objective JPG first and the
subjective JPG second (checked in the database). `_scan_part`
([papers.py](../backend/app/ingestion/papers.py#L86)) only uses "objective"/"subjective" in the file
name to build the document title; it does not drive the choice.

## A7. Does a question record its page?

**No, not for past or model papers.** `questions.source_page` is empty for all 744 past and model
paper questions in the current database, and the importer never sets it. For a multi-page PDF (the
2025 papers and the model papers have 2 or 3 pages) the preview opens at page 1 and the student turns
pages.

`source_page` is filled only for textbook exercise questions (printed page where the item starts) and
AI-generated questions (first page of the cited chunk). `public_question` does not send it, so the
interface never shows it.

## A8. Failure cases visible from the logic

The five word-rule examples below were confirmed by calling `relation()` with similarity 0.0.

| Situation | Result | Why |
|---|---|---|
| Search `molarity` against "Define molarity." | **Repeated** | both reduce to `{molarity}` |
| "Define X" against "Why X?" | Repeated | "define" and "why" are stop words |
| "two examples" against "five examples" | Repeated | the words two to five are stop words and are not numbers to `entities` |
| "Convert A into B" against "Convert B into A" | Repeated | word sets ignore order |
| "Differentiate between X and Y" against "Calculate X and Y" | Repeated | instruction words are removed |
| Same wording, different number written in digits or formula | not Repeated | entities differ (intended) |
| Typo or OCR slip inside a formula or number | not Repeated | entities must match exactly, case included |

Other limits:

- **Thresholds meet different kinds of similarity.** The evaluation of `relation()`
  ([evaluate.py](../backend/app/evaluate.py#L125)) compares two plain question texts. Search compares a
  prefixed query with "question + options"; Related and Trends compare stored vectors that include
  options. How much this shifts results is **Not verified**.
- The stored evaluation report shows 80% on 20 labelled pairs, and the file describing them says the
  same pairs were used to choose the thresholds.
- Candidates outside the top 40 of both rankings are never classified.
- The chapter filter uses `original_chapter`, while the badge shows the current curriculum mapping.
  After a new curriculum these can disagree. Questions are not filtered by curriculum version.
- A marking scheme can be attached to a question with different numbers (A4.5).
- **Stale index.** A running server keeps its index until restart (AI question generation refreshes it).
  CLI commands run in another process. Until restart, newly imported questions are not found, and
  search or "related" can still list a newly rejected question (only `close_questions` re-checks).
- **Possible server error (from code, not reproduced):** `/related` for a question not in the index
  (a rejected one) reaches `index.vector(question.id)`, which raises `KeyError`. Trends can do the same
  if a question is un-rejected after the index was built. The interface does not list rejected
  questions in a freshly started server.

---

# Part B: originals, page references and previews

## B1. Where originals live

Files sit under `data/raw/` (setting `raw_dir`, [config.py](../backend/app/core/config.py)):
`textbooks/`, `past_papers/` and `official/`. `data/raw/` is excluded from git. The database stores
only a path relative to `data/raw` in `source_documents.file_path`, plus a SHA-256 checksum when the
file existed at import. The checksum is recorded but **never checked** when a file is served.

## B2. PDF page and printed page

- **PDF page:** position of the sheet in the file, counted from 1.
- **Printed page:** the number printed on the book page. Citations use this one.
- **Offset:** `PDF page - printed page`.

[`printed_page`](../backend/app/ingestion/textbooks.py#L29) applies `page_offset` from
[catalog.json](../data/curated/catalog.json), then each `offset_changes` entry whose `from_pdf` has
been reached (for scans with missing or extra sheets). Front matter gets zero or negative numbers and
is never chunked, because chunks come only from the chapters' printed ranges.

| Textbook key | `page_offset` | Other page settings |
|---|---|---|
| `chemistry-9-kptbb` | 6 | none |
| `chemistry-10-kptbb` | 5 | none |
| `physics-9-kptbb` | 8 | `transcriptions` for PDF pages 72 and 73 |
| `physics-10-kptbb` | 5 | none |

No book currently uses `offset_changes`. The Physics 9 download lacked printed pages 64 and 65; the
local PDF has them inserted. The catalog's `_scan_note` says that with the download as is, you would
add an offset change (from PDF page 72, offset 6) and remove the transcriptions.

`transcriptions` ([`apply_transcriptions`](../backend/app/ingestion/textbooks.py#L42)) replaces the
OCR text of one **PDF** page with a typed text file; those pages are stored as
`extraction = "transcribed"`. A missing text file is silently skipped; a page number outside the file
is an error. Because the entry is tied to a PDF page number, it must be revisited if the scan changes.

## B3. How text stays tied to its page

```mermaid
flowchart TD
    PDF["data/raw/textbooks/book.pdf"] -->|"extract_document(): one JSON per PDF page"| CACHE["data/processed/ocr/book key/page_NNNN.json"]
    CACHE -->|"apply_transcriptions()"| PAGES["PageText: pdf_page, text"]
    CAT["catalog.json: page_offset, offset_changes, chapters"] --> PP["printed_page()"]
    PAGES --> PP
    PP --> TP[("textbook_pages: pdf_page, printed_page, text")]
    PP -->|"clean_page(): lines per printed page"| ST["structure_chapter(): (page, line) pairs"]
    ST --> CH[("textbook_chunks: page_start, page_end (printed)")]
    CH -->|"chunk_citations()"| CIT["Citation: textbook_id, page_start, page_end"]
    CIT --> BTN["View page N button"]
    BTN -->|"GET /api/textbooks/id/pages/N/image"| LOOK["SELECT pdf_page WHERE printed_page = N"]
    TP --> LOOK
    LOOK -->|"PyMuPDF renders that sheet"| IMG["JPEG shown in an img tag"]
    PDF --> IMG
```

1. [`extract_document`](../backend/app/ingestion/pdf.py#L82) saves each page's text with its
   `pdf_page`.
2. [`store_textbook`](../backend/app/ingestion/textbooks.py#L58) writes a `TextbookPage` row with both
   numbers ([model](../backend/app/db/models.py#L153)). `textbooks.page_offset` is also stored, but the
   serving code does not read it; `offset_changes` is not stored.
3. [`structure_chapter`](../backend/app/ingestion/structure.py#L54) keeps every line as a pair
   `(printed page, line)` while building chunks (target 170 words, maximum 230, about 30 words of
   overlap).
4. A [`TextbookChunk`](../backend/app/db/models.py#L165) records `page_start` = page of its first line
   and `page_end` = page of its last line. Overlap lines keep their own page, so a chunk may start on
   the previous page. A chunk never crosses a chapter.
5. Once lines are joined, the chunk knows only the **range**, not which sentence is on which page. In
   the current database 876 of 1554 chunks span more than one page, the largest 4 pages.
6. [`chunk_citations`](../backend/app/services/citations.py#L8) copies the range from the database.
   Page numbers written by the AI model are removed from answers (`_PAGE_MENTION` in
   [qa.py](../backend/app/services/qa.py#L126)).

**Replacing a scan (caution).** The OCR cache is keyed by book key and page number, not file content.
If you replace a PDF, README says to delete `data/processed/ocr/<textbook key>` first; this
**permanently deletes** the cached OCR, which is then recomputed. Without that, old text is reused for
new sheets and citations can point at the wrong page.

## B4. Page images and path safety

All routes are in [papers.py](../backend/app/api/routes/papers.py):

| Route | Returns |
|---|---|
| `GET /api/documents` | all documents, with `available` and `format` |
| `GET /api/documents/{id}` | details plus `pages` (PDF page count; 1 for anything else) |
| `GET /api/documents/{id}/pages/{page}/image` | PDF: that sheet as JPEG. Other file: the file itself, page 1 only |
| `GET /api/documents/{id}/file` | the whole original, `inline` (the current frontend does not call it) |
| `GET /api/textbooks/{id}/pages/{page}/image` | `page` is the **printed** number, looked up in `textbook_pages` |

[`_page_image`](../backend/app/api/routes/papers.py#L122) renders with PyMuPDF at 110 dpi, JPEG
quality 80, on every request, with `Cache-Control: private, max-age=86400` (the browser may reuse it
for a day, even after the file is replaced). PyMuPDF behaviour under simultaneous requests is **Not
verified**.

Path safety:

- Clients send only numeric ids. Paths come from the database.
- [`_source_path`](../backend/app/api/routes/papers.py#L22) resolves the path and returns 404 unless it
  is a file **inside** `data/raw`. [test_api.py](../backend/tests/test_api.py) has a test for a
  `../../` path.
- Only `.pdf`, `.jpg`, `.jpeg` and `.png` are served, with `nosniff`; others get 415.
- The `available` flag ([`_document_view`](../backend/app/api/routes/papers.py#L91)) checks existence
  without the containment test. It exposes only true/false for database paths.
- `TrustedHostMiddleware` accepts only local host names ([main.py](../backend/app/main.py)). There is
  no login.

**Bug seen in the code:** `extract-paper` accepts `.webp` files
([`IMAGE_TYPES`](../backend/app/ingestion/paper_extractor.py#L20)), but `.webp` is not in
`MEDIA_TYPES`, so such an original cannot be previewed (415).

## B5. How the frontend shows them

**No PDF.js or other document viewer is used.**
[package.json](../frontend/package.json) lists no viewer library. Every page, PDF or JPG scan, is a
plain `<img>`. So there is no text selection, in-page search or zoom control.

| Component | Behaviour |
|---|---|
| [`DocumentPreview`](../frontend/src/components/DocumentPreview.tsx#L7) | fetches the page count, starts at page 1, Previous/Next buttons only when more than one page; a JPG scan is one image |
| [`DocumentToggles`](../frontend/src/components/DocumentPreview.tsx#L30) | "View original paper" / "marking scheme" links; one open at a time |
| Past Papers, Papers tab | lists each file; no View button if `available` is false |
| [`CitationCard`](../frontend/src/components/Citations.tsx#L7) | one "View page N" button for every page from `page_start` to `page_end` |
| `MockHome.tsx` | opens a pattern's specification document with the same preview |

Question cards do not check `available` beforehand; opening a missing file shows the server's "not
available on this computer" message. In `CitationCard`, **any** image load error (missing file,
server stopped) is reported as "Page N is not in this scan of the book".

## B6. How results link to pages

| Result | Link to |
|---|---|
| Textbook citation (Ask AI, answer feedback) | exact printed pages, shown inline |
| Past or model paper question | a whole **file**, opening at page 1 |
| Textbook exercise question | no original link (`document_ids` is empty) |
| AI-generated question | no original link |

There are no page deep links (URLs that open a given page), and `[S1]` markers in answer text are not
clickable. `CitationList` has an `idPrefix` for anchors that no caller passes.

Bookmarks keep a copy of the question, including `document_ids`
([Saved.tsx](../frontend/src/pages/Saved.tsx)). Those ids are database numbers: after rebuilding the
database or moving progress to another computer, a saved card could open the wrong file or none. This
follows from the code and was not reproduced.

## B7. Hiding originals of multiple choice questions

Scanned sheets may show filled answer circles.
[`documentsBeforeAnswer`](../frontend/src/components/documents.ts#L19) is used when a card has
`beforeAnswer`, which only [PracticeRunner](../frontend/src/components/PracticeRunner.tsx) sets, until
a result exists.

```mermaid
flowchart TD
    CARD["QuestionCard"] --> B{"beforeAnswer? (practice, not yet checked)"}
    B -->|"no"| PD["paperDocuments(): pick by source and section"]
    B -->|"yes"| M{"type is mcq?"}
    M -->|"yes"| NONE["No file; message: opens after you check"]
    M -->|"no, model paper"| FIRST["First file only (scheme withheld)"]
    M -->|"no, past paper"| ALL["All files kept"]
    FIRST --> PD
    ALL --> PD
    PD --> PREV["DocumentToggles then DocumentPreview"]
```

| Screen | MCQ original visible? |
|---|---|
| Practice, before checking | no |
| Practice, after checking; mock exam results | yes |
| Past Papers search and Papers tab, Ask AI, Saved | **yes, at any time** |
| Running mock exam | no original links (they appear only in results) |

- This is a **display rule only**. The API sends `document_ids` and serves any document to any local
  request.
- A written question still opens its sheet during practice. With a single-file paper that file also
  contains Section A. The notes in the 2025 JSON files say the source removed the answer bubbles; a
  future single-file scan with filled bubbles would show them. (Image contents **Not verified**.)
- PROJECT_STATUS says each question offers only the sheet it is printed on. That holds for two-sheet
  past papers; single-file PDFs open whole, and model papers also offer the marking scheme once the
  rule no longer applies.

## B8. Relationship of the records

```mermaid
erDiagram
    SOURCE_DOCUMENTS ||--o{ TEXTBOOKS : "file of"
    TEXTBOOKS ||--o{ TEXTBOOK_PAGES : "pdf_page and printed_page"
    TEXTBOOKS ||--o{ TEXTBOOK_CHUNKS : "page_start to page_end"
    SOURCE_DOCUMENTS ||--o{ PAST_PAPERS : "source_document_id"
    PAST_PAPERS }o..o{ SOURCE_DOCUMENTS : "document_ids JSON list"
    PAST_PAPERS ||--o{ QUESTIONS : "section and number, no page"
    TEXTBOOKS ||--o{ QUESTIONS : "exercise or generated, source_page"
```

`document_ids` is a JSON list, not a foreign key, so the database does not enforce it. Chunks and pages
are linked by page numbers, not by a foreign key.

If two PDF pages ever receive the same printed number (a repeated sheet, or a wrong offset change),
the text used for chunking is that of the later page, while the image route picks one row without a
defined order. The current four books have no duplicates.

## Recommendations (future, none implemented)

1. Store `document_id` and `source_page` for each paper question and open the preview there.
2. Add a true exact match on normalised full text, and reserve "Repeated" for questions rather than
   topic searches. Review the stop-word list for "why", "how" and number words.
3. Evaluate thresholds using the same text and prefix that production uses, on pairs not used for
   tuning.
4. Refresh the index when content changes; make `/related` handle a question missing from it.
5. Add `.webp` to `MEDIA_TYPES` or reject it at extraction.
6. Key the OCR cache by file checksum.

Adding a subject or class: search and previews filter by `class` and `subject`, but the API limits
`class_level` to 9-10, the default subject is `chemistry`, and `entities()` targets chemistry formulae
and numbers. Mathematics notation would need its own check. See
[ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md).

## Files to explore

1. [question_search.py](../backend/app/services/question_search.py): all matching rules.
2. [text.py](../backend/app/services/text.py): words and entities.
3. [retrieval.py](../backend/app/services/retrieval.py) and [library.py](../backend/app/services/library.py): the index.
4. [ingestion/papers.py](../backend/app/ingestion/papers.py): where paper metadata comes from.
5. [textbooks.py](../backend/app/ingestion/textbooks.py) and [structure.py](../backend/app/ingestion/structure.py): page numbers.
6. [routes/papers.py](../backend/app/api/routes/papers.py): search and page images.
7. [documents.ts](../frontend/src/components/documents.ts), [DocumentPreview.tsx](../frontend/src/components/DocumentPreview.tsx), [Citations.tsx](../frontend/src/components/Citations.tsx).

## Practice exercise

Without opening the app, predict which file "View original paper" opens for one Section B question of
the Chemistry 9, 2022 paper, and which page of the book's PDF shows printed page 64 of Physics 9. Check
with these read-only queries (PowerShell, from the project root):

```powershell
$env:PGOPTIONS='-c default_transaction_read_only=on'
& '.\.pg\pgsql\bin\psql.exe' -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c "SELECT q.key, q.section_label, q.source_page, p.document_ids FROM questions q JOIN past_papers p ON p.id = q.past_paper_id WHERE p.key = 'chemistry-9-2022-unspecified' AND q.section_label = 'B' LIMIT 1"
& '.\.pg\pgsql\bin\psql.exe' -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c "SELECT tp.pdf_page, tp.printed_page, tp.extraction FROM textbook_pages tp JOIN textbooks t ON t.id = tp.textbook_id WHERE t.key = 'physics-9-kptbb' AND tp.printed_page = 64"
```

<details><summary>Answer</summary>

The question has `section_label` B and an empty `source_page`. Its paper lists two document ids;
because the section is not A, `paperDocuments` picks the **last** one, the subjective JPG. Look it up
in `source_documents` to see the file name (ids can differ between installations).

Printed page 64 is **PDF page 72** (72 - 8 = 64), and its `extraction` is `transcribed`, because the
catalog supplies typed text for that sheet.

</details>
