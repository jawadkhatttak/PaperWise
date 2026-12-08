# Backend file reference

**What this document covers.** Every file under `backend/` that matters: all Python files in `app/`, the database migrations in `alembic/`, the configuration files, and the tests. For each one it gives the responsibility, the main classes and functions (with line numbers), what goes in and comes out, which files import it, and its side effects (database writes, files written, network calls). It describes the code as it is on disk, including uncommitted changes. "Imported by" lists come from a syntax-tree scan of `app/`, `tests/` and `alembic/`; "lazy" means the import happens inside a function. Neither the tests nor any `app.cli` command was run while writing this. For the end-to-end flow see [ARCHITECTURE.md](ARCHITECTURE.md), for AI and retrieval [RAG_AND_AI.md](RAG_AND_AI.md), for tables [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md).

Terms: **ORM** (object-relational mapper, SQLAlchemy: Python classes that stand for database tables). **Embedding** (a list of numbers representing the meaning of a text). **Chunk** (a passage of about 170 words cut from a textbook, the unit that search returns). **LLM** (large language model, the external AI provider).

## 1. Dependency overview

An arrow means "imports from".

```mermaid
graph TD
    CLI["cli.py (commands)"]
    MAIN["main.py (web app)"]
    EVAL["evaluate.py (quality report)"]
    API["api/ (routes, schemas, deps)"]
    ING["ingestion/ (content import)"]
    SVC["services/ (search, answers, marking)"]
    DB["db/ (models, sessions)"]
    CORE["core/ (settings, logging)"]
    ALE["alembic/ (migrations)"]

    MAIN --> API
    MAIN --> SVC
    MAIN --> CORE
    API --> SVC
    API --> DB
    API --> CORE
    CLI --> ING
    CLI --> SVC
    CLI --> DB
    CLI --> CORE
    CLI -.->|"lazy"| EVAL
    CLI -.->|"uvicorn string app.main:app"| MAIN
    CLI -.->|"runs upgrade"| ALE
    EVAL --> SVC
    EVAL --> DB
    EVAL --> CORE
    EVAL -.->|"lazy: cleaning"| ING
    ING --> SVC
    ING --> DB
    ING --> CORE
    SVC --> DB
    SVC --> CORE
    DB --> CORE
    ALE --> DB
    ALE --> CORE
```

`services/` never imports `ingestion/` or `api/`, and `api/` never imports `ingestion/`. So the running web server cannot import content; only the command line can. The server's own database writes are AI-generated questions and mock exams.

Inside `services/`:

```mermaid
graph LR
    qa["qa"] --> library["library"]
    qa --> llm["llm"]
    qa --> solver["solver"]
    qa --> citations["citations"]
    qa --> qsearch["question_search"]
    qa --> arithmetic["arithmetic"]
    library --> retrieval["retrieval"]
    library --> embeddings["embeddings"]
    retrieval --> text["text"]
    qsearch --> library
    qsearch --> views["question_views"]
    analytics["analytics"] --> qsearch
    practice["practice"] --> views
    generation["generation"] --> citations
    generation --> llm
    generation --> library
    mock["mock_exam"] --> marker["evaluation/marker"]
    mock --> views
    marker --> written["evaluation/written"]
    marker --> numerical["evaluation/numerical"]
    marker --> solver
    solver --> units["units"]
    solver --> chemistry["chemistry"]
    numerical --> units
    ocr["ocr"] --> text
```

## 2. Which file do I open first?

