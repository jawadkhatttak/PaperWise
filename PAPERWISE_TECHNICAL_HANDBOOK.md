# PaperWise technical handbook

This is the front door to PaperWise's technical documentation. It summarises how the project works,
how to extend it and what is wrong with it today, and links to the document that has the detail.

- **Written from the source code** on 30 November 2026. Nothing in the application was changed.
- **Labels:** *Implemented*, *Partial*, *Not implemented*, and *Recommendation* (a suggestion, not
  built). "From code reading" means it was not reproduced by running the app.
- The documents were written by AI agents. All relative links were checked automatically and a few
  findings were confirmed by hand (marked **confirmed**). Treat other findings as leads to verify.
- When a document and the code disagree, the code is right.

## How to use it

Work through the lessons in order, doing each document's practice exercise before moving on.

| Lesson | Topic | Read |
|---|---|---|
| 1 | Technologies, folders, start-up | [TECH_STACK](docs/TECH_STACK.md), [ARCHITECTURE](docs/ARCHITECTURE.md) |
| 2 | The life of one question | [ARCHITECTURE](docs/ARCHITECTURE.md) |
| 3 | Database and content | [DATABASE_AND_CONTENT](docs/DATABASE_AND_CONTENT.md) |
| 4 | From PDF to searchable passages | [CONTENT_INGESTION](docs/CONTENT_INGESTION.md), [RAG_AND_AI](docs/RAG_AND_AI.md) |
| 5 | Retrieval | [RAG_AND_AI](docs/RAG_AND_AI.md) |
| 6 | The AI answer | [RAG_AND_AI](docs/RAG_AND_AI.md), [AI_QUALITY](docs/AI_QUALITY.md) |
| 7 | Past-paper matching and page previews | [PAPER_MATCHING_AND_PAGES](docs/PAPER_MATCHING_AND_PAGES.md) |
| 8 | The web interface | [FILE_REFERENCE_FRONTEND](docs/FILE_REFERENCE_FRONTEND.md) |
| 9 | Practice, mock exams, marking | [FILE_REFERENCE_BACKEND](docs/FILE_REFERENCE_BACKEND.md) |
| 10 | Adding books and papers | [CONTENT_INGESTION](docs/CONTENT_INGESTION.md) |
| 11 | Adding subjects and classes | [ADDING_SUBJECTS_AND_CLASSES](docs/ADDING_SUBJECTS_AND_CLASSES.md) |
| 12 | Running, debugging, backup | [DEVELOPER_MAINTENANCE](docs/DEVELOPER_MAINTENANCE.md) |
| 13 | Limits and roadmap | [ROADMAP](docs/ROADMAP.md) |

## Five things to know before you change anything

1. **Back up first.** Git does not hold your books, typed-up papers, review decisions or database.
   Commands are in [DEVELOPER_MAINTENANCE](docs/DEVELOPER_MAINTENANCE.md).
