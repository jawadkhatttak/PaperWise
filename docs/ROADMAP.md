# Roadmap: limitations, risks and recommended order of work

**What this document covers:** the architectural limits and risks found by reading the PaperWise code and data on disk (30 November 2026, including uncommitted changes), what to change for each one, how much work it is, and an order for doing it. The target is Mathematics, Biology, Classes 11 and 12, yearly past papers and new textbook editions. Nothing here has been changed in the application. Every item under "Change" is a **Recommendation (future)**. Bugs were found by reading code, not by running the application, and are listed separately in [Bugs found](#bugs-found). Step-by-step content procedures belong to [CONTENT_INGESTION.md](CONTENT_INGESTION.md).

**Words used.** *Index*: the in-memory search structure over textbook passages ("chunks") or questions. *Embedding*: the list of 384 numbers the model computes for a text so that similar meanings can be compared. *Migration*: a versioned script that changes database tables. *Curriculum version*: one official syllabus, for example `NC-2006`.

**Effort** (for a developer still learning this code): **small** = under a day, **medium** = days, **large** = weeks.

## What exists today

| Area | State | Notes |
|---|---|---|
| Question answering with textbook citations, follow-up chat, AI fallback | **Implemented** | [qa.py](../backend/app/services/qa.py). First measurement of answer correctness: [AI_QUALITY.md](AI_QUALITY.md). |
| Hybrid search (FAISS meaning search plus BM25 keyword search) | **Implemented** | [retrieval.py](../backend/app/services/retrieval.py). Optional reranker through `RERANKER_MODEL`. |
| Textbook import with OCR | **Implemented** | [textbooks.py](../backend/app/ingestion/textbooks.py), [pdf.py](../backend/app/ingestion/pdf.py). Command line only. |
| Past-paper search, repeats, analytics, original pages | **Implemented** | [question_search.py](../backend/app/services/question_search.py), [analytics.py](../backend/app/services/analytics.py) |
| Practice, mock exams, progress kept in the browser, export and import | **Implemented** | Mock exams assume at most two parts per long question. |
| New past papers | **Partially implemented** | `extract-paper` writes a draft; a person must check it and type the answers. |
| Human review | **Partially implemented** | `review` command and `reviews.json`. No web screen. Command-line decisions are stored only in the database. |
| Several curriculum versions | **Partially implemented** | Tables allow it; one global default, and mapping by chapter number. |
| More subjects | **Partially implemented** | Tables are generic; syllabus readers, calculator and text processing are Chemistry and Physics specific. |
| Textbook editions side by side or retiring an edition | **Partially implemented** | `is_active` column is read, never set to false by any code. |
| Written answer marking | **Partially implemented** | Marking-scheme keyword/meaning match, optional AI, chemistry numericals; otherwise self-marking. |
| Numerical solver | **Partially implemented** | Reads question text for Chemistry only ([solver.py](../backend/app/services/solver.py#L323)). |
| Classes 11 and 12 | **Not implemented** | Rejected by the API, command line and web interface. |
| Mathematics, Biology content and handling | **Not implemented** | |
| Backup and restore tooling | **Not implemented** | |
| Accounts, authentication, network deployment | **Not implemented** | By design: local single user. |
| Continuous integration, linting, end-to-end tests in the repository | **Not implemented** | No `.github` folder; frontend has no lint script. |

## How big will it get? (retrieval and rebuild cost)

Current sizes, read from the database and `data/`:

| Item | Now |
|---|---|
| Textbooks / pages / passages | 4 / 1,048 / 1,554 (about 390 passages per book) |
| Questions | 994 (average 14 words, without options) |
| Database / index files / `data/raw` | 16 MB / 3.8 MB / 297 MB |

**Estimate for the target** (4 subjects x 4 classes = 16 books, 10 years of papers): about 6,000 to 10,000 passages and about 10,000 questions. This is an assumption; extra paper groups or longer intermediate books raise it.

A one-off benchmark was run on this computer (12 logical processors), using the installed libraries with **random synthetic text**, not the app's corpus, while other work may have been running. Treat the figures as rough.

| Passages | Vector memory | BM25 build | BM25 per query | FAISS exact search per query |
|---|---|---|---|---|
| 1,554 | 2.4 MB | 0.06 s | 2 ms | 0.2 ms |
| 10,000 | 15 MB | 0.19 s | 15 ms | 1.5 ms |
| 40,000 | 61 MB | 0.78 s | 110 ms | 17 ms |

Embedding speed with `BAAI/bge-small-en-v1.5`: about **24 passages per second** at 170 words, about **147 per second** at 30 words. So a full rebuild of passage embeddings is about **1 minute now** and about **7 minutes at 10,000 passages**. A full question rebuild is seconds now and around 1 minute at 10,000. OCR is the larger one-off cost: [setup.ps1](../scripts/setup.ps1) states about 80 minutes for four books, so very roughly 5 hours for 16.

**Conclusion:** the in-memory design is fine for the target. **A vector database is not justified**: 10,000 to 40,000 vectors fit in tens of megabytes and exact search takes milliseconds. BM25 (pure Python) becomes slow before FAISS does. The real problem is that **any text change re-embeds the whole index** (see E7).

---

## Essential improvements

### E1. Backup and restore
- **Status: done (4 Dec 2026).** [scripts/backup.ps1](../scripts/backup.ps1) writes the database dump (checked by reading it back) and the curated and raw content to a folder outside the project; a restore into the test database was tried and the row counts matched. The description below is the original finding.
- **Limitation:** there is no backup script ([scripts/](../scripts) holds only database, setup and start). [.gitignore](../.gitignore) excludes `data/raw`, `data/curated/papers`, `data/curated/eval` and `data/curated/reviews.json`, so Git does **not** protect the transcribed papers, typed pages or review decisions. Decisions made with `review approve/reject/set` ([cli.py](../backend/app/cli.py#L174)) and AI-generated questions exist only in the database. Progress exists only in one browser profile, tied to one address: `localhost:8000`, `127.0.0.1:8000` and another port each have separate storage.
- **Why it matters:** one disk fault or one wrong command loses work that cannot be regenerated.
- **Change:** add `scripts/backup.ps1` that runs `pg_dump` and zips `data/curated` and `data/raw` (optionally `data/processed/ocr`, to avoid repeating OCR) to another drive. Command to run from the project root. It only reads the database and writes one file **outside** the project, because the dump contains textbook text and must not be committed:
  `.\.pg\pgsql\bin\pg_dump.exe -h 127.0.0.1 -p 5433 -U paperwise -Fc -f ..\paperwise.dump paperwise`
  Try a restore once, into the test database. **Warning: this replaces the contents of the database named after `-d`**; naming `paperwise` overwrites your real data:
  `.\.pg\pgsql\bin\pg_restore.exe --clean --if-exists -h 127.0.0.1 -p 5433 -U paperwise -d paperwise_test ..\paperwise.dump`
  Export browser progress from the Progress page regularly.
- **Effort:** small. **When:** now.

### E2. Stop the tests being able to erase the real database
- **Status: done (4 Dec 2026).** `check_test_database` in [conftest.py](../backend/tests/conftest.py) refuses any test database whose name does not end in `_test` or equals the real name, however the address is spelled. Tested in [test_safety.py](../backend/tests/test_safety.py). B1 is closed. The description below is the original finding.
- **Limitation:** the test fixture runs `DROP SCHEMA public CASCADE`. Its only guard compares the two address strings ([conftest.py](../backend/tests/conftest.py#L75)).
- **Why it matters:** see bug B1. Total loss of the database.
- **Change:** in `backend/tests/conftest.py`, parse the URL and refuse unless the database name ends in `_test` and differs from the real database name.
- **Effort:** small. **When:** now.

### E3. Keep review decisions in files, and check more content
- **Status: done (4 Dec 2026), except the content checking itself.** `review approve/reject/set` now also write the decision, with a hash of the question wording, to `data/curated/reviews.json` (`record_decision` in [reviews.py](../backend/app/ingestion/reviews.py)); `relevance` is a field of the file; a changed wording logs a warning on re-apply. Having more questions checked by a teacher is still open. The description below is the original finding.
- **Limitation:** `PROJECT_STATUS.md` says 969 questions were transcribed by AI or OCR and are unchecked. Command-line review writes only to the database; only `reviews.json` is re-applied after imports ([reviews.py](../backend/app/ingestion/reviews.py#L63)).
- **Why it matters:** students may learn wrong answers; rebuilding the database drops command-line decisions.
- **Change:** make `cmd_review` in `cli.py` also append the decision to `data/curated/reviews.json` (including relevance, which the file format cannot express yet, so extend `reviews.py`). Store a short hash of the question text with each decision and warn when it no longer matches.
- **Effort:** small to medium. **When:** now.

### E4. Tie caches and indexes to the content they came from
- **Status: done for the OCR cache (4 Dec 2026).** `extract_document` stores the file's SHA-256 beside the cached pages and discards them when the file changes (a cache with no stamp is adopted as it is). Index files are tied to their content by the existing fingerprint. The description below is the original finding.
- **Limitation:** OCR results are cached by textbook key and page number only ([textbooks.py](../backend/app/ingestion/textbooks.py#L143), [pdf.py](../backend/app/ingestion/pdf.py#L87)). A replaced PDF is not re-read unless the cache folder is deleted by hand (the README says to do this). Paper OCR is cached by file name ([paper_extractor.py](../backend/app/ingestion/paper_extractor.py#L90)).
- **Why it matters:** you plan to replace third-party scans with your own copies and add editions. Old text with new page images gives wrong citations, with no error.
- **Change:** put the file's SHA-256 (already computed by `file_sha256`) into the cache folder name, or store it in the folder and compare, in `pdf.py`, `textbooks.py`, `paper_extractor.py`.
- **Effort:** small. **When:** now, before replacing any file.

### E5. Textbook editions
- **Status: done (4 Dec 2026).** `is_active` is read from `catalog.json` (default true) and stored by `store_textbook`; `validate_textbook_set` (run by `import-textbooks`) refuses two active editions of one class and subject, or two editions sharing a file; a replaced file under the same name logs both SHA-256 values; exercises and generated questions of a retired edition leave practice but are kept. Retiring an old edition is a manual `"is_active": false`. Tests: [test_editions.py](../backend/tests/test_editions.py). The description below is the original finding.
- **Limitation:** re-importing under the same key deletes old pages and passages ([textbooks.py](../backend/app/ingestion/textbooks.py#L82)); exercise question keys are `book-ex-chapter-type-number` ([exercises.py](../backend/app/ingestion/exercises.py#L155)), and verified or rejected rows are skipped ([exercises.py](../backend/app/ingestion/exercises.py#L169)), so an old decision and old text can stick to a new edition. Adding a new key instead leaves both books active: search filters on `Textbook.is_active` ([library.py](../backend/app/services/library.py#L21)) but no import code ever sets it to false. The source document record is keyed by file path, so saving a new PDF over the old one also overwrites its history.
- **Why it matters:** answers could mix two editions, or cite pages that moved.
- **Change:** one new `key` and file name per edition (for example ending in the year); add `is_active` to each textbook entry in `catalog.json` and pass it in `store_textbook`. Decide what happens to old exercise questions (keep as history, or mark not relevant). Add a test in `test_database.py` for "two editions, one active".
- **Effort:** medium. **When:** before the first new edition.

### E6. Past-paper identity for yearly papers
- **Status: done (4 Dec 2026), with one change.** An optional `session` in a paper entry (for example `reappear`) is added to the key and stored in `past_papers.session` (migration 0003); no session keeps the old key. Files are checked by [paper_schema.py](../backend/app/ingestion/paper_schema.py) before import (all twelve local files pass); `board` is read from the file; papers in the database that no file contains are reported as a warning. **Changed:** a missing `curriculum` only logs a warning (it still files under NC-2006) instead of failing, because that would break rebuilding the database from your existing files. Add `curriculum` to new files. The description below is the original finding.
- **Limitation:** a paper is identified by `subject-class-year-exam_type` ([papers.py](../backend/app/ingestion/papers.py#L107)). There is no group, session, board or language. Questions removed from a file stay in the database (B5). Question rows are positional JSON arrays with no schema check beyond [validate_question](../backend/app/ingestion/papers.py#L27). The curriculum defaults to the literal `"NC-2006"` ([papers.py](../backend/app/ingestion/papers.py#L65)); publisher and titles say BISE Peshawar in code.
- **Why it matters:** a second paper for the same year silently overwrites the first. After a new syllabus, a file without `curriculum` is filed under the old one.
- **Change:** add an optional `group` (or session) to the file format, the key and a new `past_papers` column (migration), keeping today's key when it is absent so existing review decisions still match. In `papers.py`: fail on a duplicate key within one run, report database questions that no file contains, require `curriculum` in new files, and validate files with a Pydantic model.
- **Effort:** medium. **When:** before importing the next set of papers.

### E7. Index freshness and rebuild cost
- **Status: (a) done, (b) still open (4 Dec 2026).** `Library` fingerprints passages and questions in the database every 2 seconds and rebuilds an index whose content changed, so no restart is needed; missing ids no longer raise in `qa.py`, `analytics.py` and `question_search.py`; index files are written to a temporary file and renamed. Per-text embedding caching (b) is not done. The description below is the original finding.
- **Limitation:** indexes live inside one process and are built on first use ([library.py](../backend/app/services/library.py#L96)). `app.cli index` rebuilds the files in the command's own process; a running server keeps its old copy. One fingerprint covers all documents ([retrieval.py](../backend/app/services/retrieval.py#L38)), so one changed text re-embeds everything ([retrieval.py](../backend/app/services/retrieval.py#L75)). Generating AI questions calls `refresh()` ([generation.py](../backend/app/services/generation.py#L137)), which drops both indexes; the next question search re-embeds every question while holding a lock that other requests wait on. Index files are not written atomically (write to a temporary file, then rename), and server and command line can write them at the same time.
- **Why it matters:** stale indexes cause bug B2 now. At the target size, one textbook import means about 7 minutes of embedding.
- **Change:** (a) now: restart the server after any import or review, and document it; make missing ids harmless in `qa.py`, `analytics.py` and `question_search.py`. (b) later: cache each embedding by a hash of its text (a NumPy file beside the index) in `retrieval.py`, so only new text is embedded; refresh only the index that changed; write files with `os.replace`.
- **Effort:** (a) small, (b) medium. **When:** (a) now; (b) when passages pass roughly 5,000.

### E8. Curriculum versioning (a new syllabus)
- **Limitation:**
  - One global default, `curriculum_versions.is_default` ([models.py](../backend/app/db/models.py#L45)). You cannot have Class 9 on a new syllabus while Class 10 stays on the old one, and nothing enforces a single default.
  - Questions are mapped by **chapter number** ([mapping.py](../backend/app/ingestion/mapping.py#L50)). In a renumbered syllabus an old question lands in whatever chapter now has that number.
  - The textbook support check ([mapping.py](../backend/app/ingestion/mapping.py#L67)), question generation ([generation.py](../backend/app/services/generation.py#L87)) and marking references ([marker.py](../backend/app/services/evaluation/marker.py#L43)) do not filter passages by curriculum; only [AnswerService.retrieve](../backend/app/services/qa.py#L204) does.
  - The chapter filter in question search uses the paper's original chapter number ([library.py](../backend/app/services/library.py#L68)).
  - Browser attempts store a chapter number with no curriculum code ([db.ts](../frontend/src/storage/db.ts#L6)), so weak-topic statistics would mix syllabuses.
- **Why it matters:** `PROJECT_STATUS.md` records news reports (official notification **not verified**) of a new curriculum for grades 9 to 12 from 2027. Mapping errors would be silent: a question can be marked "current" in the wrong chapter.
- **Change:** choose the active curriculum per class and subject (new table and migration; change `current_curriculum` in `question_views.py` to take class and subject); add an explicit old-to-new chapter table in `catalog.json` used by `mapping.py`, defaulting to `needs_review` when absent; add one shared passage filter in `library.py` that includes curriculum; add the curriculum code to `Attempt`. The README's "Extending" section already warns about renumbering.
- **Effort:** large. **When:** before loading any second syllabus, including Classes 11 and 12 if they use the new one.

### E9. Remove the hard-coded "Classes 9 and 10"
- **Limitation:**

| Place | What is fixed |
|---|---|
| [schemas.py](../backend/app/api/schemas.py#L6) | `ClassLevel = Literal[9, 10]`; answer marks `1, 2, 3, 4, 7` ([line 20](../backend/app/api/schemas.py#L20)) |
| [papers.py](../backend/app/api/routes/papers.py#L39) | query limits `ge=9, le=10` (several routes) |
| [cli.py](../backend/app/cli.py#L226) | `extract-paper --class` choices; subject defaults to chemistry |
| [qa.py](../backend/app/services/qa.py#L233) | "other class" is `19 - level` |
| [marker.py](../backend/app/services/evaluation/marker.py#L154) | AI prompt says "Class 9/10" |
| [types.ts](../frontend/src/api/types.ts#L1), [Layout.tsx](../frontend/src/components/Layout.tsx#L36), [AppContext.tsx](../frontend/src/context/AppContext.tsx#L18) | type, the two buttons, saved preference |
| [transfer.ts](../frontend/src/storage/transfer.ts#L38) | progress import rejects any other class |
| [index.html](../frontend/index.html), [main.py](../backend/app/main.py#L29) | description text |

- **Why it matters:** Classes 11 and 12 cannot be used at all until these change. Missing `transfer.ts` would break restoring progress.
- **Change:** make the database (through `/api/meta`) the only list of classes; validate class numbers against it; build the buttons from `meta.classes`; define "related class" pairs (9 with 10, 11 with 12) in `catalog.json`.
- **Effort:** medium. **When:** first step of the Class 11 and 12 work. See [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md).

### E10. Syllabus import and exam patterns for new subjects
- **Limitation:** two PDF readers exist, written for two documents: chapter numbers 1 to 16 only in one ([curriculum.py](../backend/app/ingestion/curriculum.py#L71)), subject-specific footers, and the default reader is the Chemistry one. Chapters are held in a dictionary keyed by number across classes ([catalog.py](../backend/app/ingestion/catalog.py#L41)); this works because Classes 9 and 10 number continuously, and breaks if each class restarts at 1 (the later class overwrites the earlier one when topics and outcomes are attached). Mock exams label long-question parts with `"ab"[index]` ([mock_exam.py](../backend/app/services/mock_exam.py#L89)), so a three-part question fails.
- **Why it matters:** each new subject needs this path.
- **Change:** allow topics **and learning outcomes** to be typed into `catalog.json` (today only topics can), so no new PDF parser is needed; key chapters by `(class, number)`; check part counts in `validate_template`.
- **Effort:** medium. **When:** with the first new subject or class.

### E11. Subject-specific behaviour, above all Mathematics
- **Limitation:**
  - Tokenising keeps only letters and digits ([text.py](../backend/app/services/text.py#L18)). `+`, `-`, `=` and brackets vanish, so different equations can be reported as "repeated" (practice exercise below).
  - Page cleaning turns superscripts into ordinary digits ([cleaning.py](../backend/app/ingestion/cleaning.py#L23)): a power can become indistinguishable from a following number.
  - OCR is a text recogniser; `PROJECT_STATUS.md` reports lost symbols in formulas. Its quality on a Mathematics book is **not verified**, but should be expected to be poor.
  - The interface renders no mathematical notation ([Markdown.tsx](../frontend/src/components/Markdown.tsx)), and the prompts forbid LaTeX.
  - Written marking compares words and meaning; it cannot judge a derivation. Numeric checking compares final values only.
  - Chemistry OCR corrections and the "chemical formula" pattern ([text.py](../backend/app/services/text.py#L20)) apply to every subject.
- **Why it matters:** Mathematics would look supported while search, citations and marking are unreliable.
- **Change:** add a small per-subject settings module (for example `services/subjects.py`) that says which text rules, calculator and marking methods apply. For a first Mathematics release: page images as the main source, hand-typed or checked questions, objective questions auto-marked, written questions self-marked, a symbol-preserving comparison for repeats. Add equation rendering (for example KaTeX) only after the text itself is reliable. **Biology** is much closer to what exists: diagrams already have `self_mark`; test heading detection and OCR on one chapter first (**not verified**).
- **Effort:** Biology medium; Mathematics large. **When:** when each subject starts. Do Biology first.

### E12. Safe database updates
- **Status: done (4 Dec 2026).** [scripts/update.ps1](../scripts/update.ps1) backs up, then runs the migrations; `test_models_match_the_migrations` fails if a model changes without a migration. The description below is the original finding.
- **Limitation:** two Alembic revisions exist. Migrations run only through `app.cli setup` (also part of `ingest`); [start.ps1](../scripts/start.ps1) does not run them, so after a code update the app answers 503 "not set up". Nothing backs up first, and no test checks that [models.py](../backend/app/db/models.py) matches the migrations. Downgrading revision `0002` drops a column and its data. A new PostgreSQL major version cannot reuse `.pg/data` directly.
- **Why it matters:** every item above that adds a column depends on this.
- **Change:** an `update.ps1` that backs up (E1) then runs `setup`; add an Alembic drift check to `test_database.py`; never edit a migration that has already been applied, add a new one.
- **Effort:** small. **When:** now, before the next schema change.

### E13. Clearer error handling
- **Status: done (4 Dec 2026).** `MissingData` ([errors.py](../backend/app/core/errors.py)) is the only error reported as missing data; other errors are logged and returned as a generic 500; only an absent table or column means "not up to date". Logs also go to `logs/paperwise.log`. `LLMRouter` stops trying providers after `LLM_TOTAL_SECONDS` (90). The browser gives up after 150 s, and an `ErrorBoundary` wraps the app. The description below is the original finding.
- **Limitation:** [main.py](../backend/app/main.py#L51) turns every `LookupError` into a 503 with the raw message. `KeyError` and `IndexError` are subclasses of `LookupError`, so programming errors look like "missing data". Every `ProgrammingError` is reported as "database not set up". Logs go to the console only ([logging.py](../backend/app/core/logging.py#L17)). The browser's requests have no time limit ([client.ts](../frontend/src/api/client.ts#L17)); a server request may try each AI provider in turn, up to 60 s each, sometimes twice per question, while holding a database session. There is no React error boundary, so one rendering error blanks the page.
- **Why it matters:** you cannot debug what you cannot see.
- **Change:** a dedicated `MissingData` exception raised by `common.lookup` and `current_curriculum`; a log file; an overall deadline in `llm.py`; `AbortSignal.timeout` in `client.ts`; one error boundary in `App.tsx`.
- **Effort:** small to medium. **When:** soon.

### E14. Close the main testing gaps
- **Limitation:** database tests skip when PostgreSQL is stopped and corpus tests skip without local content, so a "passing" run can test much less. No test of the command-line review actions, or of a library that stays in memory across a re-import. Frontend tests cover storage and document helpers only (`@testing-library/react` is installed but no source file imports it). The browser walk-throughs were not kept. Evaluation sets are development results made by an AI assistant; AI answer correctness is not measured; none cover Mathematics or Biology.
- **Why it matters:** expansion changes shared code; regressions in Chemistry and Physics would go unnoticed.
- **Change:** add a test for each bug fixed; a two-edition and two-curriculum test; held-out evaluation cases per new subject in `data/curated/eval`; a one-command local check script. Hosted CI is optional because the content cannot be uploaded.
- **Effort:** medium, spread over the work. **When:** alongside each phase.

### E15. Copyright and licensing (before sharing anything)
- **Status: checks done (4 Dec 2026), decisions still yours.** Tracked files hold no keys (the one `gsk_` string is a fake in a redaction test), no personal paths or names, and no book or paper text. They do hold third-party source addresses and the Class 10 textbook's printed MCQ answer letters in `catalog.json`. Keep the repository private, choose a licence only after settling the PyMuPDF (AGPL) question, and replace the third-party copies. The description below is the original finding.
- **Limitation:** books and most past papers are third-party copies. The database, index inputs, OCR cache, page images and backups contain that content. `.gitignore` keeps the main folders out of Git, but the tracked `catalog.json` holds third-party source addresses and a textbook answer key. The repository has no licence file. The installed `pymupdf` declares **AGPL 3.0 or a commercial Artifex licence**. With an AI key set, textbook passages and student questions are sent to the AI provider; provider data terms are **not verified**. `provenance` and `license_note` are recorded but nothing restricts what the document routes serve.
- **Why it matters:** publishing content, or distributing or hosting the app, can breach rights or licence terms. This is not legal advice.
- **Change:** replace third-party copies with owned or official ones (E4 first); review `git status` and tracked files before any upload; never share backups or `data/`; choose a licence compatible with PyMuPDF, or replace it (`pdf.py`, `papers.py` routes, `curriculum.py`), or buy a licence, before distributing; seek permission before serving page images to others.
- **Effort:** small for checks; large if replacing the PDF library or obtaining permissions. **When:** checks now.

### E16. Security of the local app
**Implemented:** server binds `127.0.0.1` by default; only `localhost` and `127.0.0.1` host names accepted ([main.py](../backend/app/main.py#L32)); file paths are confined to `data/raw`; photo type and pixel limits; AI keys sent in headers and redacted from logs; answers never render raw HTML or remote images.

- **Limitation:** PostgreSQL uses `trust` (no password) and the only role is a superuser ([db.ps1](../scripts/db.ps1#L58)). Any program or other Windows account on this computer can connect, and a PostgreSQL superuser can run operating system commands as the account running the database. The PostgreSQL download has no checksum check ([db.ps1](../scripts/db.ps1#L21)); AI models are downloaded without a pinned revision.
- **Why it matters:** low risk on a personal single-user computer, high on a shared one.
- **Change:** on a shared computer, set a password with `scram-sha-256` in `.pg/data/pg_hba.conf` and `DATABASE_URL`, and run the app as a non-superuser role; verify the download hash in `db.ps1`.
- **Effort:** small to medium. **When:** now if the computer is shared; otherwise later.

**Before putting it on any network** (**Not implemented**; large; recommendation: do not, until all are done). Setting `API_HOST=0.0.0.0` is not enough: requests addressed to another host name are still rejected by `main.py`.

| Needed | Why |
|---|---|
| Authentication and roles | Anyone reaching the port could use every route, including question generation (writes to the database) |
| Rate limits and request size limits | `/api/qa` spends your AI quota; `/api/ocr` and page rendering use much processor time |
| HTTPS through a reverse proxy, explicit allowed hosts, interactive API docs disabled | Traffic and API surface protection |
| Database password and restricted role | See above |
| Release the database session during AI calls; set pool size; background jobs for generation and indexing | A few slow requests can exhaust threads or connections |
| Cleanup of stored mock exams | They accumulate and have no owner |
| Privacy notice, content permissions (E15) | Other people's questions and photos, copyrighted pages |

---

## Optional improvements

Same five points, in one table. None is needed to reach the target.

| # | Limitation | Why it matters | Change | Effort | When |
|---|---|---|---|---|---|
| O1 | [types.ts](../frontend/src/api/types.ts) is written by hand; routes return plain `dict` | Backend and frontend can drift without a compile error | Pydantic response models in `api/`, then generate the types | medium | Wait; worthwhile before many API changes |
| O2 | IndexedDB upgrade creates every store unconditionally ([db.ts](../frontend/src/storage/db.ts#L87)) | Raising the version from 1 would fail for existing users; export version is also fixed at 1 | Create only missing stores; accept older export files in `transfer.ts` | small | **Becomes essential** the first time stored data changes shape |
| O3 | Review is command line only | Checking thousands of questions is slow | A local review page showing question beside original, writing `reviews.json` | large | Wait until content volume demands it |
| O4 | No Physics calculator for question text; no Physics exercise questions | Less marking support | Extend `solver.py`; improve `exercises.py` or type the exercises | medium | Wait |
| O5 | Reranker is off by default | May improve search on a larger, mixed corpus | Run the evaluation with `RERANKER_MODEL` before enabling | small | Measure after adding books |
| O6 | `past_papers.document_ids` is a JSON list ([models.py](../backend/app/db/models.py#L195)); status text columns have no database constraint | Broken references are possible | Link table and check constraints, by migration | medium | Wait |
| O7 | `requirements.txt` pins direct packages only | A new install can differ | A full lock file | small | Wait |
| O8 | Large page components mix data loading and display (for example `PastPapers.tsx`, 263 lines) | Harder to change | Split when you next edit them | small each | Wait; current sizes are manageable |

## What not to add

- **No vector database:** the numbers above do not justify it.
- **No microservices, message queue or cache server:** one user, one process.
- **No fine-tuned model:** the open problems are content accuracy and subject handling.
- **No rewrite:** the tables already separate class, subject and curriculum; extend them.

## Bugs found

Found by reading the code. **Not reproduced by running the app.** B1 and B2 to B8 were fixed on 4 Dec 2026 (each has a test in `test_safety.py` or `test_trust.py`); B8 only by a one-line filter. The table is the original finding.

| # | Bug | How to see it in the code |
|---|---|---|
| B1 | **Tests can erase the real database** (data loss) | Point `TEST_DATABASE_URL` at the real database with different spelling (`localhost` instead of `127.0.0.1`). The string test at [conftest.py line 75](../backend/tests/conftest.py#L75) passes and the next lines drop the `public` schema. Do not try this. |
| B2a | A running server can fail after a textbook re-import | The server has built the passage index; re-importing a book gives its passages new ids. Ask, with no chapter selected, a question that the re-imported *other* class's book covers and the selected class's book covers clearly less well. The stale id passes the checks in `_other_class`, `chunk_citations` returns an empty list and [qa.py line 238](../backend/app/services/qa.py#L238) takes `[0]`. The `IndexError` reaches the `LookupError` handler (503, "list index out of range"). Answers that retrieve other stale ids silently lose those passages. |
| B2b | Analytics and "related questions" fail for questions missing from the index | `import-papers` while the server runs, then open analytics: [analytics.py line 56](../backend/app/services/analytics.py#L56) calls `index.vector(id)`, which raises `KeyError` ([retrieval.py line 91](../backend/app/services/retrieval.py#L91)), returned as 503 with a bare number. `/api/questions/{id}/related` does the same ([question_search.py line 142](../backend/app/services/question_search.py#L142)), also for any rejected question. |
| B2c | Rejected questions stay in search until restart | [search_questions](../backend/app/services/question_search.py#L93) does not filter `review_status`; it relies on the index, which the running server has not rebuilt. `close_questions` does filter. |
| B3 | A different paper file can get another file's text | `extract-paper` on two different PDFs with the same file name: the second reuses `data/processed/ocr/paper-<name>` ([paper_extractor.py line 90](../backend/app/ingestion/paper_extractor.py#L90), [pdf.py line 87](../backend/app/ingestion/pdf.py#L87)). The same cause affects replaced textbooks unless the cache is deleted by hand. |
| B4 | Chapter question counts can exceed what practice offers | Counts in [meta.py](../backend/app/api/routes/meta.py#L35) include multiple choice questions with no answer; [practice.py line 55](../backend/app/services/practice.py#L55) excludes them. The database holds 15 such textbook questions that are counted. |
| B5 | Questions deleted from a paper file remain | [import_past_file](../backend/app/ingestion/papers.py#L90) only inserts and updates. Delete or renumber a row and re-import: the old row stays. |
| B6 | Two papers with the same subject, class, year and exam type overwrite each other | Same key built at [papers.py line 107](../backend/app/ingestion/papers.py#L107); the second import updates the first paper's rows, with no warning. |
| B7 | `map` replaces the topic chosen for a generated question | Generation stores the chosen `topic_id`; [map_questions](../backend/app/ingestion/mapping.py#L63) overwrites that mapping with its own suggestion (or none). |
| B8 | Generated-question duplicate check ignores subject (minor) | The `existing` query in [generation.py](../backend/app/services/generation.py#L105) filters class and chapter number only. |

## Prioritised roadmap

Each phase should end with the existing Chemistry and Physics behaviour re-checked.

| Phase | Goal | Items | Rough size | Done when |
|---|---|---|---|---|
| 0. Protect (**done 4 Dec 2026**) | Nothing can be lost | E1, E2, E12; commit the uncommitted work | days | A restore has been tried |
| 1. Trust current content (**done 4 Dec 2026**, content checking by a teacher is still open) | Correct, repeatable imports | B2 to B8, E3, E4, E7(a), E13, E15 checks | 1 to 3 weeks | Re-import and restart cause no errors |
| 2. Yearly papers and new editions (**done 4 Dec 2026**) | The routine yearly update is safe | E6, E5, matching tests (E14) | 1 to 2 weeks | A second edition and a second same-year paper import cleanly |
| 3. Syllabus and classes | Classes 11 and 12 | Confirm which syllabus applies, then E8, E9, E10; move third-party files to owned copies | several weeks | One Class 11 Chemistry chapter works end to end, and Class 9 is unchanged |
| 4. Biology | First new subject | E10, Biology part of E11, evaluation cases; E7(b) as the corpus grows | 1 to 3 weeks plus content checking | Retrieval target met on held-out cases |
| 5. Mathematics | Subject needing different handling | Rest of E11 | many weeks | Repeats and citations checked by hand; written answers honestly self-marked |
| Later | Only if wanted | Optional table; network checklist in E16 | | |

Order notes: if the official notification shows that Classes 11 and 12 start on the new curriculum, E8 must precede any of their content. If they stay on the old one for now, E9 and E10 can go first and E8 can wait until the switch. Content collection and human checking will probably take longer than the code.

## Files to explore

1. [library.py](../backend/app/services/library.py) and [retrieval.py](../backend/app/services/retrieval.py): how indexes are built and cached.
2. [papers.py](../backend/app/ingestion/papers.py): question keys and re-import rules.
3. [textbooks.py](../backend/app/ingestion/textbooks.py) and [pdf.py](../backend/app/ingestion/pdf.py): replacement and OCR cache.
4. [mapping.py](../backend/app/ingestion/mapping.py): chapter-number mapping.
5. [text.py](../backend/app/services/text.py) and [question_search.py](../backend/app/services/question_search.py): subject assumptions in matching.
6. [catalog.json](../data/curated/catalog.json): what a new class, subject or book has to declare.

## Practice exercise

By reading only [text.py](../backend/app/services/text.py) (`tokens`, `core_words`, `entities`) and [relation](../backend/app/services/question_search.py#L48): how would the app classify these two invented questions, and why?

- "Solve x² + 5x + 6 = 0"
- "Solve x² − 5x + 6 = 0"

<details><summary>Answer</summary>

As **repeated**. `tokens` keeps only runs of letters and digits (after turning `²` into `2`), so both give the same words and the `+` and `−` disappear. `entities` collects numbers not directly preceded by a letter (and capital-letter formulas), which is also identical. `shared` is therefore 1.0 and `same_data` is true, which satisfies the first rule in `relation`, whatever the similarity score. The two equations have different roots. A Mathematics version must compare operators and signs.

</details>
