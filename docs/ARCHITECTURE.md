# PaperWise architecture

**What this document covers:** where everything lives in the project, how the application starts, how the main parts talk to each other, every HTTP route, and the real order of events when a student asks a question. Per-file detail is in [FILE_REFERENCE_BACKEND.md](FILE_REFERENCE_BACKEND.md) and [FILE_REFERENCE_FRONTEND.md](FILE_REFERENCE_FRONTEND.md). Everything here was read from the source on disk. Statements marked **Not verified** were not checked, and statements marked *from code reading* were not reproduced by running the application.

Terms used below:

- **API**: the HTTP interface the backend offers to the web page.
- **RAG** (retrieval-augmented generation): find relevant textbook passages first, then give them to an AI model to write an answer.
- **LLM**: large language model, the AI service that writes text.
- **Embedding**: a list of numbers representing the meaning of a text. Similar meanings give similar numbers.
- **IndexedDB**: a database built into the web browser.

## A. Folder structure and entry points

```text
PaperWise/
  start.cmd, stop.cmd      Windows launchers: start the app / stop the database
  .env.example             Documented settings template (.env holds the real values and secrets)
  README.md, PROJECT_STATUS.md
  scripts/                 setup.ps1, start.ps1, db.ps1
  backend/
    requirements.txt       Pinned Python packages
    alembic.ini, pytest.ini
    alembic/               Database migrations (versions/0001, 0002)
    app/
      main.py              FastAPI application object
      cli.py               Management commands (python -m app.cli ...)
      evaluate.py          Quality measurement
      api/                 HTTP routes, request validation, shared dependencies
      core/                Settings and logging
      db/                  Database tables (models.py) and sessions
      services/            What happens while the app is running: answering, search, marking, AI, OCR
      services/evaluation/ Answer marking
      ingestion/           Turning documents into database rows
    tests/                 pytest tests
  frontend/
    index.html, vite.config.ts, package.json
    src/
      main.tsx, App.tsx    Frontend entry and page routes
      api/                 HTTP client and response types
      components/          Reusable interface pieces
      context/             Class/subject choice and server catalogue
      pages/               One file per screen
      storage/             Browser storage (progress, history, chat)
      tests/               Vitest tests
    dist/                  Built web page that the backend serves (generated)
  data/
    raw/                   Original textbooks, past papers, official documents
    curated/               catalog.json, mock_templates.json, reviews.json, papers/, eval/
    processed/             OCR cache per textbook, evaluation report (generated)
    index/                 FAISS vector files and fingerprints (generated)
  teacher_review/          Review sheets for a teacher (not used by the application)
  .pg/                     Portable PostgreSQL program, database files and log (generated)
```

### From `start.cmd` to a running server

