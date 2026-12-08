# PaperWise technology stack

**What this document covers:** every technology PaperWise actually uses, the version installed on the development
machine when this was written, what it does here, why it is needed, what it communicates with, and which files use it.
It also audits the dependency lists. Facts come from the source code, `pip list`, `npm ls`, and read-only database
queries. Anything that could not be checked is marked **Not verified**. How the AI pipeline behaves is covered in
[RAG_AND_AI.md](RAG_AND_AI.md); the folder layout and execution flow are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Summary

| Area | Technology (installed version) | Status |
|---|---|---|
| Languages | Python 3.12.10, TypeScript 7.0.2, PowerShell, SQL (through SQLAlchemy), CSS | Implemented |
| Frontend | React 19.3.1, React Router 7.18.7, Tailwind CSS 4.3.5, react-markdown 10.1.0, idb 8.0.4 | Implemented |
| Frontend tooling | Node.js 26.13.0, npm 11.20.0, Vite 8.4.0, Vitest 5.1.2 | Implemented |
| Web server | FastAPI 0.165.0, Starlette 1.10.0, Uvicorn 0.54.0, Pydantic 2.14.4 | Implemented |
| Database | PostgreSQL 18.6 (portable), SQLAlchemy 2.1.9, psycopg 3.3.9, Alembic 1.20.1 | Implemented |
| LLM (large language model) | Gemini, Groq, OpenRouter, Ollama over plain HTTP with httpx 0.29.0 | Implemented; which providers work with your keys is **Not verified** |
| RAG (retrieve text, then have an LLM answer from it) | Own Python code, no RAG framework | Implemented |
| Embeddings | `BAAI/bge-small-en-v1.5` (384 numbers per text) via sentence-transformers 6.3.0, PyTorch 2.15.0 CPU | Implemented |
| Retrieval | faiss-cpu 1.16.0 + rank-bm25 0.2.2; no vector database | Implemented |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Implemented, off by default |
| PDF | PyMuPDF 2.2 | Implemented |
| OCR (reading text from pictures) | rapidocr-onnxruntime 1.4.4 on ONNX Runtime 1.32.0; Pillow 13.0.0 | Implemented; EasyOCR and Tesseract adapters exist but are not installed |
| File storage | Local folders under `data/` | Implemented |
| Accounts / login | None | **Not implemented** |

## 1. Programming languages

| Language | Role and why | Talks to | Files |
|---|---|---|---|
| Python 3.12.10 | Whole backend: API, ingestion (importing books and papers), search, marking, command line (`argparse`). Chosen libraries for AI, OCR and PDF are Python. | PostgreSQL, LLM APIs, local files | `backend/app/`, [cli.py](../backend/app/cli.py) |
| TypeScript 7.0.2 | Whole web interface. Adds type checking to JavaScript. `strict` mode is on. | Backend over HTTP | `frontend/src/`, [tsconfig.json](../frontend/tsconfig.json) |
| PowerShell (Windows PowerShell) | Setup, start, and database management. | PostgreSQL tools, pip, npm | [setup.ps1](../scripts/setup.ps1), [start.ps1](../scripts/start.ps1), [db.ps1](../scripts/db.ps1); `start.cmd`, `stop.cmd` are double-click wrappers |
| CSS, HTML | Styling (mostly Tailwind classes) and the single HTML shell. | Browser | [index.css](../frontend/src/index.css), [index.html](../frontend/index.html) |

Python standard-library modules that matter: `concurrent.futures.ProcessPoolExecutor` (parallel OCR),
`hashlib` (file and index fingerprints), `logging`, `argparse`.

## 2. Backend framework and libraries