2. **Tests erase a database** (`paperwise_test`). The only protection against erasing the real one is
   that the two addresses are spelled differently (**confirmed**,
   [conftest.py](backend/tests/conftest.py#L75)). Never point `TEST_DATABASE_URL` at your real data,
   including with a different spelling such as `localhost` for `127.0.0.1`.
3. **Restart PaperWise after any import or review.** A running server keeps its old search indexes
   (**confirmed** from [library.py](backend/app/services/library.py#L96)).
4. **Delete the OCR cache when you replace a PDF** (`data/processed/ocr/<book key>`), or the old text
   is reused.
5. **A "503" is not always the database.** Ordinary `KeyError` and `IndexError` bugs are reported the
   same way (**confirmed**, [main.py](backend/app/main.py#L51)).

## 1. Technology stack

| Area | Used | Status |
|---|---|---|
| Languages | Python 3.12, TypeScript, PowerShell | Implemented |
| Interface | React 19, React Router 7, Tailwind CSS 4, Vite 8, `idb` | Implemented |
| Server | FastAPI, Uvicorn, Pydantic | Implemented |
| Database | PostgreSQL 18 (portable), SQLAlchemy 2.1, psycopg 3, Alembic | Implemented |
| AI providers | Gemini, Groq, OpenRouter, Ollama over plain HTTP, tried in order | Implemented |
| RAG | The project's own Python code; no LangChain or similar | Implemented |
| Embeddings | `BAAI/bge-small-en-v1.5`, 384 numbers per text, on the CPU | Implemented |
| Search | FAISS (meaning) plus BM25 (keywords); no vector database | Implemented |
| Reranker | Cross-encoder | Implemented, off by default |
| PDF and OCR | PyMuPDF, RapidOCR on ONNX Runtime | Implemented |
| Accounts and login | None | Not implemented |

Detail and exact versions: [TECH_STACK](docs/TECH_STACK.md). Two items matter before publishing:
PyMuPDF is licensed AGPL or commercial, and Node must be newer than the README suggests.

## 2. Architecture

```mermaid
flowchart LR
  B["Browser: React pages"] -->|"/api"| F["FastAPI process"]
  B --- I[("Browser storage: progress and history")]
  F --> S["Services: answering, matching, practice, marking"]
  S --> L["Search indexes in memory: FAISS and BM25"]
  S --> P[("PostgreSQL")]
  S --> A["AI provider"]
  F --> R["data/raw: books and scans"]
  C["Command line: imports and review"] --> P
  C --> R
  C --> X["data/index and OCR cache"]
  L --> X
```

One Python process serves both the API and the built website. Imports run as separate command-line
processes. Student progress stays in the browser. Folder map, routes and diagrams:
[ARCHITECTURE](docs/ARCHITECTURE.md).

## 3. What happens when a student asks a question

All inside [`AnswerService.answer`](backend/app/services/qa.py#L242), after the request is validated:

1. Search textbook passages for the chosen class, subject and current curriculum (top 5).
2. Look for a near-identical official model-paper question (for its marking points).
3. Score thresholds decide whether the book covers the question.
   - Covered: the AI answers from the passages only. If it cannot or cites nothing, a second call
     answers from general knowledge.
   - Not covered: the AI answers from general knowledge, with a warning.
   - No AI or provider failure: the app quotes the textbook itself.
4. Run the chemistry calculator.
5. List up to six close past-paper questions.
6. Check whether the other class's book covers the question better.

Where this differs from what you might assume: **the AI does not see past papers**, page images are
loaded only when clicked, paper previews open at page 1, and history is saved only in the browser.
Follow-up messages use a shorter, separate path with no textbook fallback.
Full trace: [ARCHITECTURE](docs/ARCHITECTURE.md).

## 4. RAG and AI

RAG means: find relevant text first, then ask the AI to answer using it.

| Step | Implementation | File |
|---|---|---|
| Extract | PDF text layer, else OCR; one cached file per page; typed pages can replace OCR | [pdf.py](backend/app/ingestion/pdf.py), [textbooks.py](backend/app/ingestion/textbooks.py) |
| Chunk | Passages of about 170 to 230 words with overlap, split at headings, keeping printed page numbers | [structure.py](backend/app/ingestion/structure.py) |
| Index | Embeddings in FAISS and words in BM25, rebuilt when text changes | [retrieval.py](backend/app/services/retrieval.py) |
| Retrieve | Both searches, filtered by metadata, merged by rank fusion | [retrieval.py](backend/app/services/retrieval.py) |
| Generate | Python prompt strings, JSON reply, numbered passages `[S1]` | [qa.py](backend/app/services/qa.py), [llm.py](backend/app/services/llm.py) |
| Check | Unknown citation markers and model-written page numbers removed; simple sums checked | [qa.py](backend/app/services/qa.py#L164), [arithmetic.py](backend/app/services/arithmetic.py) |

The AI writes the sentences. The application chooses the passages, supplies page numbers, picks past
questions and runs the calculator. Detail: [RAG_AND_AI](docs/RAG_AND_AI.md).

**Measured quality:** see [AI_QUALITY](docs/AI_QUALITY.md). In a first sample graded by an AI, 30 of
37 study questions were correct (81%, target 80%) and textbook questions scored 74%. A citation shows
that a marker points to a real passage, **not** that the passage supports the sentence.
`PROJECT_STATUS.md` predates this measurement.

## 5. Past-paper matching

- It combines meaning search, keyword rules, metadata filters (class, subject) and database reads.
- **There is no true exact matching.** "Repeated", "similar" and "related" come from word overlap,
  numbers and formulas, and similarity thresholds in
  [question_search.py](backend/app/services/question_search.py#L48). Signs such as `+` and `−` are
  ignored, which will matter for Mathematics.
- Year, exam type, section and number are typed into the paper files.
- The app does not know which page of a scan holds a question. It chooses the objective or the
  subjective sheet by section.

Textbook pages work differently: each passage stores printed page numbers, and the image route looks up
the matching PDF page. Detail: [PAPER_MATCHING_AND_PAGES](docs/PAPER_MATCHING_AND_PAGES.md).

## 6. Database and content

| What | Where it is defined | Where it ends up |
|---|---|---|
| Subjects, classes, curricula, chapters, textbooks | [catalog.json](data/curated/catalog.json) | Database tables |
| Past and model papers | `data/curated/papers/*.json` (not in git) | `past_papers`, `questions`, `marking_schemes` |
| Exam patterns | [mock_templates.json](data/curated/mock_templates.json) | `mock_exam_templates` |
| Teacher decisions | `data/curated/reviews.json` (not in git) | Applied to `questions` after import |
| Book text | PDF in `data/raw` | `textbook_pages`, `textbook_chunks` |
| Progress and history | The browser | IndexedDB only |

Tables, keys and cascade rules: [DATABASE_AND_CONTENT](docs/DATABASE_AND_CONTENT.md).

## 7. Adding subjects and classes

| Goal | Configuration and content only? |
|---|---|
| Biology, Class 9 or 10: asking questions | Yes, according to the code (quality unverified) |
| Biology: every feature | No |
| Mathematics | The code runs, but useful quality needs new work: OCR and text cleaning damage equations |
| Classes 11 and 12 | **No.** The API, command line and interface accept only 9 and 10 |

A new Class 9 or 10 subject: add it to `subjects`, `syllabi` and `textbooks` in `catalog.json`, add
files under `data/raw`, then `import-catalog`, `import-textbooks --key …`, `import-papers`,
`import-templates`, `index`, `map`, and restart. Classes 11 and 12 also need code changes and a
decision about curricula, because the app has **one default curriculum**.
Steps and every hardcoded place: [ADDING_SUBJECTS_AND_CLASSES](docs/ADDING_SUBJECTS_AND_CLASSES.md).

## 8. Adding and updating books and papers

| Task | Key warnings |
|---|---|
| New textbook | Set `page_offset` and chapter page ranges in the catalogue; check passages before trusting them |
| New edition | Delete the OCR cache; check offsets, answer keys, transcriptions; old reviewed exercise rows can survive |
| New paper | `extract-paper` makes a draft only; a person checks it and types answers |
| Two papers of one subject, class, year and type | The second **overwrites** the first |
| Removing content | There is no delete command; questions removed from a file stay in the database |

Step by step, with a rollback plan: [CONTENT_INGESTION](docs/CONTENT_INGESTION.md).

## 9. File-by-file reference

[Backend files](docs/FILE_REFERENCE_BACKEND.md) · [Frontend, scripts and top-level
files](docs/FILE_REFERENCE_FRONTEND.md) · "If I want to change X" table in
[DEVELOPER_MAINTENANCE](docs/DEVELOPER_MAINTENANCE.md).

## 10. Architectural limitations

| # | Limitation | Effect |
|---|---|---|
| 1 | Tests protected from the real database only by address spelling | Possible total data loss |
| 2 | No backup tooling; content is not in git | Unrecoverable work |
| 3 | Indexes cached per process | Errors or stale results until restart |
| 4 | OCR cache keyed by book and page only | Replaced PDF keeps old text |
| 5 | Paper identity has no group or session | Silent overwrite |
| 6 | Command-line review decisions live only in the database | Lost on rebuild |
| 7 | One default curriculum; mapping by chapter number | Blocks a mixed syllabus |
| 8 | Classes 9 and 10 hardcoded | Blocks Classes 11 and 12 |
| 9 | Subject-specific readers, calculator and text rules | Weak Mathematics support |
| 10 | Citations checked for existence only | A wrong answer can look sourced |
| 11 | A provider error or rate limit is not retried | Student gets quotes or an error |
| 12 | Backslash formulas from the AI can be corrupted: `\frac`, `\times`, `\theta` become control characters (**confirmed**, [llm.py](backend/app/services/llm.py#L140)) | Garbled maths |
| 13 | Programming errors shown as 503 | Harder debugging |
| 14 | Password-free database, no accounts | Safe only on a personal computer |
| 15 | Third-party books; PyMuPDF licence | Limits sharing and publishing |

Evidence, reproductions and the bug list: [ROADMAP](docs/ROADMAP.md).

## 11. Roadmap, in order (recommendations)

| Phase | Goal | Done when |
|---|---|---|
| 0. Protect | Backup script, safe tests, safe database updates, commit current work | A restore has been tried |
| 1. Trust what you have | Fix the AI faults in [AI_QUALITY](docs/AI_QUALITY.md) and the import and restart bugs; keep reviews in files | Re-import and restart cause no errors; quality re-measured |
| 2. Yearly updates | Paper identity, textbook editions | A second edition and a second same-year paper import cleanly |
| 3. Classes 11 and 12 | Confirm the syllabus, per-class curriculum, remove hardcoding | One Class 11 chapter works; Class 9 unchanged |
| 4. Biology | First new subject | Search target met on new test questions |
| 5. Mathematics | Symbol-safe text handling, equation display | Matching and citations checked by hand |

Not recommended: a vector database, microservices or a rewrite. The current design is large enough.
Each item with effort: [ROADMAP](docs/ROADMAP.md).

## 12. Learning plan

| Level | Learn |
|---|---|
| Essential | Python, FastAPI, SQL and SQLAlchemy, TypeScript and React basics, git, the command line |
| Intermediate | Alembic, pytest, regular expressions, embeddings and keyword search, prompting, IndexedDB |
| Advanced | Evaluating retrieval and answers, indexing at scale, OCR quality, security and deployment |