1. [start.cmd](../start.cmd#L4) runs `scripts/start.ps1` with a PowerShell execution-policy bypass for that run only. If it fails, the window pauses.
2. [start.ps1](../scripts/start.ps1#L12) stops if `backend\.venv` does not exist (setup has not been run).
3. It runs [db.ps1 start](../scripts/db.ps1#L43), which starts PostgreSQL from `.pg/` on `127.0.0.1:5433` if it is not already running.
4. It stops if `frontend/dist/index.html` is missing ([line 14](../scripts/start.ps1#L14)). It does **not** build the frontend and does **not** apply database migrations.
5. It reads `API_PORT` from `.env` (default 8000) and, unless `-NoBrowser` is given, starts a background job that polls `/api/health` for up to 60 attempts and then opens the browser.
6. It runs `python -m app.cli serve` inside `backend/`. [cmd_serve](../backend/app/cli.py#L201) calls `uvicorn.run("app.main:app", host=API_HOST, port=API_PORT)`. Uvicorn is the web server process.

`Ctrl+C` stops the server. The database keeps running until `stop.cmd`.

### Backend application object

[main.py](../backend/app/main.py#L26) defines `create_app()` and creates `app = create_app()` at [line 70](../backend/app/main.py#L70). In order, it:

- adds `TrustedHostMiddleware`, which rejects requests whose `Host` header is not `localhost`, `127.0.0.1` or `testserver` (changing `API_HOST` alone therefore does not make the app reachable by another name);
- includes the four routers `meta`, `qa`, `papers`, `practice` under `/api`;
- turns certain errors into HTTP 503 replies: `LLMUnavailable`, SQLAlchemy `OperationalError` (database down), `ProgrammingError` (tables missing) and Python `LookupError`;
- if `frontend/dist` exists, serves it (see below).

`KeyError` and `IndexError` are subclasses of `LookupError` in Python, so an ordinary programming bug of that kind is also reported as 503 with a short message rather than as a 500 with a traceback ([handler](../backend/app/main.py#L51)). Remember this when debugging.

Nothing heavy is loaded at startup. The embedding model, search indexes and AI router are created on first use and then cached for the life of the process ([get_library](../backend/app/services/library.py#L119), [get_router](../backend/app/services/llm.py#L158), [get_settings](../backend/app/core/config.py#L57)). So the first question is slow, and **editing `.env` needs a restart**.

### Frontend entry and how it is served

- [index.html](../frontend/index.html) applies the saved dark/light theme, then loads [main.tsx](../frontend/src/main.tsx#L6), which renders [App.tsx](../frontend/src/App.tsx). `App` sets up `AppProvider` (shared state) and the page routes: `/`, `/ask`, `/papers`, `/practice`, `/mock`, `/mock/:id`, `/progress`, `/saved`.
- `npm run build` writes `frontend/dist`. The backend mounts `dist/assets` at `/assets` and adds a catch-all route ([main.py](../backend/app/main.py#L55)): an existing file inside `dist` is returned as is, any other non-API path returns `index.html` so that React Router can show the right page, and an unknown `/api/...` path returns 404.
- The check for `dist` happens once, when the app is created. If the folder did not exist then, restart after building.

### Development mode (Implemented)

Two terminals, plus the database. The `serve --reload` command is a developer server that restarts when Python files change.

```powershell
# once, project folder: start the database
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start
# terminal 1, in backend\
.venv\Scripts\python.exe -m app.cli serve --reload
# terminal 2, in frontend\
npm run dev
```

Open `http://localhost:5173`. Vite (the frontend development server) forwards `/api` to `http://127.0.0.1:8000` ([vite.config.ts](../frontend/vite.config.ts)). That address is hard-coded, so changing `API_PORT` also requires editing this file. Port 8000 still serves the last *built* frontend, which may be old.

## B. Where things live

| Subject | Location | Notes |
|---|---|---|
| Frontend pages | [frontend/src/pages/](../frontend/src/pages/) | `Ask`, `Dashboard`, `PastPapers`, `Practice`, `MockHome`, `MockExamPage`, `Progress`, `Saved` |
| Frontend components | [frontend/src/components/](../frontend/src/components/) | Answer display, citations, document preview, question cards, UI basics |
| Browser storage | [frontend/src/storage/](../frontend/src/storage/) | IndexedDB (`db.ts`), tab chat (`chat.ts`), statistics, export/import |
| HTTP client and types | [client.ts](../frontend/src/api/client.ts), [types.ts](../frontend/src/api/types.ts) | All calls go through `api` |
| API routes | [backend/app/api/routes/](../backend/app/api/routes/) | `meta.py`, `qa.py`, `papers.py`, `practice.py` |
| Request validation | [schemas.py](../backend/app/api/schemas.py) | Pydantic models (typed input rules) |
| Shared dependencies | [deps.py](../backend/app/api/deps.py) | Database session, search library, AI router |
| Answering (RAG) | [qa.py](../backend/app/services/qa.py), [citations.py](../backend/app/services/citations.py) | See [RAG_AND_AI.md](RAG_AND_AI.md) |
| Search | [library.py](../backend/app/services/library.py), [retrieval.py](../backend/app/services/retrieval.py), [embeddings.py](../backend/app/services/embeddings.py), [text.py](../backend/app/services/text.py) | FAISS plus BM25 |
| AI providers | [llm.py](../backend/app/services/llm.py) | Gemini, Groq, OpenRouter, Ollama |
| AI prompts | `qa.py`, [generation.py](../backend/app/services/generation.py), [marker.py](../backend/app/services/evaluation/marker.py), [written.py](../backend/app/services/evaluation/written.py) | Prompts are Python strings |
| Past-paper matching | [question_search.py](../backend/app/services/question_search.py), [question_views.py](../backend/app/services/question_views.py) | See [PAPER_MATCHING_AND_PAGES.md](PAPER_MATCHING_AND_PAGES.md) |
| Database tables | [models.py](../backend/app/db/models.py) | See [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md) |
| Database sessions | [session.py](../backend/app/db/session.py) | `get_session` (API), `session_scope` (CLI) |
| Database queries | Inside `services/`, `api/routes/`, `ingestion/` | There is no separate query layer |
| Document processing | [backend/app/ingestion/](../backend/app/ingestion/), [ocr.py](../backend/app/services/ocr.py) | See [CONTENT_INGESTION.md](CONTENT_INGESTION.md) |
| Configuration | [config.py](../backend/app/core/config.py) | `Settings`, read from `.env` and environment variables |
| Environment variables | [.env.example](../.env.example) | See [DEVELOPER_MAINTENANCE.md](DEVELOPER_MAINTENANCE.md) |
| Content configuration | [data/curated/](../data/curated/) | Which books, chapters, syllabi and exam patterns exist |
| Utilities | `services/units.py`, `chemistry.py`, `solver.py`, `arithmetic.py`, `core/logging.py` | Unit conversion, molar mass, calculator, sum checking, log redaction |

## C. Component diagram

```mermaid
flowchart LR
  subgraph Browser["Web browser"]
    UI["React pages and components"]
    IDB[("IndexedDB: attempts, bookmarks, lists, mocks, history")]
    WS["localStorage: preferences, theme / sessionStorage: current chat"]
  end

  subgraph Server["One Python process: Uvicorn and FastAPI"]
    STATIC["Static files from frontend/dist"]
    ROUTES["API routes /api"]
    SERVICES["Services: answering, matching, practice, mock exams, marking, analytics"]
    LIB["Library: two HybridIndex objects (FAISS and BM25) in memory"]
    EMB["Embedding model BAAI/bge-small-en-v1.5 on CPU"]
    OCR["OCR engine (RapidOCR by default)"]
    ROUTER["LLMRouter"]
  end

  PG[("PostgreSQL 127.0.0.1:5433")]
  IDX["data/index: .faiss and .json files"]
  RAW["data/raw: PDFs and scans"]
  CUR["data/curated: JSON content"]
  PROC["data/processed: OCR cache"]
  CLOUD["Gemini, Groq, OpenRouter over HTTPS"]
  LOCAL["Ollama on this computer (optional)"]
  CLI["CLI and ingestion (separate process)"]

  UI <--> IDB
  UI <--> WS
  UI -->|"page load"| STATIC
  UI -->|"fetch JSON and images"| ROUTES
  ROUTES --> SERVICES
  ROUTES -->|"photo upload"| OCR
  ROUTES -->|"render page images"| RAW
  SERVICES --> LIB
  SERVICES --> PG
  SERVICES --> ROUTER
  LIB --> EMB
  LIB -->|"rows to index"| PG
  LIB <--> IDX
  ROUTER --> CLOUD
  ROUTER --> LOCAL
  CLI --> CUR
  CLI --> RAW
  CLI <--> PROC
  CLI --> OCR
  CLI --> PG
  CLI --> IDX
```

Key points:

- The server is a single process. Route functions that are plain `def` run in FastAPI's thread pool. A lock in [Library](../backend/app/services/library.py#L77) stops two threads building an index at once.
- BM25 (keyword scoring) is rebuilt in memory from database text every time an index is created. Only the FAISS vectors are saved to disk, with a fingerprint of the model name and all document texts. If the fingerprint differs, **all** documents of that index are embedded again ([_load_or_build](../backend/app/services/retrieval.py#L64)).
- Original PDFs and images stay on disk. The database stores their relative paths and extracted text.
- There are no user accounts and no student data on the server.

## D. API routes

All paths start with `/api`. There are 25 routes. "Not called" means no call was found in `frontend/src`.

| Method | Path | Handler | Called from |
|---|---|---|---|
| GET | `/health` | [meta.py:14](../backend/app/api/routes/meta.py#L14) | Not the frontend; [start.ps1:29](../scripts/start.ps1#L29) |
| GET | `/meta` | [meta.py:20](../backend/app/api/routes/meta.py#L20) | [AppContext.tsx:43](../frontend/src/context/AppContext.tsx#L43) |
| GET | `/chapters/{chapter_id}/outcomes` | [meta.py:79](../backend/app/api/routes/meta.py#L79) | Not called (`api.outcomes` is defined but unused) |
| POST | `/qa` | [qa.py:16](../backend/app/api/routes/qa.py#L16) | [Ask.tsx:100](../frontend/src/pages/Ask.tsx#L100) |
| POST | `/qa/follow-up` | [qa.py:29](../backend/app/api/routes/qa.py#L29) | [Ask.tsx:101](../frontend/src/pages/Ask.tsx#L101) |
| POST | `/ocr` | [qa.py:42](../backend/app/api/routes/qa.py#L42) | [PhotoInput.tsx:34](../frontend/src/components/PhotoInput.tsx#L34) |
| GET | `/solver/formulas` | [qa.py:55](../backend/app/api/routes/qa.py#L55) | Not called (tests only) |
| POST | `/solver/solve` | [qa.py:64](../backend/app/api/routes/qa.py#L64) | Not called (tests only) |
| GET | `/questions/search` | [papers.py:38](../backend/app/api/routes/papers.py#L38) | [PastPapers.tsx:102](../frontend/src/pages/PastPapers.tsx#L102) |
| GET | `/questions` | [papers.py:47](../backend/app/api/routes/papers.py#L47) | [Saved.tsx:30](../frontend/src/pages/Saved.tsx#L30), [PastPapers.tsx:145](../frontend/src/pages/PastPapers.tsx#L145) |
| GET | `/questions/{question_id}/related` | [papers.py:67](../backend/app/api/routes/papers.py#L67) | [PastPapers.tsx:57](../frontend/src/pages/PastPapers.tsx#L57) |
| GET | `/papers` | [papers.py:73](../backend/app/api/routes/papers.py#L73) | [PastPapers.tsx:135](../frontend/src/pages/PastPapers.tsx#L135) |
| GET | `/documents` | [papers.py:102](../backend/app/api/routes/papers.py#L102) | Not called (`api.documents` is defined but unused) |
| GET | `/documents/{document_id}` | [papers.py:132](../backend/app/api/routes/papers.py#L132) | [DocumentPreview.tsx:8](../frontend/src/components/DocumentPreview.tsx#L8) |
| GET | `/documents/{document_id}/pages/{page}/image` | [papers.py:144](../backend/app/api/routes/papers.py#L144) | [DocumentPreview.tsx:24](../frontend/src/components/DocumentPreview.tsx#L24) (image tag) |
| GET | `/documents/{document_id}/file` | [papers.py:154](../backend/app/api/routes/papers.py#L154) | Not called (tests only) |
| GET | `/textbooks/{textbook_id}/pages/{page}/image` | [papers.py:159](../backend/app/api/routes/papers.py#L159) | [Citations.tsx:41](../frontend/src/components/Citations.tsx#L41) (image tag) |
| GET | `/analytics` | [papers.py:173](../backend/app/api/routes/papers.py#L173) | [PastPapers.tsx:197](../frontend/src/pages/PastPapers.tsx#L197) |
| POST | `/practice/session` | [practice.py:21](../backend/app/api/routes/practice.py#L21) | [Practice.tsx:67](../frontend/src/pages/Practice.tsx#L67) |
| POST | `/practice/generate` | [practice.py:31](../backend/app/api/routes/practice.py#L31) | [Practice.tsx:95](../frontend/src/pages/Practice.tsx#L95) |
| POST | `/evaluate` | [practice.py:43](../backend/app/api/routes/practice.py#L43) | [PracticeRunner.tsx:50](../frontend/src/components/PracticeRunner.tsx#L50) |
| GET | `/mock/templates` | [practice.py:54](../backend/app/api/routes/practice.py#L54) | [MockHome.tsx:15](../frontend/src/pages/MockHome.tsx#L15) |
| POST | `/mock/exams` | [practice.py:67](../backend/app/api/routes/practice.py#L67) | [MockHome.tsx:29](../frontend/src/pages/MockHome.tsx#L29) |
| GET | `/mock/exams/{exam_id}` | [practice.py:76](../backend/app/api/routes/practice.py#L76) | Not called (the browser keeps its own copy of the exam) |
| POST | `/mock/exams/{exam_id}/submit` | [practice.py:84](../backend/app/api/routes/practice.py#L84) | [MockExamPage.tsx:117](../frontend/src/pages/MockExamPage.tsx#L117) |

FastAPI also generates interactive documentation at `/docs`. Only two routes write to the database: `/practice/generate` ([generation.py:136](../backend/app/services/generation.py#L136)) and `/mock/exams` ([mock_exam.py:108](../backend/app/services/mock_exam.py#L108)). All others only read.

## E. End-to-end execution flow

### 1. The student opens PaperWise

1. The browser requests `/`. The catch-all [interface()](../backend/app/main.py#L59) returns `index.html`; the browser then loads `/assets/*`.
2. [AppProvider](../frontend/src/context/AppContext.tsx#L36) reads class and subject from `localStorage` with [loadPreferences](../frontend/src/context/AppContext.tsx#L14) (default Class 9 Chemistry).
3. It calls `GET /api/meta`. [meta()](../backend/app/api/routes/meta.py#L20) runs only `SELECT`s: default curriculum, subjects, classes, chapters with topics, practice-eligible question counts, active textbooks, paper years. It also asks the AI router which providers are configured (no AI call is made).
4. [Layout](../frontend/src/components/Layout.tsx#L27) shows a spinner until this returns, or an error with "Try again".
5. The home page reads `attempts` and `mocks` from IndexedDB.

### 2. The student chooses class and subject

[Layout.tsx](../frontend/src/components/Layout.tsx#L35) calls `setPrefs`, which updates React state and `localStorage`. **No request is sent.** Chapters are filtered in the browser from the already loaded `meta` ([useScope](../frontend/src/context/AppContext.tsx#L69)). On the Ask page, the conversation component is keyed by class and subject, so each pair has its own conversation ([Ask.tsx](../frontend/src/pages/Ask.tsx#L54)).

Optional: a photo of a question goes to `POST /api/ocr` ([read_photo](../backend/app/api/routes/qa.py#L42), then [ocr.read_photo](../backend/app/services/ocr.py#L198)). The recognised text is shown for editing; it is not sent as a question until the student confirms it and presses Ask. No database access.

### 3. The student asks a question

[send()](../frontend/src/pages/Ask.tsx#L83) trims the text, refuses fewer than 3 characters or a second request while one is pending, adds a "turn" to the conversation (also saved to `sessionStorage`), shows a spinner, and calls [api.ask](../frontend/src/api/client.ts#L52): `POST /api/qa` with `class_level`, `subject`, `question`, `chapter`, `marks`.

### 4. The request is received and validated

1. Host check by `TrustedHostMiddleware`.
2. The body is validated against [QARequest](../backend/app/api/schemas.py#L17): class 9 or 10, subject matching `^[a-z_]{2,30}$`, question 3 to 2000 characters, chapter 1 to 99 or none, marks 1, 2, 3, 4, 7 or none. A failure returns 422, and the client joins the messages into one error.
3. Dependencies are resolved: a database session, the shared `Library`, the shared `LLMRouter`.
4. [ask()](../backend/app/api/routes/qa.py#L16) calls `AnswerService(library, llm).answer(...)`.

The subject is not checked against the database. The length check happens *before* the route strips whitespace, so a direct API call with only spaces passes validation (the web page blocks this).

### 5 to 9. Inside `AnswerService.answer`

[answer()](../backend/app/services/qa.py#L242) runs these steps one after another in this exact order:

| Order | Function | What happens | Database reads |
|---|---|---|---|
| 1 | [retrieve](../backend/app/services/qa.py#L204) | Find the default curriculum, then hybrid search of textbook passages (top 5), filtered to class, subject, curriculum, not exercises, and chapter if chosen. The first call loads the embedding model and builds the textbook index | `curriculum_versions`; first call only: all active `textbook_chunks` with book, chapter, section |
| 2 | [_scheme](../backend/app/services/qa.py#L215) | Search the **question** index (meaning only, top 3 model-paper questions). If one scores at least 0.90 and has an official marking scheme, keep it. The first call builds the question index | first call only: non-rejected `questions`; for a match: `questions`, `marking_schemes`, `past_papers` |
| 3 | [_written_or_quoted](../backend/app/services/qa.py#L256) | Decide how to answer and call the AI (see below) | `textbook_chunks` for citations |
| 4 | [solve_text](../backend/app/services/solver.py#L319) | Fixed-formula calculator, Chemistry only. Independent of the AI | none |
| 5 | [close_questions](../backend/app/services/question_search.py#L113) | Search past and model paper questions (60 candidates), classify, keep up to 6 close ones | `curriculum_versions`; `questions` with paper, source, marking scheme, mappings, relevance |
| 6 | [_other_class](../backend/app/services/qa.py#L232) | Only if no chapter was chosen: repeat textbook retrieval for the other class and suggest it if it covers the question better by the thresholds | `curriculum_versions`, and `textbook_chunks` if suggested |

The question text is embedded again for each search; the vector is not reused.

**Step 3 in detail**

- "Covered by the textbook" is decided **before** any AI call by [relevant()](../backend/app/services/qa.py#L114): among the top 3 passages, best meaning score at least 0.66, or at least 0.55 together with a keyword share of at least 0.45.
- AI configured and covered: [_from_textbook](../backend/app/services/qa.py#L366) sends the passages labelled `[S1]`... with the strict prompt `_SYSTEM` (plus the official marking points from step 2, if any). If the model says "not sufficient", returns nothing, or cites no valid passage, the result is discarded and a **second** AI call is made by [_from_knowledge](../backend/app/services/qa.py#L347).
- AI configured and not covered: `_from_knowledge` directly (no passages supplied).
- [verify_citations](../backend/app/services/qa.py#L164) removes markers that match no supplied passage, and page mentions written by the model. [_checked](../backend/app/services/qa.py#L191) adds a warning if a sum in the answer does not add up.
- AI not configured, or `LLMUnavailable`: if covered, [_quoted](../backend/app/services/qa.py#L394) builds an extract from the textbook sentences (status `extract`); otherwise status `insufficient` with up to two related passages. If no textbook is imported, a notice says so.
- [LLMRouter.complete](../backend/app/services/llm.py#L113) tries providers in order until one returns non-empty text. If that text is not readable JSON, [complete_json](../backend/app/services/llm.py#L132) raises at once; the **next provider is not tried** for this case.

**Past-paper retrieval and references.** Past papers are *not* part of the context given to the AI, except the marking points of a near-identical official model-paper question in the textbook-only call. Each returned question carries source label, board, year, exam type, section, question number, chapter, review flags and `document_ids` ([public_question](../backend/app/services/question_views.py#L73)). The chapter chosen by the student and the curriculum relevance status are not used to filter this list ([_matches](../backend/app/services/question_search.py#L66) is called with no chapter); only rejected questions are excluded. Flagged questions can appear, marked "Needs checking".

The reply is one JSON object (`status`, `mode`, `answer`, `citations`, `other_passages`, `notices`, `marking_scheme`, `calculation`, `past_questions`, `other_class`, `provider`). Nothing is streamed and nothing is written to the database. The browser sets no request timeout; `LLM_TIMEOUT_SECONDS` (60) limits each network wait for each provider.

### 10. Display: textbook pages, paper pages, related questions

[AnswerView](../frontend/src/components/AnswerView.tsx#L71) shows, top to bottom: other-class suggestion, calculator cards, answer card (label, notices, text, sources), official marking points, then past-paper cards (3 shown, "Show more" for the rest). In follow-ups, questions already listed higher in the conversation are hidden.

- **Textbook pages** are not shown automatically. Clicking "View page N" on a [CitationCard](../frontend/src/components/Citations.tsx#L7) loads `GET /api/textbooks/{id}/pages/{N}/image`. [textbook_page](../backend/app/api/routes/papers.py#L159) looks up the PDF page for printed page N in `textbook_pages` and renders it as a JPEG with PyMuPDF.
- **Paper pages**: clicking "View original paper" ([DocumentToggles](../frontend/src/components/DocumentPreview.tsx#L30)) calls `GET /api/documents/{id}` (title and page count), then loads page images one at a time. Which file is offered is chosen by [paperDocuments](../frontend/src/components/documents.ts#L6). The preview always **starts at page 1**; it does not jump to the question (no past or model paper question in the current database has a `source_page`).
- **Related questions**: the Ask page shows only the close matches from step 5. The grouped "Repeated / Similar / Related" view is a separate action: "Search all papers for this" opens `/papers?q=...`, which calls `GET /api/questions/search` ([search_questions](../backend/app/services/question_search.py#L93)); "Find repeats and related" on a result calls `GET /api/questions/{id}/related` ([related_to](../backend/app/services/question_search.py#L133)).

### 11. Follow-up chat

The follow-up box appears only when an AI provider is configured. [send()](../frontend/src/pages/Ask.tsx#L83) builds the earlier messages with [chatHistory](../frontend/src/storage/chat.ts#L51) (answered turns only, last 20 messages) and posts `class_level`, `subject`, `messages` to `/api/qa/follow-up`. **Chapter and marks are not sent.** [FollowUpRequest](../backend/app/api/schemas.py#L28) requires 2 to 40 messages ending with a student message of at most 2000 characters.

[follow_up()](../backend/app/services/qa.py#L279):

1. Walks backwards through the student's messages, skipping ones such as "explain it more simply" that name no topic, and retrieves passages for the first one the textbook covers.
2. Takes up to 3 citations, and the last 8 earlier messages (old `[S#]` markers removed, each cut to 1500 characters).
3. Makes one AI call with `_CHAT_SYSTEM`.
4. Verifies citations. Adds past questions only if the newest message itself was the topic used for retrieval.

There is no marking scheme, calculator or other-class check, and **no textbook fallback**: if every provider fails, the reply is HTTP 503, shown with a "Try again" button. The server remembers nothing; the browser sends the conversation each time.

### 12. Revision history is saved

After the answer is shown, [send()](../frontend/src/pages/Ask.tsx#L105) calls `put('history', ...)` ([db.ts](../frontend/src/storage/db.ts#L114)), writing to the browser's IndexedDB database `paperwise`: one record per conversation (`uid` = chat id), replaced after each answered turn, containing the first question, class, subject, latest status and all answered turns. Failed requests are not saved. **No server database operation is involved.**

The Progress page links each entry to [`/ask?chat=<uid>`](../frontend/src/pages/Progress.tsx#L151). [Ask](../frontend/src/pages/Ask.tsx#L34) reads the record, restores class and subject, copies the turns into `sessionStorage` and displays them without calling the AI. From code reading: if the student leaves the page while waiting, the reply is still written to history when it arrives, but the tab's copy shows "This answer was interrupted".

"Ask again in Class 10" ([switchClass](../frontend/src/pages/Ask.tsx#L122)) changes the class and sends the same text as a new first question.

### Where reality differs from the naive expectation

| Naive expectation | Real behaviour |
|---|---|
| The app loads models and indexes at start | Loaded on the first request that needs them |
| Choosing class or subject queries the server | Browser only |
| Retrieve textbook, retrieve papers, call AI | Textbook search, model-paper scheme search, AI, calculator, past-question search, other-class search |
| The AI sees past papers | Only official marking points of a near-identical model-paper question, in one of the two prompts |
| One AI call per question | Zero, one or two |
| The AI decides whether the book covers it | Score thresholds decide first; the AI can only reject the strict-textbook attempt |
| The calculator helps the AI | They run separately and could disagree |
| Related questions are computed with the answer | Only up to 6 close matches; grouping happens on the Past Papers page |
| The chapter filter applies to everything | Textbook retrieval for the first question only |
| Pages are shown with the answer | Rendered only when clicked; papers open at page 1 |
| Follow-ups repeat the same pipeline | A shorter, different pipeline with no fallback |
| History is stored in the database | Stored only in the browser |

### One failure to know about (from code reading, not reproduced)

CLI imports run in a separate process, so a running server keeps its old in-memory indexes. Re-importing a textbook creates new passage ids ([store_textbook](../backend/app/ingestion/textbooks.py#L83)). Until the server restarts, search can return ids that no longer exist: citations come back empty, and `_other_class` can fail on `[0]` ([qa.py:238](../backend/app/services/qa.py#L238)), reported as 503. **Restart PaperWise after any import.**

### Flowchart of the first question

```mermaid
flowchart TD
  A["send() in Ask.tsx"] --> B["POST /api/qa"]
  B --> C{"QARequest valid?"}
  C -->|"no"| X["422 error shown"]
  C -->|"yes"| D["retrieve(): textbook passages"]
  D --> E["_scheme(): search model-paper questions"]
  E --> F{"AI provider configured?"}
  F -->|"no"| Q{"relevant(hits)?"}
  F -->|"yes"| G{"relevant(hits)?"}
  G -->|"yes"| H["_from_textbook(): AI call 1"]
  H -->|"usable and cited"| K["_checked()"]
  H -->|"not sufficient or uncited"| I["_from_knowledge(): AI call"]
  G -->|"no"| I
  I --> K
  H -->|"LLMUnavailable"| Q
  I -->|"LLMUnavailable"| Q
  Q -->|"yes"| R["_quoted(): textbook extract"]
  Q -->|"no"| S["insufficient with related passages"]
  K --> T["solve_text(): calculator"]
  R --> T
  S --> T
  T --> U["close_questions(): up to 6"]
  U --> V{"chapter chosen?"}
  V -->|"no"| W["_other_class()"]
  V -->|"yes"| Y["return QAResponse JSON"]
  W --> Y
  Y --> Z["AnswerView renders"]
  Z --> H2["put history in IndexedDB"]
```

### Sequence diagram of the real implementation

```mermaid
sequenceDiagram
  actor Student
  participant Web as React (browser)
  participant IDB as IndexedDB
  participant API as FastAPI
  participant QA as AnswerService
  participant Lib as Search indexes
  participant DB as PostgreSQL
  participant AI as LLM provider

  Student->>Web: open PaperWise
  Web->>API: GET /api/meta
  API->>DB: SELECT catalogue
  API-->>Web: classes, subjects, chapters, AI status
  Student->>Web: choose class and subject (no request)
  Student->>Web: ask question
  Web->>API: POST /api/qa
  API->>QA: answer()
  QA->>DB: SELECT default curriculum
  QA->>Lib: search textbook passages
  QA->>Lib: search model-paper questions
  opt match of 0.90 or more
    QA->>DB: SELECT question and marking scheme
  end
  alt AI configured
    QA->>DB: SELECT cited passages
    QA->>AI: textbook-only or general prompt
    opt first reply unusable
      QA->>AI: general-knowledge prompt
    end
  else no AI or AI failed
    QA->>DB: SELECT passages to quote
  end
  QA->>QA: solve_text()
  QA->>Lib: close_questions()
  QA->>DB: SELECT matched questions
  opt no chapter chosen
    QA->>Lib: search other class
  end
  QA-->>API: QAResponse
  API-->>Web: JSON
  Web->>IDB: put history record
  Web-->>Student: answer, sources, past questions
  opt student opens a page
    Web->>API: GET page image
    API->>DB: SELECT page or document
    API-->>Web: JPEG or original image
  end
  opt follow-up
    Web->>API: POST /api/qa/follow-up with history
    API->>QA: follow_up()
    QA->>Lib: search for latest topic
    QA->>DB: SELECT cited passages
    QA->>AI: chat prompt
    API-->>Web: JSON or 503
    Web->>IDB: update history record
  end
```

## Files to explore

1. [scripts/start.ps1](../scripts/start.ps1)
2. [backend/app/main.py](../backend/app/main.py)
3. [frontend/src/App.tsx](../frontend/src/App.tsx) and [AppContext.tsx](../frontend/src/context/AppContext.tsx)
4. [frontend/src/pages/Ask.tsx](../frontend/src/pages/Ask.tsx)
5. [backend/app/api/routes/qa.py](../backend/app/api/routes/qa.py)
6. [backend/app/services/qa.py](../backend/app/services/qa.py)
7. [backend/app/services/library.py](../backend/app/services/library.py) and [retrieval.py](../backend/app/services/retrieval.py)

## Practice exercise

Reading only. A student chooses chapter 3, asks a first question that the textbook covers, and no AI key is configured. Which methods of `AnswerService` run, what `status` and `mode` come back, and is the other class suggested?

<details><summary>Answer</summary>

`answer` calls `retrieve`, then `_scheme`, then `_written_or_quoted`. The router is not configured, so no AI call is made; the textbook index is not empty and `relevant(hits)` is true, so `_quoted` (which calls `_extract`) returns `status="extract"`, `mode="textbook_extract"`. Back in `answer`, `solve_text` and `close_questions` still run. `_other_class` is skipped because `chapter` is not `None`.

</details>