### FastAPI 0.165.0
- **Does:** defines the HTTP API under `/api` and maps errors to readable messages (for example, database down gives 503).
- **Why:** it is the web application itself; its `Depends` mechanism supplies the database session, search library and LLM router, which tests can replace.
- **Talks to:** the browser, SQLAlchemy sessions, the services.
- **Files:** [main.py](../backend/app/main.py#L26), `backend/app/api/routes/` (`meta.py`, `qa.py`, `papers.py`, `practice.py`), [deps.py](../backend/app/api/deps.py).

### Starlette 1.10.0
- **Does:** the lower layer under FastAPI. Imported directly for `TrustedHostMiddleware`, which only accepts requests addressed to `localhost`, `127.0.0.1` or `testserver`.
- **Why:** guards against DNS rebinding (a website tricking the browser into calling a local server).
- **Talks to:** every incoming request. **Files:** [main.py](../backend/app/main.py#L32). Static files and file responses come through FastAPI's re-exports.

### Uvicorn 0.54.0
- **Does:** the server process that runs the FastAPI app. **Why:** FastAPI does not listen on a port by itself.
- **Talks to:** browser to app. Binds `API_HOST`/`API_PORT` (default `127.0.0.1:8000`).
- **Files:** [cli.py](../backend/app/cli.py#L201) (`cmd_serve`, started by `python -m app.cli serve`).

### Pydantic 2.14.4 and pydantic-settings 2.16.3
- **Does:** Pydantic validates request bodies; pydantic-settings loads configuration from environment variables and `.env`. API keys are `SecretStr`, which hides them when printed.
- **Why:** rejects bad input early and keeps all settings in one class.
- **Talks to:** API routes; every module that calls `get_settings()`.
- **Files:** [schemas.py](../backend/app/api/schemas.py), [config.py](../backend/app/core/config.py#L12). `python-dotenv` 1.2.4 is installed as its dependency.

### python-multipart 0.0.34
- **Does:** parses file uploads. **Why:** FastAPI needs it for `UploadFile`; no code imports it directly.
- **Talks to:** the photo upload from the browser. **Files:** [qa.py route `/ocr`](../backend/app/api/routes/qa.py#L41).

### httpx 0.29.0
- **Does:** sends HTTP requests to the LLM providers. **Why:** replaces all vendor SDKs (client libraries) with one small client.
- **Talks to:** Gemini, Groq, OpenRouter, Ollama. **Files:** [llm.py](../backend/app/services/llm.py#L157); tests in `backend/tests/test_llm.py`.

### NumPy 2.5.5
- **Does:** holds embedding vectors, similarity maths and page images as arrays. **Why:** the data format shared by FAISS, the embedder and OCR.
- **Talks to:** sentence-transformers, FAISS, PyMuPDF, RapidOCR.
- **Files:** `services/embeddings.py`, `retrieval.py`, `ocr.py`, `analytics.py`, `question_search.py`, `evaluation/written.py`, `ingestion/pdf.py`, `ingestion/mapping.py` (all under `backend/app/`).

### Own science code (no library)
Numerical solving, unit conversion, arithmetic and chemistry checks are hand-written with the standard library:
[solver.py](../backend/app/services/solver.py#L172) (fixed `FORMULAS` table), `units.py`, `arithmetic.py`, `chemistry.py`, `text.py`.
SymPy and Pint appear in the virtual environment but PaperWise does not import them. A new subject such as
Mathematics would need new code here.

### Logging
Standard `logging` with a filter that redacts strings shaped like API keys: [logging.py](../backend/app/core/logging.py).

## 3. Database

| Technology | What it does and why | Talks to | Files |
|---|---|---|---|
| **PostgreSQL 18.6** | Main database: curriculum, textbook text, papers, questions, marking schemes, mock exams. Portable copy in `.pg/`, no administrator rights, `127.0.0.1:5433`. `trust` authentication (no password). | SQLAlchemy; `psql`, `pg_ctl` from scripts | [db.ps1](../scripts/db.ps1), [config.py](../backend/app/core/config.py#L15) |
| **SQLAlchemy 2.1.9** | ORM (maps Python classes to tables) and query builder, so code works with objects instead of SQL strings. | psycopg, services, routes | [models.py](../backend/app/db/models.py#L23), [session.py](../backend/app/db/session.py) |
| **psycopg 3.3.9** (binary) | The driver that speaks to PostgreSQL. Never imported by name: SQLAlchemy loads it because the URL starts `postgresql+psycopg://`. | PostgreSQL | [config.py](../backend/app/core/config.py#L15) |
| **Alembic 1.20.1** | Migrations (versioned changes to table structure). The live database is at revision `0002`. | PostgreSQL | `backend/alembic/versions/`, [env.py](../backend/alembic/env.py), [cli.py `cmd_setup`](../backend/app/cli.py#L13) |

The only installed database extension is the built-in `plpgsql`; `pgvector` (vector search inside PostgreSQL) is
**not** used. Lists and structured values are stored in `JSON` columns. At the time of checking there were 21 tables,
1,554 textbook chunks and 994 questions. Tests use a second database, `paperwise_test`.
Details: [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md).

## 4. AI providers and LLM APIs

**Status: Implemented** in [llm.py](../backend/app/services/llm.py). No vendor SDK is used.

| Provider | Default model ([config.py](../backend/app/core/config.py#L18)) | Endpoint | Enabled when |
|---|---|---|---|
| Google Gemini | `gemini-flash-latest` | `generativelanguage.googleapis.com/v1beta/...:generateContent`, key in the `x-goog-api-key` header | `GEMINI_API_KEY` set |
| Groq | `openai/gpt-oss-120b` | `api.groq.com/openai/v1/chat/completions` | `GROQ_API_KEY` set |
| OpenRouter | `openrouter/free` | `openrouter.ai/api/v1/chat/completions` | `OPENROUTER_API_KEY` set |
| Ollama (a program that runs models on your own PC) | none (empty) | `http://127.0.0.1:11434/v1/chat/completions` | `OLLAMA_MODEL` set |

`.env` was not read, so the models and keys actually configured are **Not verified**. Ollama support is code only;
whether Ollama is installed is **Not verified**.

How the integration works:

- [`build_providers`](../backend/app/services/llm.py#L82) creates only configured providers, in `LLM_PROVIDER_ORDER` (default `gemini,groq,openrouter,ollama`).
- Gemini has its own class ([`GeminiProvider`](../backend/app/services/llm.py#L34)); the other three share [`OpenAICompatibleProvider`](../backend/app/services/llm.py#L58), because they accept the same "chat completions" request format.
- [`LLMRouter.complete`](../backend/app/services/llm.py#L113) tries each provider in turn. An HTTP error, unreadable reply or empty reply moves to the next. If all fail it raises `LLMUnavailable`.
- Temperature (randomness) 0.2; default reply limit 4,096 tokens (word pieces), 8,192 for question generation; timeout `LLM_TIMEOUT_SECONDS` = 60 per provider.
- [`complete_json`](../backend/app/services/llm.py#L132) asks for JSON and [`parse_json_object`](../backend/app/services/llm.py#L140) reads it tolerantly. A native JSON mode is requested only from Gemini and Groq. If parsing fails here, the next provider is not tried.
- No streaming, no tool calling, no response cache, no same-provider retry.

| Feature using the LLM | Call site | Without a working provider |
|---|---|---|
| Ask AI answer | [qa.py `_from_textbook`](../backend/app/services/qa.py#L366), [`_from_knowledge`](../backend/app/services/qa.py#L347) | Quotes textbook passages, or says the book does not cover it |
| Follow-up chat | [qa.py `follow_up`](../backend/app/services/qa.py#L279) | No key: a message asking for one. All providers failing: HTTP 503 error |
| Marking written answers | [written.py `ai_mark`](../backend/app/services/evaluation/written.py#L111) | Keyword and similarity marking |
| Estimate when no marking scheme exists | [marker.py](../backend/app/services/evaluation/marker.py#L141) | Self-assessment |
| Generating practice questions | [generation.py](../backend/app/services/generation.py#L66) | Unavailable (error message) |

**Privacy:** with a cloud provider configured, student questions or answers and textbook passages leave the computer.

## 5. RAG, embeddings and retrieval

**RAG framework: none.** No LangChain, LlamaIndex, Haystack or similar is installed. The pipeline is project code:
chunking ([structure.py](../backend/app/ingestion/structure.py#L7), chunks aim at 170 words and break by 230),
indexing and search ([retrieval.py](../backend/app/services/retrieval.py#L45)), prompting and citation checking
([qa.py](../backend/app/services/qa.py#L200)).

### sentence-transformers 6.3.0 with `BAAI/bge-small-en-v1.5`
- **Does:** turns text into an embedding (a list of 384 numbers; similar meanings give similar lists). Also used to pick quoted sentences, mark written answers, and map questions to curriculum topics.
- **Why:** finds relevant passages even when the wording differs. Small enough for a CPU.
- **Talks to:** Hugging Face Hub (first download only), NumPy, FAISS.
- **Files:** [embeddings.py](../backend/app/services/embeddings.py#L26) (`SentenceTransformerEmbedder`, batch 32, unit-length vectors; a fixed prefix is added to queries for BGE models), [library.py](../backend/app/services/library.py#L77), `qa.py`, `evaluation/written.py`, `ingestion/mapping.py`. Setting: `EMBEDDING_MODEL`.

### PyTorch 2.15.0+cpu and transformers 5.24.1
- **Does:** PyTorch runs the neural network maths; Hugging Face `transformers` loads the model and splits text into tokens.
- **Why:** both are required by sentence-transformers. Neither is imported directly; they are pinned to fix their versions.
- **Talks to:** sentence-transformers. **Files:** none directly. GPU use: **Not implemented** (`device="cpu"`).

### FAISS (faiss-cpu 1.16.0)
- **Does:** holds the vectors and returns similarities. `IndexFlatIP` compares the query with every vector (exact search, no approximation).
- **Why:** fast similarity search without running a server.
- **Talks to:** NumPy, files in `data/index/`.
- **Files:** [retrieval.py](../backend/app/services/retrieval.py#L64).

### rank-bm25 0.2.2
- **Does:** BM25 keyword scoring (matches on words, weighting rare words more).
- **Why:** catches exact terms, symbols and names that embeddings can miss.
- **Talks to:** the tokenizer in `services/text.py`. Built in memory at load time, not saved.
- **Files:** [retrieval.py](../backend/app/services/retrieval.py#L61).

### How retrieval is stored and combined
There is **no vector database**. PostgreSQL holds the text; [`Library`](../backend/app/services/library.py#L77)
builds two in-memory indexes (textbook chunks and questions). Vectors are saved as `textbook_chunks.faiss` and
`questions.faiss`, each with a `.json` fingerprint of the model name and every document's ID and text; a changed
fingerprint causes re-embedding. [`HybridIndex.search`](../backend/app/services/retrieval.py#L93) first applies
filters such as class and subject, then merges the meaning-based and keyword rankings with Reciprocal Rank Fusion
(each list adds `1 / (60 + rank)`).

### Optional reranker
A cross-encoder (a model that reads query and passage together and re-scores the top results) is available through
[`cross_encoder_reranker`](../backend/app/services/retrieval.py#L141). It is used when `RERANKER_MODEL` is set
(default empty), and by [evaluate.py](../backend/app/evaluate.py#L186), which always loads
`cross-encoder/ms-marco-MiniLM-L-6-v2`. Unlike the embedder, it does not try the local cache first
(`local_files_only` is not set), so it may contact Hugging Face when loading.

## 6. PDF processing, text extraction and OCR

### PyMuPDF 2.2
- **Does:** opens PDFs, extracts the text layer, detects scanned pages (fewer than 80 characters and at least one image), renders pages to images (150 DPI for OCR, 110 DPI JPEG for on-screen previews), reads curriculum documents.
- **Why:** one library for both reading and picturing pages.
- **Talks to:** `data/raw/`, RapidOCR, the browser (page images).
- **Files:** [pdf.py](../backend/app/ingestion/pdf.py#L41), `ingestion/curriculum.py`, [papers.py route](../backend/app/api/routes/papers.py#L122).
- **Licence:** the installed package reports dual licensing, **GNU AGPL 3.0 or Artifex commercial**. Check what this means before publishing or distributing PaperWise. The project root has no licence file.

### RapidOCR 1.4.4, ONNX Runtime 1.32.0, OpenCV 5.1.0.95
- **Does:** RapidOCR finds and reads printed English text in scanned textbook pages, paper scans and student photos. ONNX Runtime executes its model files; OpenCV does its image handling.
- **Why:** at the time of checking, 1,046 stored textbook pages came from OCR and 2 from typed transcriptions (none from a PDF text layer).
- **Models:** detection and angle-classification files ship inside the package; the bundled recognition model is replaced by an English one, `en_PP-OCRv3_rec_infer.onnx` from the Hugging Face repository `SWHL/RapidOCR` ([ocr.py](../backend/app/services/ocr.py#L28)).
- **Talks to:** PyMuPDF images, Pillow, cache in `data/processed/ocr/` (one JSON file per page, so imports resume and cached pages are not re-read).
- **Files:** [ocr.py](../backend/app/services/ocr.py), [pdf.py `extract_document`](../backend/app/ingestion/pdf.py#L82), [paper_extractor.py](../backend/app/ingestion/paper_extractor.py#L86). ONNX Runtime and OpenCV are not imported directly.
- **Own layout code:** [`reading_order`](../backend/app/services/ocr.py#L110) orders text boxes so columns and margin notes do not mix.

### Pillow 13.0.0
- **Does:** validates uploaded photos (JPEG, PNG, WebP; at most 40 megapixels), fixes camera rotation, resizes and increases contrast.
- **Why:** safe, readable input for OCR.
- **Talks to:** the upload route, RapidOCR. **Files:** [`prepare_photo`](../backend/app/services/ocr.py#L168), `ingestion/paper_extractor.py`, tests.

### Alternatives
`EasyOcrEngine` and `TesseractEngine` are in `ocr.py` (**Partially implemented**: code present, `easyocr` and
`pytesseract` not installed or listed). Selected with `OCR_ENGINE`.

Typed transcriptions can replace OCR for chosen textbook pages
([`apply_transcriptions`](../backend/app/ingestion/textbooks.py#L42)). Past-paper questions are imported from JSON
files in `data/curated/papers/` ([papers.py](../backend/app/ingestion/papers.py)). `extract-paper` only produces a
draft to check by hand.

## 7. Document storage and file management

**Implemented** as ordinary local folders (`DATA_DIR`, default `data/`). No cloud or object storage.

| Location | Contents | Written by |
|---|---|---|
| `data/raw/` | Source textbooks, official documents, past-paper scans | You; `extract-paper` copies files into `raw/past_papers/` |
| `data/curated/` | `catalog.json`, paper transcriptions, mock templates, review decisions (`reviews.json`, re-applied after imports), evaluation cases | Maintained as data files; `extract-paper` writes drafts to `curated/papers/drafts/` |
| `data/processed/` | OCR cache, evaluation report | Ingestion, evaluation |
| `data/index/` | FAISS indexes and fingerprints | `Library` |

- The database stores paths relative to `data/raw/` plus, where the file exists, a SHA-256 fingerprint ([`file_sha256`](../backend/app/ingestion/pdf.py#L33)).
- Files are served by [`_source_path`](../backend/app/api/routes/papers.py#L22), which refuses paths outside `data/raw/`; only PDF, JPEG and PNG are returned.
- The only web upload is the OCR photo (limit `MAX_UPLOAD_MB` = 8). The OCR route does not save it.
- No code downloads the textbooks or papers; they must be present locally. `.gitignore` excludes them and most derived data.

## 8. Authentication and user management

**Not implemented.** There are no accounts, passwords, sessions, roles or API tokens. Protection consists of
listening on `127.0.0.1` by default, the trusted-host check, and the database also listening only on the local
machine. Anyone who can use this computer can call the API and connect to the database. Student progress is kept in
the browser. Mock exams are stored on the server and are not tied to a user. Do not expose the server to a network
without adding authentication (**Recommendation (future)**, see [ROADMAP.md](ROADMAP.md)).

## 9. Frontend

| Technology | What it does and why | Talks to | Files |
|---|---|---|---|
| **React 19.3.1** + **react-dom 19.3.1** | Builds the interface from components; shared selection state uses React context. No state-management library. | Router, API client, storage | [main.tsx](../frontend/src/main.tsx), `pages/`, `components/`, [AppContext.tsx](../frontend/src/context/AppContext.tsx) |
| **react-router-dom 7.18.7** | Switches pages by URL without reloading. | React; server returns `index.html` for unknown paths | [App.tsx](../frontend/src/App.tsx), `Layout.tsx`, pages |
| **react-markdown 10.1.0** | Displays formatted answer text. Images are disabled, links become plain text, raw HTML is not rendered. | Ask AI answers | [Markdown.tsx](../frontend/src/components/Markdown.tsx), used by `AnswerView.tsx` |
| **idb 8.0.4** | Promise-based wrapper for IndexedDB (the browser's built-in database). Database `paperwise` with stores `attempts`, `bookmarks`, `lists`, `mocks`, `history`. | Pages; export/import | [db.ts](../frontend/src/storage/db.ts#L87), [transfer.ts](../frontend/src/storage/transfer.ts), `chat.ts` |
| **Tailwind CSS 4.3.5** with **@tailwindcss/vite 4.3.5** | Utility-class styling, brand colours and dark mode. No component library. | Vite build | [index.css](../frontend/src/index.css), [vite.config.ts](../frontend/vite.config.ts) |
| Browser APIs | `fetch` (no HTTP library), `localStorage` (theme and class/subject choice), `crypto.randomUUID` | Backend `/api` | [client.ts](../frontend/src/api/client.ts#L14), `theme.ts`, `AppContext.tsx` |
| Charts | Own component; no chart library. | Analytics data | [BarChart.tsx](../frontend/src/components/BarChart.tsx) |

### Build and test tools

| Technology | Role | Files |
|---|---|---|
| **Node.js 26.13.0**, **npm 11.20.0** | Run the build and test tools; not needed by the running Python server | `package.json`, `package-lock.json` |
| **Vite 8.4.0** + **@vitejs/plugin-react 6.3.0** | Development server on port 5173 (forwards `/api` to port 8000) and production build into `frontend/dist/`, which FastAPI serves | [vite.config.ts](../frontend/vite.config.ts), [main.py](../backend/app/main.py#L55) |
| **TypeScript 7.0.2**, **@types/react 19.3.3**, **@types/react-dom 19.3.0** | Type check (`npm run build` runs `tsc --noEmit` first) | `tsconfig.json` |
| **Vitest 5.1.2** | Frontend tests | `frontend/src/tests/` |
| **fake-indexeddb 6.2.8** | In-memory IndexedDB for tests | `tests/transfer.test.ts` |
| **pytest 9.2.0** | Backend tests. Markers `models` and `corpus` need downloaded models or imported data; database tests skip when PostgreSQL is stopped | `backend/tests/`, `backend/pytest.ini` |

## 10. External services and downloads

| What | From | When | Notes |
|---|---|---|---|
| PostgreSQL 18.6 binaries (about 340 MB according to the script) | `get.enterprisedb.com` with `curl.exe` | `db.ps1 setup`, only if missing | Version fixed in [db.ps1](../scripts/db.ps1#L14); no checksum check |
| Python packages | PyPI | `setup.ps1` | Direct packages pinned; indirect ones not locked |
| npm packages | npm registry | `setup.ps1` (`npm install`) | `^` ranges, with a lock file |
| Embedding model | Hugging Face Hub | First use (during ingestion, or first search after `-SkipIngest`) | Cached in the user's Hugging Face folder, outside the project; later loads use the cache. No model revision pinned |
| English OCR model | Hugging Face Hub (`SWHL/RapidOCR`) | First OCR | Same cache |
| Reranker | Hugging Face Hub | Only if enabled, or during `evaluate` | Optional |
| LLM providers | See section 4 | At request time | The only cloud service used in normal operation |

**Backup note:** the model cache is not inside the project folder, so copying the folder to an offline PC does not
copy the models. This machine's cache also holds `sentence-transformers/all-MiniLM-L6-v2`, which no application code
refers to (its origin is **Not verified**).

## 11. Dependency audit

Method: searched every `import` in `backend/app`, `backend/tests`, `backend/alembic`, `frontend/src` and
`vite.config.ts`, then compared with `pip show` metadata.

### `backend/requirements.txt`

| Package | Verdict |
|---|---|
| fastapi, starlette, uvicorn, pydantic, pydantic-settings, httpx, SQLAlchemy, alembic, pymupdf, numpy, pillow, sentence-transformers, faiss-cpu, rank-bm25, rapidocr-onnxruntime, pytest | Imported |
| python-multipart | Used by FastAPI for uploads; not imported directly |
| psycopg[binary] | Used by SQLAlchemy through the database URL; not imported directly |
| torch, transformers | Used through sentence-transformers; not imported directly |
| onnxruntime, opencv-python | Used through RapidOCR; not imported directly |

**No listed Python package is completely unused.**

**Imported but not listed:**

- `huggingface_hub` (2.5.0), imported in [ocr.py](../backend/app/services/ocr.py#L36). It arrives with sentence-transformers. **Recommendation (future):** list it.
- `easyocr`, `pytesseract`: optional, imported only if selected; not installed.

**Installed but not listed and not imported:**

- `pymupdf4llm`, `pymupdf_layout` (both 2.2): declared as dependencies of the installed PyMuPDF. PaperWise does not call them.
- `opencv-python-headless`, `Pint`, `defusedxml`, `ImageIO`, `tifffile`, `lazy-loader`, `lxml`, `ninja`, `httptools`, `watchfiles`, `websockets`: pip reports no installed package that requires them. Why they are present is **Not verified**; a fresh setup may not install all of them.

### `frontend/package.json`

| Package | Verdict |
|---|---|
| react, react-dom, react-router-dom, react-markdown, idb | Imported |
| vite, @vitejs/plugin-react, @tailwindcss/vite, vitest, fake-indexeddb | Imported in config or tests |
| tailwindcss | `@import "tailwindcss"` in `index.css` |
| typescript, @types/react, @types/react-dom | Used by the type check |
| **@testing-library/react** | **Unused**: no file imports it |
| **jsdom** | **Unused**: no import, no test-environment setting |

No external frontend import is missing from `package.json`.

## 12. Version notes

- [README.md](../README.md#requirements) asks for "Node.js 22.12 or newer". The installed packages require: Vite 8.4.0 `^20.19.0 || >=22.12.0`; Vitest 5.1.2 requires `^22.12.0 || ^24.0.0 || >=26.0.0`; the unused jsdom 31.0.1 requires `^22.22.2 || ^24.15.0 || >=26.0.0`.
- Python: `requirements.txt` says it was tested with 3.12; `setup.ps1` creates the environment with `py -3.12`.
- Only Windows scripts exist. Running on other operating systems is **Not verified**.

## Files to explore

1. [backend/requirements.txt](../backend/requirements.txt) and [frontend/package.json](../frontend/package.json)
2. [backend/app/core/config.py](../backend/app/core/config.py): every setting and default model
3. [backend/app/services/llm.py](../backend/app/services/llm.py): the whole LLM integration
4. [backend/app/services/embeddings.py](../backend/app/services/embeddings.py) and [retrieval.py](../backend/app/services/retrieval.py)
5. [backend/app/ingestion/pdf.py](../backend/app/ingestion/pdf.py) and [services/ocr.py](../backend/app/services/ocr.py)
6. [scripts/setup.ps1](../scripts/setup.ps1) and [scripts/db.ps1](../scripts/db.ps1)

## Practice exercise

Without running the application, work out the size in bytes of the vector data in
`data/index/textbook_chunks.faiss`. Read `count` from `data/index/textbook_chunks.json`, find the embedding model in
`config.py`, and use 4 bytes per number. Compare your result with the file's size
(`Get-Item data\index\textbook_chunks.faiss` from the project root, which only reads).

<details><summary>Answer</summary>

At the time of writing, `count` was 1554. `bge-small-en-v1.5` produces 384 numbers per text, so the data is
1554 x 384 x 4 = 2,386,944 bytes. The file was 2,386,989 bytes; the extra 45 bytes are the FAISS file header. After
a re-import your numbers will differ, but the relationship should hold. This also shows that `IndexFlatIP` stores
the raw vectors uncompressed.

</details>