| I want to change or understand... | Open first | Then |
|---|---|---|
| A setting, API key name, folder path | [config.py](../backend/app/core/config.py#L12) | `.env.example` |
| A table or column | [models.py](../backend/app/db/models.py) | a new file in `alembic/versions/` |
| An HTTP endpoint | [api/routes/](../backend/app/api/routes/) | [schemas.py](../backend/app/api/schemas.py) |
| A terminal command | [cli.py](../backend/app/cli.py#L208) | the `ingestion/` file it calls |
| How a question is answered | [qa.py](../backend/app/services/qa.py#L242) | `retrieval.py`, `llm.py` |
| Search quality | [retrieval.py](../backend/app/services/retrieval.py#L93) | [library.py](../backend/app/services/library.py#L17), `text.py` |
| Textbook import | [textbooks.py](../backend/app/ingestion/textbooks.py#L138) | `pdf.py`, `cleaning.py`, `structure.py` |
| Past-paper import | [papers.py](../backend/app/ingestion/papers.py#L178) | `reviews.py`, `paper_extractor.py` |
| A new syllabus or subject | [catalog.py](../backend/app/ingestion/catalog.py#L37) | [curriculum.py](../backend/app/ingestion/curriculum.py#L165) |
| Which questions appear in practice | [question_views.py](../backend/app/services/question_views.py#L47) | `practice.py`, `mapping.py` |
| Marking an answer | [marker.py](../backend/app/services/evaluation/marker.py#L179) | `written.py`, `numerical.py` |
| Calculations | [solver.py](../backend/app/services/solver.py#L172) | `units.py`, `chemistry.py` |

All `__init__.py` files under `app/` and `tests/` are empty; they only mark folders as Python packages.

## 3. Entry points

### [app/main.py](../backend/app/main.py)
- **Does:** builds the FastAPI web application.
- **Symbols:** [`lifespan`](../backend/app/main.py#L21) (sets up logging at start), [`create_app`](../backend/app/main.py#L26), `app` (line 70).
- **In / out:** HTTP requests in; JSON, images and files out. Routers are mounted under `/api`. If `frontend/dist` exists when the app is created, it also serves the built web interface and returns `index.html` for unknown non-API paths.
- **Security:** `TrustedHostMiddleware` (line 32) accepts only the host names `localhost`, `127.0.0.1` and `testserver`. Changing `API_HOST` does not widen this list.
- **Error mapping (all HTTP 503):** `LLMUnavailable`; `OperationalError` ("database is not running"); `ProgrammingError` ("database is not set up"); [`LookupError`](../backend/app/main.py#L51).
- **Caution:** Python's `KeyError` and `IndexError` are subclasses of `LookupError`, so such programming errors inside a request are also returned as 503 with the raw key as the message. See section 10.
- **Imported by:** `tests/test_api.py`; loaded by name by `cli.py serve`.

### [app/cli.py](../backend/app/cli.py)
- **Does:** all management commands, run from `backend/` as `.venv\Scripts\python.exe -m app.cli <command>`.
- **Symbols:** [`build_parser`](../backend/app/cli.py#L208), [`main`](../backend/app/cli.py#L251) and one `cmd_*` function per command. Most ingestion imports are lazy, inside the command.
- **Imported by:** nothing.

> **Warning:** every command below marked "writes" changes the database, data files or both.

| Command (arguments) | Function | Effect |
|---|---|---|
| `setup` | [13](../backend/app/cli.py#L13) | Writes schema (`alembic upgrade head`) |
| `import-catalog` | [21](../backend/app/cli.py#L21) | Writes classes, subjects, curricula; replaces learning outcomes |
| `import-textbooks [--key K] [--workers 3]` | [30](../backend/app/cli.py#L30) | **Replaces** each book's pages and chunks, imports exercises (may delete stale ones), applies reviews; OCR cache |
| `import-papers` | [51](../backend/app/cli.py#L51) | Writes or updates questions and schemes, applies reviews |
| `extract-paper FILES --class 9\|10 --year Y [--subject] [--exam-type] [--source-url]` | [58](../backend/app/cli.py#L58) | Copies files to `data/raw/past_papers/`, writes a draft JSON, OCR cache and possibly indexes; no question rows |
| `import-templates` | [86](../backend/app/cli.py#L86) | Writes mock exam patterns |
| `index` | [93](../backend/app/cli.py#L93) | Writes `data/index/` |
| `map` | [102](../backend/app/cli.py#L102) | Writes topic mappings and relevance |
| `ingest` | [111](../backend/app/cli.py#L111) | `setup`, `import-catalog`, `import-textbooks`, `import-papers`, `import-templates`, `index`, `map` |
| `status` | [117](../backend/app/cli.py#L117) | Reads only; prints counts and configured AI providers |
| `review {list,show,approve,reject,set,apply} [id] [--status] [--relevance] [--answer A-D] [--note] [--limit 50]` | [134](../backend/app/cli.py#L134) | `list` and `show` read; the others write |
| `evaluate [--llm]` | [195](../backend/app/cli.py#L195) | Writes `data/processed/evaluation_report.json`; `--llm` calls the AI provider |
| `serve [--port] [--reload]` | [201](../backend/app/cli.py#L201) | Runs uvicorn on `API_HOST:API_PORT` |

Decisions made with `review approve/reject/set` go only to the database. They are not added to `data/curated/reviews.json`, so a rebuilt database loses them, and `reviews.json` overrides them for the same question key. `--answer` changes the letter but not `answer_source` ([line 179](../backend/app/cli.py#L179)).

### [app/evaluate.py](../backend/app/evaluate.py)
- **Does:** measures quality on `data/curated/eval/*.json` (`retrieval`, `out_of_scope`, `numerical`, `matching`).
- **Symbols:** [`retrieval_scores`](../backend/app/evaluate.py#L43), [`citation_accuracy`](../backend/app/evaluate.py#L72), [`coverage_detection`](../backend/app/evaluate.py#L98), [`numerical_accuracy`](../backend/app/evaluate.py#L111), [`matching_accuracy`](../backend/app/evaluate.py#L125), [`marker_sanity`](../backend/app/evaluate.py#L144), [`answer_proxy`](../backend/app/evaluate.py#L159), [`run`](../backend/app/evaluate.py#L186).
- **In / out:** evaluation cases and the real database in; printed summary and a report file out.
- **Side effects:** loads the cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2` (a second model that re-scores search results; downloaded if not cached) even without `--llm`; may write `data/index/`; AI calls only with `--llm`.
- **Note:** it sets `index.reranker = None` at [line 197](../backend/app/evaluate.py#L197). If `RERANKER_MODEL` is configured, the first "hybrid" figure includes it but the measurements after line 197 run without it.
- **Imported by:** `cli.py` (lazy), `tests/test_corpus.py`.

## 4. Core layer

### [core/config.py](../backend/app/core/config.py)
- **Does:** reads settings from environment variables and the root `.env`.
- **Symbols:** `BACKEND_DIR`, `ROOT_DIR` (8-9); [`Settings`](../backend/app/core/config.py#L12) with database URLs, LLM provider order, keys and models, `embedding_model`, `reranker_model`, `ocr_engine`, `data_dir`, server, upload and log settings; properties `raw_dir`, `curated_dir`, `processed_dir`, `index_dir` (39-53); [`get_settings`](../backend/app/core/config.py#L57), cached, so a changed `.env` needs a restart.
- **Out:** one `Settings` object. Keys are `SecretStr`, which hides them when printed.
- **Imported by:** `main.py`, `cli.py`, `evaluate.py`, `db/session.py`, `api/routes/{papers,qa}.py`, `ingestion/{catalog,paper_extractor,papers,reviews,textbooks}.py`, `services/{embeddings,library,llm}.py`, `alembic/env.py`, `tests/{conftest,test_api,test_corpus,test_llm}.py`.
- **Side effects:** reads `.env`.

### [core/logging.py](../backend/app/core/logging.py)
- **Does:** console logging that replaces strings looking like API keys with `[redacted]`.
- **Symbols:** [`RedactSecrets`](../backend/app/core/logging.py#L8) (pattern on line 5 covers Gemini, Groq, OpenRouter and `Bearer` forms), [`configure_logging`](../backend/app/core/logging.py#L16).
- **Imported by:** `main.py`, `cli.py`, `tests/test_llm.py`.
- **Side effects:** replaces all handlers on the root logger; sets `httpx` to warnings only. A new provider with a different key format needs a new pattern.

## 5. Database layer

### [db/models.py](../backend/app/db/models.py)
- **Does:** defines all 20 tables as ORM classes, plus allowed-value lists.
- **Constants (12-16):** `RELEVANCE_STATUSES`, `PRACTICE_ELIGIBLE` (`current`, `modified`, `moved`), `SOURCE_TYPES`, `QUESTION_TYPES`, `REVIEW_STATUSES`.
- **Classes:** `SchoolClass` 23, `Subject` 30, `CurriculumVersion` 38, `SourceDocument` 49, `Textbook` 69, `CurriculumChapter` 87, `CurriculumTopic` 107, `LearningOutcome` 118, `TextbookChapter` 132, `TextbookSection` 143, `TextbookPage` 153, `TextbookChunk` 165, `PastPaper` 182, `Question` 201 (`also_accepted` at [218](../backend/app/db/models.py#L218)), `MarkingScheme` 240, `QuestionTopicMapping` 250, `QuestionRelevance` 265, `MockExamTemplate` 277, `MockExam` 295, `MockExamQuestion` 309.
- **Note:** the status lists are not enforced by database constraints; the columns are plain strings.
- **Imported by:** almost everything that touches data: `alembic/env.py`, `cli.py`, `evaluate.py`, `api/routes/{meta,papers,practice}.py`, `ingestion/{catalog,common,exercises,mapping,papers,reviews,textbooks}.py`, `services/{analytics,citations,generation,library,mock_exam,practice,qa,question_search,question_views}.py`, `services/evaluation/marker.py`, `tests/{test_api,test_corpus,test_database,test_evaluation,test_physics,test_reviews}.py`.
- **Side effects:** none by itself.

### [db/session.py](../backend/app/db/session.py)
- **Does:** creates the database connection pool and sessions (a session is one unit of database work).
- **Symbols:** [`get_engine`](../backend/app/db/session.py#L12) (5-second connect timeout), `_factory` 17, [`get_session`](../backend/app/db/session.py#L21) (for web requests; does **not** commit), [`session_scope`](../backend/app/db/session.py#L28) (commits on success, rolls back on error).
- **Imported by:** `api/deps.py`, `cli.py`, `evaluate.py`, `tests/test_corpus.py`.
- **Side effects:** network connection to PostgreSQL. Services that write during a request must call `session.commit()` themselves.

## 6. API layer

Route functions are thin: validate input, call a service, return the result.

### [api/deps.py](../backend/app/api/deps.py)
Re-exports `get_session`, `get_library`, `get_router`, `Library`, `LLMRouter` so tests can replace them in one place. Imported by the four route files and `tests/test_api.py`.

### [api/schemas.py](../backend/app/api/schemas.py)
- **Does:** Pydantic models (typed, validated request bodies). Invalid input gets HTTP 422.
- **Symbols:** `Scoped` 12 (`class_level` is limited to 9 or 10; `subject` is any lower-case code, default `chemistry`), [`QARequest`](../backend/app/api/schemas.py#L17), `ChatMessage` 23, [`FollowUpRequest`](../backend/app/api/schemas.py#L28), `PracticeRequest` 40, `GenerateRequest` 52, `EvaluateRequest` 59, `MockCreateRequest` 65, `MockSubmitRequest` 70, `SolveRequest` 75.
- **Imported by:** `api/routes/practice.py`, `api/routes/qa.py`.

### Route files

All are imported only by `main.py`. "UI" says whether [client.ts](../frontend/src/api/client.ts) is actually called by a screen.

| Method and path (`/api` prefix) | Function | Calls | Writes | UI |
|---|---|---|---|---|
| **[meta.py](../backend/app/api/routes/meta.py)** | | | | |
| GET `/health` | [14](../backend/app/api/routes/meta.py#L14) | `select 1` | no | `start.ps1` only |
| GET `/meta` | [20](../backend/app/api/routes/meta.py#L20) | queries, `current_curriculum`, `LLMRouter.describe` | no | yes |
| GET `/chapters/{id}/outcomes` | [79](../backend/app/api/routes/meta.py#L79) | ORM | no | no caller |
| **[qa.py](../backend/app/api/routes/qa.py)** | | | | |
| POST `/qa` | [16](../backend/app/api/routes/qa.py#L16) | `AnswerService.answer` | no (AI call) | yes |
| POST `/qa/follow-up` | [29](../backend/app/api/routes/qa.py#L29) | `AnswerService.follow_up` | no (AI call) | yes |
| POST `/ocr` | [42](../backend/app/api/routes/qa.py#L42) | `ocr.read_photo`; 413 over `MAX_UPLOAD_MB` | image not saved | yes |
| GET `/solver/formulas` | [55](../backend/app/api/routes/qa.py#L55) | `solver.FORMULAS` | no | no |
| POST `/solver/solve` | [64](../backend/app/api/routes/qa.py#L64) | `solve` or `solve_text` (chemistry) | no | no |
| **[papers.py](../backend/app/api/routes/papers.py)** | | | | |
| GET `/questions/search` | [38](../backend/app/api/routes/papers.py#L38) | `search_questions` | index files possible | yes |
| GET `/questions` (`ids`, `keys`, or `paper_id`+`class_level`) | [47](../backend/app/api/routes/papers.py#L47) | queries | no | `keys`, `paper_id` |
| GET `/questions/{id}/related` | [67](../backend/app/api/routes/papers.py#L67) | `related_to` | index files possible | yes |
| GET `/papers` | [73](../backend/app/api/routes/papers.py#L73) | queries | no | yes |
| GET `/documents` | [102](../backend/app/api/routes/papers.py#L102) | queries | no | no caller |
| GET `/documents/{id}` | [132](../backend/app/api/routes/papers.py#L132) | counts PDF pages | no | yes |
| GET `/documents/{id}/pages/{page}/image` | [144](../backend/app/api/routes/papers.py#L144) | renders JPEG | no | yes |
| GET `/documents/{id}/file` | [154](../backend/app/api/routes/papers.py#L154) | sends original file | no | no |
| GET `/textbooks/{id}/pages/{page}/image` | [159](../backend/app/api/routes/papers.py#L159) | printed page to PDF page, renders | no | yes |
| GET `/analytics` | [173](../backend/app/api/routes/papers.py#L173) | `analytics` | index files possible | yes |
| **[practice.py](../backend/app/api/routes/practice.py)** | | | | |
| POST `/practice/session` | [21](../backend/app/api/routes/practice.py#L21) | `practice_session` | no | yes |
| POST `/practice/generate` | [31](../backend/app/api/routes/practice.py#L31) | `generate_questions` | **yes** (AI call) | yes |
| POST `/evaluate` | [43](../backend/app/api/routes/practice.py#L43) | `evaluate` | no (AI call if `use_ai`) | yes |
| GET `/mock/templates` | [54](../backend/app/api/routes/practice.py#L54) | ORM | no | yes |
| POST `/mock/exams` | [67](../backend/app/api/routes/practice.py#L67) | `build_mock_exam`, `exam_view` | **yes** | yes |
| GET `/mock/exams/{id}` | [76](../backend/app/api/routes/practice.py#L76) | `exam_view` | no | no |
| POST `/mock/exams/{id}/submit` | [84](../backend/app/api/routes/practice.py#L84) | `grade_mock_exam` | no (AI calls if `use_ai`) | yes |

Any route that searches may build the indexes and write `data/index/` on first use.

File protection in `papers.py`: [`_source_path`](../backend/app/api/routes/papers.py#L22) refuses paths outside `data/raw`; `_file_response` (114) allows only PDF, JPEG and PNG; `_page_image` (122) renders at 110 DPI. `search`, `browse` and `papers` hard-code `class_level` between 9 and 10.

## 7. Ingestion layer (content import, command line only)

Helpers `upsert` mean "update the row with this key, or insert it".

### [ingestion/common.py](../backend/app/ingestion/common.py)
- **Symbols:** [`lookup`](../backend/app/ingestion/common.py#L11) (fetch or raise `LookupError`), [`upsert`](../backend/app/ingestion/common.py#L19), [`upsert_source`](../backend/app/ingestion/common.py#L31).
- **Imported by:** `ingestion/{catalog,exercises,mapping,papers,textbooks}.py`.
- **Side effects:** database writes (flushes; the caller commits).

### [ingestion/catalog.py](../backend/app/ingestion/catalog.py)
- **Does:** loads `data/curated/catalog.json` (subjects, classes, curriculum versions, syllabi, extra documents) and `mock_templates.json`.
- **Symbols:** [`load_catalog`](../backend/app/ingestion/catalog.py#L18), [`import_catalog`](../backend/app/ingestion/catalog.py#L22), [`_import_syllabus`](../backend/app/ingestion/catalog.py#L37), `import_extra_documents` 83 (subject defaults to `chemistry`), [`validate_template`](../backend/app/ingestion/catalog.py#L96) (marks must add up), [`import_templates`](../backend/app/ingestion/catalog.py#L113) (`verified` only if the source document is registered).
- **Side effects:** upserts subjects, classes, curricula, chapters, topics, source documents, templates; **deletes and re-inserts** learning outcomes per parsed chapter ([line 72](../backend/app/ingestion/catalog.py#L72)). A missing syllabus PDF only logs a warning.
- **Limitation:** chapters are held in a dictionary keyed by chapter number only ([line 41](../backend/app/ingestion/catalog.py#L41)). A subject whose Class 10 numbering restarts at 1 would collide. See [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md).
- **Imported by:** `cli.py` (lazy), `tests/conftest.py`, `tests/test_database.py`.

### [ingestion/curriculum.py](../backend/app/ingestion/curriculum.py)
- **Does:** parses syllabus PDFs into topics and student learning outcomes.
- **Symbols:** `ParsedOutcome` 20, `ParsedChapter` 27, [`parse_curriculum_text`](../backend/app/ingestion/curriculum.py#L32) (Chemistry layout; accepts chapters 1-16), [`parse_physics_text`](../backend/app/ingestion/curriculum.py#L113), [`parse_curriculum_pdf`](../backend/app/ingestion/curriculum.py#L165).
- **In / out:** PDF and layout name to `{chapter number: ParsedChapter}`. Only `chemistry` and `physics` layouts exist; another name raises `KeyError`. A new subject needs a new parser.
- **Imported by:** `ingestion/catalog.py`, `tests/test_ingestion.py`, `tests/test_physics.py`. No side effects.

### [ingestion/textbooks.py](../backend/app/ingestion/textbooks.py)
- **Does:** imports one textbook described in the catalogue.
- **Symbols:** [`validate_manifest`](../backend/app/ingestion/textbooks.py#L18), [`printed_page`](../backend/app/ingestion/textbooks.py#L29) (PDF page minus offset, with `offset_changes`), [`apply_transcriptions`](../backend/app/ingestion/textbooks.py#L42) (typed text replaces OCR for listed pages if the file exists), [`store_textbook`](../backend/app/ingestion/textbooks.py#L58), [`import_textbook`](../backend/app/ingestion/textbooks.py#L138).
- **Side effects:** **deletes** the book's chunks, pages and chapters (sections cascade) and inserts new ones; keeps the `textbooks` row and its questions. Writes the OCR cache; hashes the PDF.
- **Imported by:** `cli.py` (lazy), `tests/{conftest,test_database,test_physics}.py`.

### [ingestion/pdf.py](../backend/app/ingestion/pdf.py)
- **Does:** extracts text page by page, using OCR (optical character recognition) for scanned pages.
- **Symbols:** `PageText` 26, `file_sha256` 33, [`is_scanned`](../backend/app/ingestion/pdf.py#L41) (under 80 characters of text and has an image), `render_page` 46 (150 DPI), [`extract_page`](../backend/app/ingestion/pdf.py#L51), `_init_worker` 65, `_work` 73, [`extract_document`](../backend/app/ingestion/pdf.py#L82) (parallel processes).
- **Side effects:** writes one JSON per page to the cache folder; may download the OCR model.
- **Caution:** the cache is matched by folder name and page number only, not by file contents ([lines 86-87](../backend/app/ingestion/pdf.py#L86)). Replacing a PDF under the same textbook `key` reuses the old text. The folder is `data/processed/ocr/<key>/`; for past papers it is `paper-<file stem>`.
- **Imported by:** `ingestion/{catalog,paper_extractor,papers,textbooks}.py`, `tests/{conftest,test_ingestion,test_physics}.py`.

### [ingestion/cleaning.py](../backend/app/ingestion/cleaning.py)
- **Symbols:** `_NOISE` patterns (8; watermarks and running headers, some specific to the current books), `normalise` 23, [`clean_line`](../backend/app/ingestion/cleaning.py#L28), `clean_page` 39, `join_lines` 43 (repairs hyphenation).
- **Imported by:** `ingestion/{exercises,structure,textbooks}.py`, `evaluate.py` (lazy), `tests/test_ingestion.py`. No side effects.

### [ingestion/structure.py](../backend/app/ingestion/structure.py)
- **Does:** splits a chapter into sections and chunks, tracking printed pages.
- **Symbols:** `TARGET_WORDS=170`, `MAX_WORDS=230`, `OVERLAP_WORDS=30` (7-9), `Section` 21, `Chunk` 28, `ChapterStructure` 37, `match_heading` 42, [`structure_chapter`](../backend/app/ingestion/structure.py#L54) (marks chunks `body`, `summary` or `exercise`; the last two are detected only in the final 40% of pages).
- **Imported by:** `ingestion/textbooks.py`, `tests/test_ingestion.py`. No side effects.

### [ingestion/exercises.py](../backend/app/ingestion/exercises.py)
- **Does:** parses end-of-chapter questions from stored page text.
- **Symbols:** `ExerciseItem` 33, `item_number` 46, [`parse_mcq`](../backend/app/ingestion/exercises.py#L54), `split_printed_answer` 74, [`parse_exercises`](../backend/app/ingestion/exercises.py#L82), [`import_exercises`](../backend/app/ingestion/exercises.py#L136).
- **In / out:** textbook row and catalogue entry (including `exercise_answer_key` with `suspect` items) in; count of questions out. Key format: `<book>-ex-<chapter>-<type>-<number>`.
- **Side effects:** upserts questions; **deletes** unreviewed or flagged ones no longer parsed (their mappings and mock-exam entries cascade). `verified` and `rejected` rows are left alone.
- **Imported by:** `cli.py` (lazy), `tests/{test_database,test_ingestion}.py`.

### [ingestion/papers.py](../backend/app/ingestion/papers.py)
- **Does:** imports `data/curated/papers/*.json`. A file with a `paper` key is a model paper; otherwise past papers.
- **Symbols:** [`HUMAN_STATUSES`](../backend/app/ingestion/papers.py#L20), `PaperValidationError` 23, `validate_question` 27, [`_save_question`](../backend/app/ingestion/papers.py#L40), `_paper_row` 60 (curriculum defaults to `NC-2006`), `_document` 74, [`import_past_file`](../backend/app/ingestion/papers.py#L90), [`import_model_file`](../backend/app/ingestion/papers.py#L141), `import_paper_file` 178, [`import_all_papers`](../backend/app/ingestion/papers.py#L186). Publisher and title strings name BISE Peshawar in code.
- **Side effects:** upserts source documents, past papers, questions and marking schemes. For human-reviewed questions the answer fields are preserved; question text and marking points are still overwritten (then `apply_reviews` re-applies file decisions). Questions removed from a JSON file are **not** deleted.
- **Imported by:** `cli.py` (lazy), `ingestion/exercises.py`, `tests/{conftest,test_database,test_physics,test_reviews}.py`.

### [ingestion/paper_extractor.py](../backend/app/ingestion/paper_extractor.py)
- **Does:** turns a new paper (PDF or photos) into a draft JSON for a person to check.
- **Symbols:** [`parse_paper_text`](../backend/app/ingestion/paper_extractor.py#L33) (needs `SECTION A/B/C` headings), `read_files` 86, `build_draft` 103 (answers left empty, short marks set to 4), [`extract_paper`](../backend/app/ingestion/paper_extractor.py#L120).
- **Side effects:** OCR cache; copies originals to `data/raw/past_papers/` (refuses to overwrite); writes `data/curated/papers/drafts/<subject>_<level>_<year>_<type>.json`. The importer's `*.json` search does not enter `drafts/`.
- **Imported by:** `cli.py` (lazy), `tests/test_ingestion.py`.

### [ingestion/reviews.py](../backend/app/ingestion/reviews.py)
- **Does:** applies decisions from `data/curated/reviews.json`.
- **Symbols:** `STATUS` 22 (`approve`, `reject`, `hold`, `release`), `ReviewError` 25, `_correct_points` 29, [`apply_decision`](../backend/app/ingestion/reviews.py#L41), [`apply_reviews`](../backend/app/ingestion/reviews.py#L63).
- **Side effects:** updates answers, `also_accepted`, review status, notes, marking points. One invalid decision raises and rolls back the surrounding command. Removing a decision from the file does not undo it.
- **Imported by:** `cli.py` (lazy), `ingestion/papers.py`, `tests/test_reviews.py`.

### [ingestion/mapping.py](../backend/app/ingestion/mapping.py)
- **Does:** assigns each question to a curriculum chapter and topic and decides relevance.
- **Symbols:** thresholds (21-23), [`map_questions`](../backend/app/ingestion/mapping.py#L26).
- **In / out:** session, `Library`, curriculum in; counts by status out.
- **Side effects:** upserts `question_topic_mappings` and `question_relevance` for every question whose relevance is not `reviewed=True`, including AI-generated ones (their chosen topic can be replaced). Runs the embedding model; may write indexes.
- **Imported by:** `cli.py` (lazy), `tests/{conftest,test_database}.py`.

## 8. Services layer (the application logic)

### Search

**[services/text.py](../backend/app/services/text.py)** - shared tokenising. `STOPWORDS` 4, `INSTRUCTION_WORDS` 13, `normalise_formulas` 23, [`fix_ocr_confusions`](../backend/app/services/text.py#L27) (chemistry-specific repairs), `stem` 42, [`tokens`](../backend/app/services/text.py#L52), `content_set` 56, `core_words` 60, `entities` 66 (numbers and formulas), `sentences` 73. Imported by `ingestion/{cleaning,mapping,paper_extractor}.py`, `services/{ocr,qa,question_search,retrieval}.py`, `services/evaluation/written.py`, `tests/{conftest,test_retrieval}.py`. No side effects.

**[services/embeddings.py](../backend/app/services/embeddings.py)** - turns text into vectors. `Embedder` interface 15, [`SentenceTransformerEmbedder`](../backend/app/services/embeddings.py#L26) (CPU; adds a query prefix for BGE models), `get_embedder` 50 (cached). In: strings; out: unit-length float arrays. Network: downloads the model only if it is not cached. Imported by `services/{library,retrieval}.py`, `services/evaluation/written.py`, `tests/test_retrieval.py` (lazy).

**[services/retrieval.py](../backend/app/services/retrieval.py)** - hybrid search: FAISS (vector similarity) plus BM25 (keyword ranking), merged by reciprocal rank fusion (adding `1/(60+rank)` from each list). `Document` 24, `Hit` 31, `_fingerprint` 38, [`HybridIndex`](../backend/app/services/retrieval.py#L45) with `_load_or_build` 64, `words` 87, `vector` 90, [`search`](../backend/app/services/retrieval.py#L93); `cross_encoder_reranker` 141. In: documents, query, filter function; out: `Hit(id, score, dense, keyword)`. Writes `<name>.faiss` and `<name>.json` when given a folder, reusing them while the fingerprint (model name, ids, texts) matches. Imported by `evaluate.py`, `services/{library,qa}.py`, `tests/test_retrieval.py`.

**[services/library.py](../backend/app/services/library.py)** - holds the two indexes for the running process. [`chunk_documents`](../backend/app/services/library.py#L17) (active textbooks; heading added to text), `question_search_text` 50, [`question_documents`](../backend/app/services/library.py#L54) (excludes rejected), [`Library`](../backend/app/services/library.py#L77) with `chunks` 96, `questions` 106, `refresh` 112; `get_library` 119. Reads the database on first use; writes `data/index/` unless `persist=False`. **A running server keeps old indexes after a command-line import: restart it.** `refresh` is called by `cli.py index` (a separate process) and by `generation.py` (inside the server, only when questions are generated), so an import alone never updates the server. Imported by `api/deps.py`, `cli.py` (lazy), `evaluate.py`, `ingestion/mapping.py`, `services/{analytics,generation,mock_exam,qa,question_search}.py`, `services/evaluation/marker.py`, `tests/{conftest,test_corpus}.py`.

### Answering

**[services/llm.py](../backend/app/services/llm.py)** - calls AI providers with fallback. `LLMUnavailable` 16, `LLMResult` 21, `Provider` interface 27, [`GeminiProvider`](../backend/app/services/llm.py#L34), [`OpenAICompatibleProvider`](../backend/app/services/llm.py#L58) (Groq, OpenRouter, Ollama), [`build_providers`](../backend/app/services/llm.py#L82) (only those with a key or model, in `LLM_PROVIDER_ORDER`), [`LLMRouter`](../backend/app/services/llm.py#L102) (`complete` 113, `complete_json` 132), `parse_json_object` 140, `get_router` 158. In: system and user prompt; out: text or parsed JSON, else `LLMUnavailable`. **Network:** HTTPS to Google, Groq, OpenRouter, or the local Ollama address. A reply that arrives but cannot be parsed as JSON raises without trying the next provider. Imported by `main.py`, `api/deps.py`, `cli.py` (lazy), `evaluate.py`, `services/{generation,mock_exam,qa}.py`, `services/evaluation/{marker,written}.py`, `tests/{conftest,test_api,test_corpus,test_evaluation,test_llm,test_qa}.py`.

**[services/qa.py](../backend/app/services/qa.py)** - question answering. Thresholds (28-35), prompts `_SYSTEM` 43, `_GENERAL_SYSTEM` 60, `_CHAT_SYSTEM` 76; `QAResponse` 100; [`relevant`](../backend/app/services/qa.py#L114); [`plain_maths`](../backend/app/services/qa.py#L143); [`verify_citations`](../backend/app/services/qa.py#L164); `_checked` 191; [`AnswerService`](../backend/app/services/qa.py#L200): `retrieve` 204, `_scheme` 215, `_other_class` 232 (assumes the other class is `19 - level`), [`answer`](../backend/app/services/qa.py#L242), `_written_or_quoted` 256, [`follow_up`](../backend/app/services/qa.py#L279), `_explanation` 319, `_from_knowledge` 347, `_from_textbook` 366, `_quoted` 394, `_extract` 400. In: question and scope; out: `QAResponse` (answer, citations, notices, marking scheme, calculation, past questions). No database writes; AI calls when configured. Imported by `api/routes/qa.py`, `evaluate.py`, `tests/{test_corpus,test_qa}.py`.

**[services/citations.py](../backend/app/services/citations.py)** - [`chunk_citations`](../backend/app/services/citations.py#L8): chunk ids to citation dictionaries (`S1`, `S2`...) built only from stored rows; unknown ids are skipped. Imported by `services/{generation,qa}.py`, `services/evaluation/marker.py`. Read only.

**[services/arithmetic.py](../backend/app/services/arithmetic.py)** - [`calculation_problems`](../backend/app/services/arithmetic.py#L42): finds simple `a × b = c` or `a ÷ b = c` statements wrong by more than 5% (skips prefixed units and longer expressions). Imported by `services/qa.py`, `tests/test_qa.py`. No side effects.

**[services/ocr.py](../backend/app/services/ocr.py)** - OCR for scans and photos. `Box` 12, [`RapidOcrEngine`](../backend/app/services/ocr.py#L28) (downloads an English recognition model from Hugging Face on first use), `EasyOcrEngine` 54 and `TesseractEngine` 72 (optional; their packages are not in `requirements.txt` and no test covers them), `get_engine` 104, [`reading_order`](../backend/app/services/ocr.py#L110), `InvalidImage` 160, `prepare_photo` 168, [`read_photo`](../backend/app/services/ocr.py#L198). In: image bytes or array; out: `OcrResult(text, confidence, warnings)`. Imported by `api/routes/qa.py`, `ingestion/{paper_extractor,pdf}.py`, `tests/{test_api,test_ocr}.py`.

### Questions, practice and exams

**[services/question_views.py](../backend/app/services/question_views.py)** - the shared question filters and public format. `SOURCE_LABELS` 10, `load_options` 18, [`current_curriculum`](../backend/app/services/question_views.py#L30) (the row with `is_default`), `base_query` 37, [`eligible_query`](../backend/app/services/question_views.py#L47), `mapping_for` 69, [`public_question`](../backend/app/services/question_views.py#L73) (never includes answers). Imported by `api/routes/{meta,papers,practice}.py`, `cli.py` (lazy), `services/{analytics,generation,mock_exam,practice,question_search}.py`, `tests/{conftest,test_database,test_evaluation,test_reviews}.py`. Read only.

**[services/question_search.py](../backend/app/services/question_search.py)** - past-paper matching; see [PAPER_MATCHING_AND_PAGES.md](PAPER_MATCHING_AND_PAGES.md). Thresholds (15-22), `topic_words` 25, `mentions` 34, `overlap` 43, [`relation`](../backend/app/services/question_search.py#L48), `_matches` 66, [`search_questions`](../backend/app/services/question_search.py#L93), [`close_questions`](../backend/app/services/question_search.py#L113), [`related_to`](../backend/app/services/question_search.py#L133), `repeated_groups` 158. Out: groups `repeated`, `similar`, `related`, or a short list. Imported by `api/routes/papers.py`, `evaluate.py`, `services/{analytics,generation,mock_exam,qa}.py`, `tests/{test_database,test_retrieval}.py`. Read only.

**[services/analytics.py](../backend/app/services/analytics.py)** - [`analytics`](../backend/app/services/analytics.py#L15): counts by chapter, topic and year, plus repeated questions (top 25 topics, top 50 repeats). The note about 2024 marks (line 74) is fixed text. Imported by `api/routes/papers.py`, `tests/test_database.py`. Read only.

**[services/practice.py](../backend/app/services/practice.py)** - [`practice_session`](../backend/app/services/practice.py#L17): modes `chapter`, `topic`, `past_paper`, `weak`, `random`; unseen questions first; no repeated wording. `PracticeError` 13. Imported by `api/routes/practice.py`, `tests/test_database.py`. Read only.

**[services/generation.py](../backend/app/services/generation.py)** - AI-written practice questions. `_SYSTEM` 19, `_RULES` 25, [`validate_generated`](../backend/app/services/generation.py#L39) (the quoted evidence must appear in the cited passage), [`generate_questions`](../backend/app/services/generation.py#L66). **Network:** one AI call. **Writes** questions, schemes, mappings and relevance (status `current`, `reviewed=False`), commits, then refreshes the indexes. The duplicate check ([line 105](../backend/app/services/generation.py#L105)) and the question key (line 114) ignore the subject. Imported by `api/routes/practice.py` only.

**[services/mock_exam.py](../backend/app/services/mock_exam.py)** - `SOURCE_PRIORITY` 18, `MockExamError` 21, `_Bank` 25, [`build_mock_exam`](../backend/app/services/mock_exam.py#L49), `exam_view` 122, [`grade_mock_exam`](../backend/app/services/mock_exam.py#L146). Building **writes** `mock_exams` and `mock_exam_questions` and commits; nothing deletes old exams. Grading writes nothing but may call the AI once or more per written answer. Long-question parts are labelled `"ab"[index]` (line 89), so a template with three parts in one question would raise `IndexError`. Imported by `api/routes/practice.py`, `tests/{test_corpus,test_database}.py`.

### Marking

**[services/evaluation/marker.py](../backend/app/services/evaluation/marker.py)** - chooses the marking method. `ANSWER_SOURCE_NOTES` 15, `Evaluation` 27, `_references` 43, [`_mark_mcq`](../backend/app/services/evaluation/marker.py#L55) (uses `also_accepted`), `_numeric_targets` 82, [`_mark_numerical`](../backend/app/services/evaluation/marker.py#L92), `_estimate_without_scheme` 141, [`evaluate`](../backend/app/services/evaluation/marker.py#L179). Order: MCQ, self-marked diagram, numerical, no scheme (AI estimate or self-assessment), rubric with optional AI. No writes. Imported by `api/routes/practice.py`, `services/mock_exam.py`, `tests/{test_evaluation,test_physics,test_reviews}.py`.

**[services/evaluation/written.py](../backend/app/services/evaluation/written.py)** - marks against rubric points. Thresholds (20-21), `PointResult` 25, `_signals` 42, `_fraction` 59, `half_mark` 72, [`deterministic_mark`](../backend/app/services/evaluation/written.py#L86), [`ai_mark`](../backend/app/services/evaluation/written.py#L111) (the AI must quote the student's words; unverifiable awards fall back to the keyword result). AI call only in `ai_mark`. Imported by `evaluate.py`, `services/evaluation/marker.py`, `tests/test_evaluation.py`.

**[services/evaluation/numerical.py](../backend/app/services/evaluation/numerical.py)** - `FoundValue` 18, [`find_values`](../backend/app/services/evaluation/numerical.py#L23), `close` 35 (2% tolerance), `NumericCheck` 41, [`check_value`](../backend/app/services/evaluation/numerical.py#L50) (converts units of the same kind). Imported by `services/evaluation/marker.py`, `tests/{test_physics,test_solver}.py`. No side effects.

### Calculation

**[services/solver.py](../backend/app/services/solver.py)** - fixed formula library; never evaluates user or AI expressions. `SolverError` 16, data classes (20-50), `fmt` 53, compute functions (61-164), [`FORMULAS`](../backend/app/services/solver.py#L172) (9 chemistry, 3 physics), [`solve`](../backend/app/services/solver.py#L205), `extract_quantities` 291, `extract_formulas` 305, [`solve_text`](../backend/app/services/solver.py#L319). `solve_text` returns nothing for any subject other than chemistry (line 323): reading physics question text is **Not implemented**. Imported by `api/routes/qa.py`, `evaluate.py`, `services/qa.py`, `services/evaluation/marker.py`, `tests/{test_physics,test_solver}.py`.

**[services/units.py](../backend/app/services/units.py)** - `UnitError` 5, `Unit` 10, [`UNITS`](../backend/app/services/units.py#L17), `ALIASES` 42, `canonical_unit` 62, `to_base` 72, `from_base` 82. Imported by `services/solver.py`, `services/evaluation/numerical.py`, `tests/test_solver.py`.

**[services/chemistry.py](../backend/app/services/chemistry.py)** - `ATOMIC_MASS` 4 (rounded school values, limited element set), `FormulaError` 14, [`element_counts`](../backend/app/services/chemistry.py#L18), `molar_mass` 55. Imported by `services/solver.py`, `tests/test_solver.py`.

## 9. Configuration, migrations and tests

### Configuration files

| File | Content | Used by |
|---|---|---|
| [alembic.ini](../backend/alembic.ini) | Migration folder and import path; no database URL | `cli.py setup`, `tests/conftest.py`, the `alembic` tool |
| [alembic/env.py](../backend/alembic/env.py) | Connects using `config.attributes["database_url"]` or `DATABASE_URL`; compares column types. Online mode only | Alembic |
| [alembic/script.py.mako](../backend/alembic/script.py.mako) | Template for new migration files | `alembic revision` |
| [0001_initial_schema.py](../backend/alembic/versions/0001_initial_schema.py) | Creates all tables and two indexes. **Downgrade drops every table** | Alembic |
| [0002_also_accepted.py](../backend/alembic/versions/0002_also_accepted.py) | Adds `questions.also_accepted`. The local database reports revision `0002` | Alembic |
| [pytest.ini](../backend/pytest.ini) | Test folder; markers `models` (needs models) and `corpus` (needs imported content). Neither is excluded by default | pytest |
| [requirements.txt](../backend/requirements.txt) | Pinned packages; comment says tested with Python 3.12. `huggingface_hub` is imported by `ocr.py` but arrives only indirectly | [setup.ps1](../scripts/setup.ps1) |

To add a column: edit `models.py`, then add a migration. `.venv\Scripts\python.exe -m alembic revision --autogenerate -m "..."` (run in `backend/`) writes a draft file by comparing models with the database; review it, then `-m app.cli setup` applies it (**changes the database**).

### Tests

Commands (from `README.md`, run in `backend/`): `.venv\Scripts\python.exe -m pytest` (everything) and `-m pytest -m "not models and not corpus"` (fast). There are 127 test functions; some are parametrised (run once per input). Pass or fail status is **Not verified** here.

> **Warning:** tests that use the database run `DROP SCHEMA public CASCADE` on `TEST_DATABASE_URL` ([conftest.py](../backend/tests/conftest.py#L72)). The guard only compares the two URL strings. If they are spelled differently but point to the same database (for example `localhost` and `127.0.0.1`), real data is destroyed.

> **Caution:** [test_corpus.py](../backend/tests/test_corpus.py) uses the real database. It rolls database changes back, but it uses the persistent `Library`, so it can write `data/index/`.

| File (functions) | What it protects |
|---|---|
| [conftest.py](../backend/tests/conftest.py) | Shared fixtures: `FakeEmbedder` 29, `FakeProvider` 48, `engine` 73, `db` 92 (rolled back), invented `CATALOG`/`BOOK`/`PAGES`/`PAST`/`MODEL`/`TEMPLATE`, `seeded` 195 |
| [test_api.py](../backend/tests/test_api.py) (13) | Endpoints, validation, no keys in `/meta`, path escape refused, page previews, generation evidence check, upload limits, host restriction |
| [test_corpus.py](../backend/tests/test_corpus.py) (7) | Real content: chunks inside chapters, chapter coverage (Chemistry 1-16, Physics 1-18), retrieval and numerical targets, citations on cited pages, original files present, four real mock patterns |
| [test_database.py](../backend/tests/test_database.py) (24) | Import and re-import safety, human decisions preserved, eligibility by curriculum, analytics, search, practice modes, mock building and grading |
| [test_evaluation.py](../backend/tests/test_evaluation.py) (8) | MCQ, numerical and rubric marking; AI marks need quoted evidence, are capped, and fall back on failure |
| [test_ingestion.py](../backend/tests/test_ingestion.py) (12) | Scan detection, OCR cache (`models`), cleaning, chunking, exercise and paper parsers, Chemistry syllabus parser |
| [test_llm.py](../backend/tests/test_llm.py) (6) | Provider order and fallback, key never in URL, JSON parsing, log redaction (no network) |
| [test_ocr.py](../backend/tests/test_ocr.py) (6) | Image validation, resizing, reading order; two `models` tests (one needs the `arial.ttf` font) |
| [test_physics.py](../backend/tests/test_physics.py) (9) | Physics syllabus parser, page offsets, transcriptions, units, working marks, answer provenance |
| [test_qa.py](../backend/tests/test_qa.py) (22) | Invented citations removed, labelled AI answers, refusals, fallback to textbook, LaTeX cleanup, arithmetic check, follow-ups |
| [test_retrieval.py](../backend/tests/test_retrieval.py) (6) | Ranking and filters, index persistence, tokens, repeated/similar/related; one `models` test |
| [test_reviews.py](../backend/tests/test_reviews.py) (4) | Review decisions, `release` and `also_accept`, bad decisions refused |
| [test_solver.py](../backend/tests/test_solver.py) (10) | Chemistry numericals, refusal to guess, formula and unit validation, rejection of code-like input, value and unit checking |

`services/generation.py` is tested only through `test_api.py`. No test imports `cli.py`.

## 10. Dead, unused and fragile code

"Unused" means no read was found in `backend/app` (and, where stated, tests). Nothing was removed.

### Unused code

| Item | Evidence |
|---|---|
| [`SOURCE_TYPES`, `QUESTION_TYPES`](../backend/app/db/models.py#L14) | Never referenced; `schemas.py` repeats the values |
| [`relation(..., same_chapter)`](../backend/app/services/question_search.py#L48) | No caller passes it, so the `0.68` branch never runs |
| [`Hit.score`](../backend/app/services/retrieval.py#L33) | Set, never read |
| [`TARGETS["answer_correctness"]`](../backend/app/evaluate.py#L25) | Copied into the report, never compared |
| `log` in [qa.py](../backend/app/services/qa.py#L25), [library.py](../backend/app/services/library.py#L14), [generation.py](../backend/app/services/generation.py#L17), [written.py](../backend/app/services/evaluation/written.py#L18) | Declared, never called |
| `joinedload(PastPaper.source)` in [question_views.py](../backend/app/services/question_views.py#L22) and [papers.py](../backend/app/api/routes/papers.py#L78) | Loaded, but `paper.source` is read only by a test |
| `EasyOcrEngine`, `TesseractEngine` | Reachable only through `OCR_ENGINE`; optional |
| `/solver/*`, `/documents/{id}/file`, GET `/mock/exams/{id}`, `/documents`, `/chapters/{id}/outcomes` | No frontend screen calls them (the last two have unused client functions) |

### Columns that are stored but not used

| Column(s) | State |
|---|---|
| `questions.original_topic`, `learning_outcomes.topic_id` | Never written or read by the application |
| `textbooks.page_offset`, `textbooks.noc_reference`, `textbook_pages.extraction`, `textbook_pages.confidence`, `textbook_chunks.position`, `textbook_sections.start_page`, `textbook_sections.position`, `questions.source_page`, `questions.evidence`, `marking_schemes.source_document_id`, `question_topic_mappings.confidence`, `question_topic_mappings.method`, `question_relevance.method`, `source_documents.sha256`, `source_documents.subject_code` | Written, never read back |
| `past_papers.curriculum_version_id`, `mock_exam_templates.curriculum_version_id` | Written; the application never filters or reads by them |
| `textbook_chapters.start_page` / `end_page` | Read back only by `test_corpus.py` |
| `question_topic_mappings.review_status` | Only ever `unreviewed`, never read |
| `source_documents.added_at`, `questions.created_at`, `mock_exams.created_at` | Database timestamps, never read |
| `curriculum_versions.effective_from_year` / `effective_to_year` | Can be set from the catalogue, never read |
| `textbooks.is_active` | Read as a filter, but no code sets it to false: deactivating a book is **Partially implemented** |

### Fragile behaviour found by reading the code

None of these was reproduced by running the application.

1. **Rejected question, "related" view.** The question index excludes rejected questions, but [`_question`](../backend/app/api/routes/papers.py#L30) does not, so [`index.vector(question.id)`](../backend/app/services/question_search.py#L142) raises `KeyError`, reported as 503. The local database has 3 rejected questions.
2. **Stale indexes after import.** Until the server restarts, [`analytics`](../backend/app/services/analytics.py#L56) and `related_to` can hit the same `KeyError` for new questions, and [`_other_class`](../backend/app/services/qa.py#L238) can raise `IndexError` for a replaced chunk.
3. **OCR cache ignores file changes** (section 7, `pdf.py`).
4. **Chapter numbers keyed without class** (section 7, `catalog.py`).
5. **Removed paper questions stay** in the database (section 7, `papers.py`).
6. **Broad `LookupError` handler** hides programming errors as "missing data".

## Files to explore

1. [models.py](../backend/app/db/models.py): the data everything else moves around.
2. [cli.py](../backend/app/cli.py): the order of the content pipeline.
3. [textbooks.py](../backend/app/ingestion/textbooks.py) then [structure.py](../backend/app/ingestion/structure.py).
4. [library.py](../backend/app/services/library.py) then [retrieval.py](../backend/app/services/retrieval.py).
5. [qa.py](../backend/app/services/qa.py).
6. [question_views.py](../backend/app/services/question_views.py).
7. [conftest.py](../backend/tests/conftest.py): a complete miniature data set.

## Practice exercise

Reading only: follow `POST /api/evaluate` for a multiple choice question. Which files and functions run, does anything get written to the database, and how can a choice other than `answer_key` be marked correct?

<details><summary>Answer</summary>

1. [`mark`](../backend/app/api/routes/practice.py#L43) validates an `EvaluateRequest` and loads the question with `load_options()`.
2. [`evaluate`](../backend/app/services/evaluation/marker.py#L179) sees `question_type == "mcq"` and calls [`_mark_mcq`](../backend/app/services/evaluation/marker.py#L55).
3. `_mark_mcq` compares the first letter of the answer with `answer_key`, and also accepts any letter in `also_accepted`. That column is filled by [`apply_decision`](../backend/app/ingestion/reviews.py#L41) from `also_accept` in `reviews.json`.
4. `_references` searches the textbook index (the answer option is added to the query) and `chunk_citations` builds references `R1`, `R2`.
5. Nothing is written to the database and no AI is called. On the first search the process may write index files under `data/index/`.

If no `answer_key` is stored, the result is `self_assessment` with no marks.
</details>
