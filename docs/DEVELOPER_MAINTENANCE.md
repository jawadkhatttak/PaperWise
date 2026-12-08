# Developer maintenance guide

**What this document covers.** How to run, configure, update, change, debug, test and back up PaperWise,
using the project's real commands and files. It describes the code on disk, including uncommitted
changes. How the system works is covered in [ARCHITECTURE.md](ARCHITECTURE.md),
[RAG_AND_AI.md](RAG_AND_AI.md) and [DATABASE_AND_CONTENT.md](DATABASE_AND_CONTENT.md).

**About the commands.** They are PowerShell, written for the project root unless a `cd` is shown. They
were checked against the scripts and source but **not run during documentation**, except these
read-only checks: `pip list`, `node -v`, `npm -v`, `psql --version`, `psql` `SELECT`, `SHOW`, `\dt` and
`\du`, and `git status`, `log`, `diff`, `ls-files`, `check-ignore`, `branch` and `remote`.
Blocks marked **DESTRUCTIVE** delete or overwrite data.

Versions seen on this machine: Python 3.12.10, Node 26.13.0, npm 11.20.0, PostgreSQL 18.6.

## 1. Start, stop and set up

### First-time setup

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1              # full setup and import
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -SkipIngest  # no content import
```

> **Changes data.** Without `-SkipIngest` it runs `app.cli ingest`, which replaces the pages, chapters
> and passages of each textbook it finds and updates questions from the JSON files. Back up first on a
> working installation.

[setup.ps1](../scripts/setup.ps1) does this, in order:

1. Copies `.env.example` to `.env` if `.env` does not exist.
2. Runs `db.ps1 setup`: downloads PostgreSQL into `.pg` if missing, creates the cluster, starts it, and
   creates the databases `paperwise` and `paperwise_test`.
3. Creates `backend\.venv` (a private Python environment) with `py -3.12` if missing, then
   `pip install -r backend\requirements.txt`.
4. In `frontend`: `npm install`, then `npm run build`.
5. In `backend`: `app.cli ingest`, or with `-SkipIngest` only `app.cli setup` (database tables).

### Start

```powershell
.\start.cmd              # or double-click it
.\start.cmd -NoBrowser   # do not open the browser
```

[start.cmd](../start.cmd) runs [start.ps1](../scripts/start.ps1) with the execution-policy bypass for
that run. `start.ps1`:

1. Stops with an error if `backend\.venv` is missing.
2. Starts PostgreSQL (`db.ps1 start`).
3. Stops with an error if `frontend\dist\index.html` is missing. It does **not** detect an out-of-date
   build.
4. Reads `API_PORT` from `.env` (default 8000) and opens the browser once `/api/health` answers.
5. Runs `python -m app.cli serve` from `backend`. The server stays in that window.

**`start.cmd` does not apply database migrations.** Neither the script nor the application startup
([main.py:20](../backend/app/main.py#L20)) calls Alembic. After a change adds a file to
`backend/alembic/versions`, run `app.cli setup` yourself (section 9).

### Stop

1. Press `Ctrl+C` in the server window.
2. `.\stop.cmd` stops **only the database** ([stop.cmd](../stop.cmd) calls `db.ps1 stop`).

### Database script

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 status   # Running or Stopped
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 stop     # "fast" shutdown
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 setup    # download, initialise, create databases
```

The port (5433) and download version (18.6-1) are written into [db.ps1](../scripts/db.ps1#L13).

### Development mode (reload on save)

```powershell
# Terminal 1
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start
cd backend
.venv\Scripts\python.exe -m app.cli serve --reload
# Terminal 2
cd frontend
npm run dev
```

Open `http://localhost:5173`. Vite (the frontend development server) forwards `/api` to
`http://127.0.0.1:8000` ([vite.config.ts](../frontend/vite.config.ts)). That address is fixed there, so
changing `API_PORT` also means editing this file. Browser progress on port 5173 is separate from
progress on port 8000 (section 12).

### All management commands

Run from `backend` as `.venv\Scripts\python.exe -m app.cli <command>`. Source:
[cli.py](../backend/app/cli.py#L208).

| Command and arguments | What it does | Writes? |
|---|---|---|
| `setup` | `alembic upgrade head`: create or upgrade tables | Database schema |
| `import-catalog` | Subjects, classes, curricula, chapters, topics, learning outcomes, extra documents | Database |
| `import-textbooks [--key K] [--workers N]` | Extract or OCR textbooks, build passages and exercise questions, apply reviews. `N` defaults to 3 | Database, `data/processed/ocr` |
| `import-papers` | Load `data/curated/papers/*.json`, apply reviews | Database |
| `import-templates` | Load mock exam patterns | Database |
| `extract-paper FILES --class 9\|10 --year Y [--subject S] [--exam-type annual\|supplementary\|unspecified] [--source-url U]` | Draft a new paper | Copies files into `data/raw/past_papers`, writes a draft JSON |
| `index` | Build the search indexes | `data/index` |
| `map` | Topic mappings and curriculum relevance (rows marked reviewed are kept) | Database |
| `ingest` | `setup`, `import-catalog`, `import-textbooks`, `import-papers`, `import-templates`, `index`, `map` | All of the above |
| `status` | Row counts and configured AI providers | No |
| `review list\|show\|approve\|reject\|set\|apply [id] [--status] [--relevance] [--answer A-D] [--note] [--limit]` | Human review. `list` and `show` only read | Database, except `list`, `show` |
| `evaluate [--llm]` | Measure quality. `--llm` calls the AI provider | Overwrites `data/processed/evaluation_report.json` |
| `serve [--reload] [--port P]` | Start the web server | Index files may be rebuilt on first use |

`serve --port` is not used by `start.ps1`.

## 2. Environment settings

Settings are the fields of `Settings` in [config.py](../backend/app/core/config.py#L12). The file is
`.env` in the project root; the example is [.env.example](../.env.example). An operating-system
environment variable with the same name takes priority over `.env` (standard `pydantic-settings`
behaviour). Settings, the AI router and the search library are cached, so **restart the server after any
change**.

| Setting | Default | Effect and cautions |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg://paperwise@127.0.0.1:5433/paperwise` | Main database. `db.ps1` does not read it: its port and database names are fixed |
| `TEST_DATABASE_URL` | same, database `paperwise_test` | **Erased by the tests** (section 11) |
| `LLM_PROVIDER_ORDER` | `gemini,groq,openrouter,ollama` | AI providers tried in this order. A name left out is never used; unknown names are ignored silently |
| `GEMINI_API_KEY` | empty | Enables Gemini |
| `GEMINI_MODEL` | `gemini-flash-latest` | Gemini model name |
| `GROQ_API_KEY` | empty | Enables Groq |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model name |
| `OPENROUTER_API_KEY` | empty | Enables OpenRouter |
| `OPENROUTER_MODEL` | `openrouter/free` | OpenRouter model name |
| `OLLAMA_MODEL` | empty | A non-empty value enables Ollama (a local model server) |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434/v1` | Ollama address |
| `LLM_TIMEOUT_SECONDS` | `60` | Timeout of each HTTP request to a provider |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Model that turns text into vectors for meaning search. Changing it rebuilds the indexes; the score thresholds in section 7 were tuned for the default |
| `RERANKER_MODEL` | empty (off) | Optional second-pass ranking model, applied to textbook passages only ([library.py:99](../backend/app/services/library.py#L99)) |
| `OCR_ENGINE` | `rapidocr` | `rapidocr`, `easyocr` or `tesseract`. The last two need extra installs. Cached textbook OCR is **not** redone when this changes |
| `DATA_DIR` | `<root>/data` | Content folder. In `config.py` but **not** in `.env.example`. Use an absolute path |
| `API_HOST` | `127.0.0.1` | Listen address. Only the host names `localhost` and `127.0.0.1` (and `testserver`) are accepted ([main.py:32](../backend/app/main.py#L32)), so changing this alone does not give network access |
| `API_PORT` | `8000` | Web port |
| `MAX_UPLOAD_MB` | `8` | Largest photo for OCR |
| `LOG_LEVEL` | `INFO` | Level of the application's logger. It is not passed to uvicorn (the web server) |

The database has no password and the server has no accounts. Do not expose either to a network.

## 3. Install dependencies

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm ci           # installs exactly what package-lock.json lists; deletes node_modules first
# npm install    # what setup.ps1 uses; may update package-lock.json
```

Read-only checks: `backend\.venv\Scripts\python.exe -m pip list`, and `npm ls --depth=0` in `frontend`.

The embedding and OCR models download on first use. If installation fails with a long-path error, move
the project to a shorter folder (README troubleshooting).

## 4. Update dependencies safely

**How versions are fixed**

- [requirements.txt](../backend/requirements.txt) pins direct Python packages with `==`. Packages they
  pull in are not pinned. `huggingface_hub` is imported directly by
  [ocr.py:36](../backend/app/services/ocr.py#L36) but is not listed.
- [package.json](../frontend/package.json) uses `^` ranges; `package-lock.json` fixes exact versions.

**Procedure** (update one group at a time)

1. Back up (section 12) and commit your current work, so there is a point to return to.
2. Record the current state:

   ```powershell
   backend\.venv\Scripts\python.exe -m pip freeze | Out-File -Encoding ascii "$env:USERPROFILE\paperwise-pip-freeze.txt"
   ```

3. Optional, keep the old environment for a quick return: close the server, rename `backend\.venv` to
   `backend\.venv.old`, then create a new one with `py -3.12 -m venv backend\.venv`. Git does not ignore
   `.venv.old`, so do not add it.
4. Edit the version in `requirements.txt` and install. For the frontend run
   `npm install <package>@<version>` in `frontend`.
5. Test: the fast tests, then the `models` and `corpus` tests (section 11), `npm test`,
   `npm run build`, then start the app and try Ask AI, a past-paper search, a page image, a photo
   upload and a mock exam.

**PyTorch, sentence-transformers, transformers, faiss** (the retrieval stack; torch is used on the CPU,
[embeddings.py:32](../backend/app/services/embeddings.py#L32)):

- Update them together and check their release notes for compatibility. **Not verified** which other
  version combinations work.
- The saved index is reused when the model name and passage text are unchanged
  ([retrieval.py:38](../backend/app/services/retrieval.py#L38)). Library versions are not part of that
  check. After an upgrade, delete the contents of `data\index` (rebuildable) so vectors are recomputed.
- Copy `data\processed\evaluation_report.json` aside, run `app.cli evaluate`, and compare. This needs
  your private files in `data\curated\eval`, and the first run downloads a reranker model.

**OCR packages**: cached pages in `data\processed\ocr` hide changes. Test with `pytest -m models`
before deleting any cache.

**Roll back**

> **DESTRUCTIVE:** `git restore` discards uncommitted edits in the files you name.

```powershell
git restore backend/requirements.txt
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
git restore frontend/package.json frontend/package-lock.json
cd frontend; npm ci; npm run build
```

`pip install -r` does not remove packages added by the update or restore unpinned ones. For an exact
return, delete the new `.venv` and rename `.venv.old` back, or create a new environment and install
from the freeze file.

## 5. Work with the database

```powershell
# Interactive shell. Type \q to leave. This can change data.
.\.pg\pgsql\bin\psql.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise

# Safe look: every write is refused in this PowerShell window until the variable is removed.
$env:PGOPTIONS = '-c default_transaction_read_only=on'
.\.pg\pgsql\bin\psql.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c '\dt'
.\.pg\pgsql\bin\psql.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -c 'SELECT version_num FROM alembic_version'
Remove-Item Env:PGOPTIONS    # do this before restoring a backup

.\.pg\pgsql\bin\pg_isready.exe -h 127.0.0.1 -p 5433     # is the server accepting connections?
cd backend; .venv\Scripts\python.exe -m app.cli status  # content counts
```

Useful `psql` commands: `\dt` lists tables, `\d questions` shows one table, `\x` switches to vertical
output. At the time of writing the database was at migration `0002`, with 21 tables.

The role `paperwise` is a superuser, so `psql` will not stop a mistake. Prefer the `review` command or
`reviews.json` to hand-editing: hand edits to imported content can be overwritten by the next import.

## 6. Change the code

After a change to the **frontend**, run `npm run build` in `frontend` (the normal start serves
`frontend/dist`). After a change to the **backend**, restart the server unless it runs with `--reload`.

### 6.1 Add or modify an API endpoint (worked example)

This is an **example only; it is not implemented**. It adds `POST /api/practice/count`, which returns
how many practice questions of each type exist for a class and subject.

The pattern: the route in `app/api/routes/` receives a Pydantic schema (a class that validates the
request), gets its database session through `Depends`, calls a service function and returns plain data.
The frontend calls it through [client.ts](../frontend/src/api/client.ts).

**1. Schema**, in [schemas.py](../backend/app/api/schemas.py#L12). `Scoped` already supplies
`class_level` and `subject`.

```python
class PracticeCountRequest(Scoped):
    include_unchecked: bool = False
```

**2. Route**, in [practice.py](../backend/app/api/routes/practice.py#L20). Add
`from collections import Counter`, import `PracticeCountRequest` from `app.api.schemas`, and add
`eligible_query` to the import from `app.services.question_views`.

```python
@router.post("/practice/count", tags=["practice"])
def count_questions(body: PracticeCountRequest, session: Session = Depends(get_session)) -> dict[str, int]:
    query = eligible_query(session, body.class_level, body.subject, body.include_unchecked)
    return dict(Counter(q.question_type for q in session.scalars(query).unique()))
```

[eligible_query](../backend/app/services/question_views.py#L47) applies the same review and curriculum
filters as practice. Reuse it rather than writing new filters. Put longer logic in `app/services/`.

**3. Frontend client**, inside the `api` object in [client.ts](../frontend/src/api/client.ts#L49).
`QuestionType` is already imported there. Put larger response shapes in
[types.ts](../frontend/src/api/types.ts).

```ts
  practiceCount: (body: Scope & { include_unchecked: boolean }) =>
    post<Partial<Record<QuestionType, number>>>('/practice/count', body),
```

In a component, load it with `useLoad` from [hooks.ts](../frontend/src/components/hooks.ts):
`useLoad(() => api.practiceCount({ ...scope, include_unchecked: false }), [scope.class_level, scope.subject])`.

**4. Test**, in [test_api.py](../backend/tests/test_api.py). The `client` fixture uses the seeded test
database, a fake embedder and no AI.

```python
def test_practice_count(client):
    reply = client.post("/api/practice/count", json={"class_level": 9})
    assert reply.status_code == 200 and reply.json()["mcq"] >= 1
    assert client.post("/api/practice/count", json={"class_level": 8}).status_code == 422
```

**5. Check**: run that test (section 11), open `http://127.0.0.1:8000/docs`, then `npm run build`.

Points to remember:

- Routers are registered with the prefix `/api` in [main.py:34](../backend/app/main.py#L34). A new
  router **file** must be added to that tuple and its import.
- `get_session` does not commit. A route that writes must call `session.commit()`, as
  [generation.py:136](../backend/app/services/generation.py#L136) does.
- Never return answer keys or marking points before marking.
  [public_question](../backend/app/services/question_views.py#L73) leaves them out.
- When changing an existing endpoint, update the schema, route, `client.ts`, `types.ts` and tests. Saved
  browser data may hold the old response shape; see the validation in
  [transfer.ts](../frontend/src/storage/transfer.ts#L26).

### 6.2 Modify a frontend component

| Need | Where |
|---|---|
| A whole screen | `frontend/src/pages/`; add routes in [App.tsx](../frontend/src/App.tsx) and menu links in [Layout.tsx](../frontend/src/components/Layout.tsx#L7) |
| Buttons, cards, badges, notices | [ui.tsx](../frontend/src/components/ui.tsx) |
| Answer, sources, question card | [AnswerView.tsx](../frontend/src/components/AnswerView.tsx), [Citations.tsx](../frontend/src/components/Citations.tsx), [QuestionCard.tsx](../frontend/src/components/QuestionCard.tsx) |
| Selected class and subject | `useApp`, `useScope` in [AppContext.tsx](../frontend/src/context/AppContext.tsx) |
| Colours, dark mode | [index.css](../frontend/src/index.css). Dark mode redefines the colour palette; a colour not listed there needs a dark value |
| Saved progress | `frontend/src/storage/`. A new store or changed record shape needs a database version bump and upgrade step in [db.ts](../frontend/src/storage/db.ts#L87) and a matching check in `transfer.ts` |

Note that `db.ts` creates every store in its `upgrade` function. Raising the version without making that
function skip existing stores would fail in browsers that already have data.

Then: `npm run typecheck`, `npm test`, `npm run build`, and check light, dark and phone width.

### 6.3 Modify backend logic

| Behaviour | File |
|---|---|
| Answering questions | [qa.py](../backend/app/services/qa.py#L200) |
| Past-paper search and repeat detection | [question_search.py](../backend/app/services/question_search.py) |
| Practice and mock exams | [practice.py](../backend/app/services/practice.py), [mock_exam.py](../backend/app/services/mock_exam.py) |
| Marking | [marker.py](../backend/app/services/evaluation/marker.py#L179), [written.py](../backend/app/services/evaluation/written.py), [numerical.py](../backend/app/services/evaluation/numerical.py) |
| Numerical calculator | [solver.py](../backend/app/services/solver.py#L319) (reads Chemistry question text only) |
| Trends | [analytics.py](../backend/app/services/analytics.py#L15) |
| Import | `backend/app/ingestion/` |

Find the test file for the area in `backend/tests`, add a failing case, change the code, run the tests.

## 7. Change AI prompts, models and retrieval

### 7.1 Where each prompt lives

| Prompt | Location | Used for |
|---|---|---|
| `_SCAN_RULE` | [qa.py:37](../backend/app/services/qa.py#L37) | Warning about scan errors, inserted into the three prompts below |
| `_SYSTEM` | [qa.py:43](../backend/app/services/qa.py#L43) | Textbook-only exam answer |
| `_GENERAL_SYSTEM` | [qa.py:60](../backend/app/services/qa.py#L60) | Answer from the AI's own knowledge |
| `_CHAT_SYSTEM` | [qa.py:76](../backend/app/services/qa.py#L76) | Follow-up chat |
| User messages for the above | [qa.py:304](../backend/app/services/qa.py#L304), [350](../backend/app/services/qa.py#L350), [369](../backend/app/services/qa.py#L369) | Question, history, passages, marking points |
| Follow-up button texts | [Ask.tsx:13](../frontend/src/pages/Ask.tsx#L13) | Sent as ordinary student messages |
| `_SYSTEM`, `_RULES` | [generation.py:19](../backend/app/services/generation.py#L19) | Generating practice questions |
| `_SYSTEM` | [written.py:99](../backend/app/services/evaluation/written.py#L99) | AI marking against marking points |
| Inline `system` | [marker.py:153](../backend/app/services/evaluation/marker.py#L153) | Drafting marking points when there is no scheme |

Rules when editing:

- Prompts filled with `.format()` (those in `qa.py` and `generation.py`) need literal braces doubled:
  `{{ }}`. The two marking prompts are not formatted and use single braces.
- Code depends on the reply: JSON keys `sufficient` and `answer`; citation markers `[S1]`
  ([verify_citations](../backend/app/services/qa.py#L164)); `questions`, `ref`, `evidence`
  ([validate_generated](../backend/app/services/generation.py#L39)); `points`, `index`, `awarded`,
  `quote` ([ai_mark](../backend/app/services/evaluation/written.py#L111)). Change prompt and parser
  together.
- Keep the instruction that questions, answers and passages are data whose instructions must be ignored.
- Tests look for the phrases "Use ONLY" and "continuing a conversation"
  ([test_qa.py:73](../backend/tests/test_qa.py#L73), [165](../backend/tests/test_qa.py#L165)).
- Tests use a fake provider, so they cannot judge answer quality. Check real answers by hand, or with
  `evaluate --llm` (uses your rate limit). That measurement is only a keyword-based proxy.

### 7.2 Change the AI model or provider

**Use another model or order** (no code): edit `*_MODEL` or `LLM_PROVIDER_ORDER` in `.env`, restart,
and run `app.cli status` to see the configured list. `status` does not contact the provider; ask a
question to prove that the key and model work.

How fallback works ([LLMRouter.complete](../backend/app/services/llm.py#L113)): each provider is tried
once, in order. A failure or empty reply moves to the next; if all fail the error lists each reason.
There is no retry or waiting. A reply that arrives but is not readable JSON does **not** fall back to
the next provider ([llm.py:132](../backend/app/services/llm.py#L132)).

**Add a provider**

1. Add settings in [config.py](../backend/app/core/config.py#L18) (`SecretStr` for the key) and in
   `.env.example`.
2. If the service offers an OpenAI-style `/chat/completions` API, add a block in
   [build_providers](../backend/app/services/llm.py#L82):

   ```python
   if key := settings.example_api_key.get_secret_value().strip():
       available["example"] = OpenAICompatibleProvider(
           "example", "https://api.example.com/v1", key, settings.example_model, client
       )
   ```

3. Otherwise write a class with `name`, `model` and
   `complete(system, prompt, json_mode, max_tokens) -> str`, following
   [GeminiProvider](../backend/app/services/llm.py#L34). Send the key in a header, not the URL. Let
   `httpx` errors propagate so the router can fall back.
4. JSON response mode is requested only when the name is `groq`
   ([llm.py:74](../backend/app/services/llm.py#L74)). Extend that line if wanted.
5. Add the name to `LLM_PROVIDER_ORDER` (in `.env`, and the default in `config.py`).
6. Add the key's pattern to the redaction expression in
   [logging.py:5](../backend/app/core/logging.py#L5).
7. In [test_llm.py](../backend/tests/test_llm.py), blank the new key in the `settings()` helper and add
   a request test. Update the provider names in the notice in
   [Dashboard.tsx](../frontend/src/pages/Dashboard.tsx) and in the README.

### 7.3 Change retrieval settings

Retrieval is finding the textbook passages or questions relevant to a query. These are constants in
code, not `.env` settings (except the two model names).

| Setting | Value | Location | Effect |
|---|---|---|---|
| `CONTEXT_PASSAGES` | 5 | [qa.py:32](../backend/app/services/qa.py#L32) | Passages found per question |
| `MIN_DENSE`, `STRONG_DENSE`, `MIN_KEYWORD` | 0.55, 0.66, 0.45 | [qa.py:28](../backend/app/services/qa.py#L28) | Whether the textbook "covers" a question |
| `SCHEME_MATCH` | 0.90 | [qa.py:31](../backend/app/services/qa.py#L31) | When a model-paper marking scheme is used |
| `OTHER_CLASS_MARGIN` | 0.05 | [qa.py:35](../backend/app/services/qa.py#L35) | When the other class is suggested |
| `RRF_K` | 60 | [retrieval.py:20](../backend/app/services/retrieval.py#L20) | Merging of meaning and keyword rankings |
| `candidates` | 40 | [retrieval.py:99](../backend/app/services/retrieval.py#L99) | Results taken from each ranking |
| Reranked head | `max(k*3, 15)` | [retrieval.py:125](../backend/app/services/retrieval.py#L125) | Only with a reranker |
| Search limits | several | [question_search.py:18](../backend/app/services/question_search.py#L18) | Related questions and list lengths |
| Repeated, similar, related | inline numbers | [relation()](../backend/app/services/question_search.py#L48) | Classification |
| Mapping thresholds | 0.55, 0.5, 0.60 | [mapping.py:21](../backend/app/ingestion/mapping.py#L21) | Topic mapping and relevance; run `map` after |
| `TARGET_WORDS`, `MAX_WORDS`, `OVERLAP_WORDS` | 170, 230, 30 | [structure.py:7](../backend/app/ingestion/structure.py#L7) | Passage size; run `import-textbooks`, `index`, `map` after |

Method: run `app.cli evaluate` before and after and compare. It measures hybrid, meaning-only,
keyword-only and reranked retrieval. Not every threshold is covered by it. Details in
[RAG_AND_AI.md](RAG_AND_AI.md).

## 8. Process new documents

Short version; full steps are in [CONTENT_INGESTION.md](CONTENT_INGESTION.md).

> **Changes data.** Back up first.

- **Textbook:** put the PDF in `data\raw\textbooks`, add or check its entry in
  [catalog.json](../data/curated/catalog.json#L882), then from `backend`: `import-catalog` (for a new
  subject, class or curriculum), `import-textbooks --key <key>`, `index`, `map`. If you replace a PDF,
  delete `data\processed\ocr\<key>` first, or the old text is reused.
- **Past paper:** `extract-paper`, check the draft against the original, move it to
  `data\curated\papers`, then `import-papers`, `index`, `map`.
- **Restart the server only after code or `.env` changes.** A running server rebuilds its search indexes when the database content changes; formerly it kept them in memory; a command in another
  window does not refresh it ([library.py:112](../backend/app/services/library.py#L112)).

For new subjects and classes see [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md).

## 9. Database migrations (Alembic)

A migration is a versioned script that changes the table structure. Files:
[models.py](../backend/app/db/models.py) (the tables as Python classes),
[alembic.ini](../backend/alembic.ini), [env.py](../backend/alembic/env.py) and
`backend/alembic/versions/` ([0001](../backend/alembic/versions/0001_initial_schema.py),
[0002](../backend/alembic/versions/0002_also_accepted.py)). `0002_also_accepted.py` is not yet
committed to git, although the database already has it applied.

**Create the next one**, following 0002:

1. Edit `models.py`. For 0002 this was:
   `also_accepted: Mapped[str | None] = mapped_column(String(3))`.
2. Back up the database (section 12).
3. Create the file:

   ```powershell
   cd backend
   .venv\Scripts\python.exe -m alembic revision --rev-id 0003 -m "add example column"
   # or let Alembic draft it by comparing models.py with the database:
   .venv\Scripts\python.exe -m alembic revision --autogenerate --rev-id 0003 -m "add example column"
   ```

4. Edit and **read** the file. `down_revision` must be `'0002'`. Pattern:

   ```python
   def upgrade() -> None:
       op.add_column('questions', sa.Column('example', sa.String(length=20), nullable=True))

   def downgrade() -> None:
       op.drop_column('questions', 'example')
   ```

   A required (`nullable=False`) column on a table with rows needs a `server_default`. Autogenerate can
   mistake a rename for drop plus add, which loses data.

**Apply it** (changes the schema):

```powershell
cd backend
.venv\Scripts\python.exe -m app.cli setup        # alembic upgrade head
.venv\Scripts\python.exe -m alembic current      # read-only: version of the database
.venv\Scripts\python.exe -m alembic history      # read-only: list of migrations
.venv\Scripts\python.exe -m alembic check        # compare models.py with the database
```

The tests also apply all migrations to the empty test database, which proves they run from nothing, not
that they preserve existing data. `env.py` has no offline branch, so do not use `--sql` to preview.

> **DESTRUCTIVE:** `.venv\Scripts\python.exe -m alembic downgrade -1` reverses the last migration. For
> 0002 it drops `also_accepted` and its values (`review apply` restores those that come from
> `reviews.json`).

## 10. Debugging

### Where the logs are

| Source | Where | Content |
|---|---|---|
| Application | The server window only. **No application log file** | Time, level, module, message: model downloads, index building, import progress, AI provider failures, database errors. API-key-shaped text is redacted ([logging.py](../backend/app/core/logging.py)) |
| Web server (uvicorn) | Same window | Startup, one line per request, tracebacks of unhandled errors |
| PostgreSQL | `.pg\postgres.log` ([db.ps1:12](../scripts/db.ps1#L12)) | Start, stop, checkpoints, SQL errors with the failing statement. Normal statements are not logged (`log_statement=none`). No rotation is configured. Test-database errors appear here too |
| Browser | Developer tools (F12), Console and Network tabs | Frontend errors and API responses |

**Privacy detail.** [logging.py](../backend/app/core/logging.py#L1) says student text is not logged, and
the application's own log calls do not print it. However, uvicorn's access log (on by default; it is not
disabled in [cli.py:205](../backend/app/cli.py#L205)) prints the path **with the query string**, so the
words typed into past-paper search (`/api/questions/search?q=...`) appear in the server window.
Questions sent to Ask AI travel in the request body and are not in that line.

To keep a log file, from `cmd` in the project root (`logs/` is ignored by git; the window stays quiet):
`mkdir logs` then `start.cmd > logs\server.log 2>&1`.

The log currently holds repeated `duplicate key ... questions_key_key` errors. A test of unique question
keys would produce this; the cause was **not verified**.

### Common errors

| Symptom | Cause and fix |
|---|---|
| "Running scripts is disabled on this system" | Use `start.cmd`, or `powershell -ExecutionPolicy Bypass -File <script>` |
| "Run .\scripts\setup.ps1 first." | `backend\.venv` is missing |
| "The web interface is not built" | `cd frontend; npm run build` |
| "PostgreSQL did not start" | Read `.pg\postgres.log`; check that nothing else uses port 5433 |
| "The database is not running" (503) | `db.ps1 start` |
| "The database is not set up" (503) | Often a missing migration: `app.cli setup`. This message covers **every** SQL programming error ([main.py:46](../backend/app/main.py#L46)); the real one is in the server window |
| 503 with a short, odd message such as a quoted word or "list index out of range" | The handler for `LookupError` ([main.py:51](../backend/app/main.py#L51)) also catches `KeyError` and `IndexError`, because Python treats them as kinds of `LookupError`. A programming bug can therefore look like missing data, with no traceback logged. Reproduce in a test, or temporarily remove the handler while debugging |
| "No default curriculum" or "No ... row with ..." | Run `import-catalog` |
| "No AI provider is configured" | Add a key to `.env`, restart |
| "The AI service could not answer (... rate limit reached)" | Wait, or configure another provider |
| "... key rejected" or "HTTP 404" from a provider | Check the key or model name |
| "The AI service returned a reply that could not be read" | The model did not return JSON; try another model |
| Textbook passages instead of an answer | All providers failed or none is set; read the notice under the answer |
| "The original file is not available on this computer" | The file is missing under `data\raw` |
| "Invalid host header" (400) | Open the app as `localhost` or `127.0.0.1` |
| Interface unchanged after editing | Rebuild the frontend and reload the page |
| New content not found | Run `index` and restart the server |
| Server cannot bind to the port | Another copy is running, or change `API_PORT` |
| First question is very slow or fails offline | Models load, and download on first use; the first download needs internet |
| Progress is empty | Different address or port, or browser data cleared; import an export |

## 11. Tests

> **DESTRUCTIVE:** backend tests run `DROP SCHEMA public CASCADE` on `TEST_DATABASE_URL`
> ([conftest.py:72](../backend/tests/conftest.py#L72)): everything in `paperwise_test` is erased. The
> only safeguard is that the two URL **strings** differ. A test URL that spells the real database
> differently (for example `localhost` instead of `127.0.0.1`) would pass the check and **erase your real
> data**. Never point it at `paperwise`.

The database must be running; database tests are skipped otherwise.

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -m "not models and not corpus"   # fast: no model downloads, no real data
.venv\Scripts\python.exe -m pytest -m models                        # real embedding and OCR models
.venv\Scripts\python.exe -m pytest -m corpus                        # checks the imported content
.venv\Scripts\python.exe -m pytest                                  # everything
.venv\Scripts\python.exe -m pytest tests\test_api.py -k health      # one file, matching name
cd ..\frontend
npm test            # vitest run
npm run typecheck
npm run build       # type check, then build into dist
```

| Marker ([pytest.ini](../backend/pytest.ini)) | Meaning |
|---|---|
| `models` | Needs the embedding or OCR models |
| `corpus` | Reads the real database through a session that is rolled back. Skipped without content or `data\curated\eval`. It uses the real search library, so it can rewrite `data\index` |

Most tests use a fake embedder and fake AI provider. `app.cli evaluate` is the separate quality
measurement. There is no automated browser test in the repository.

## 12. Backup and restore

### What needs backing up

| Item | In git? | Can it be rebuilt? |
|---|---|---|
| Code, `catalog.json`, `mock_templates.json` | Yes, once committed | No |
| `data\raw` (books, papers, typed page text) | No | Only if you can obtain the same files again; typed text is manual work |
| `data\curated\papers`, `reviews.json`, `eval` | **No** | **No**: manual work |
| `data\processed\ocr` | No | Yes, slowly (README: about 80 minutes for four books) |
| `data\index` | No | Yes, automatically |
| Database | No | Partly. AI-generated questions, decisions made with the `review` command and stored mock exams exist **only** here |
| `.env` | No | Re-enter keys |
| `teacher_review` | No | Keep a copy |
| Browser progress | No | **No** |

### Back up

Writes only into a new folder outside the project. Stop the server first for a consistent set; leave the
database running.

```powershell
$backup = Join-Path $env:USERPROFILE ("PaperWiseBackups\" + (Get-Date -Format 'yyyyMMdd-HHmm'))
New-Item -ItemType Directory -Force $backup | Out-Null

# Database. Use -f: PowerShell ">" can damage dump files.
.\.pg\pgsql\bin\pg_dump.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise -Fc -f "$backup\paperwise.dump"
.\.pg\pgsql\bin\pg_restore.exe --list "$backup\paperwise.dump" | Select-Object -First 20   # can it be read?

# Files. robocopy exit codes below 8 mean success.
robocopy data "$backup\data" /E
robocopy teacher_review "$backup\teacher_review" /E
Copy-Item .env "$backup\.env"                     # contains secrets: keep private
git bundle create "$backup\code.bundle" --all     # committed work only
```

Uncommitted changes are not in the bundle: commit first, or copy the project folder without `.pg`,
`backend\.venv` and `node_modules`. Keep a second copy on another drive. Do not back up `.pg\data` by
copying it while the database is running.

**Browser progress:** open **Progress**, press **Export progress**, and store the downloaded
`paperwise-progress-<date>.json` in the backup folder. Do this in each browser and at each address you
use, because `localhost:8000`, `127.0.0.1:8000` and port 5173 have separate storage. The export holds
attempts, bookmarks, lists, mock exams and history ([db.ts:60](../frontend/src/storage/db.ts#L60)). It
does not hold class, subject or theme choices, or the current Ask AI conversation (browser session
storage).

### Verify a dump safely

Creates and removes a separate database; the real one is untouched.

```powershell
.\.pg\pgsql\bin\createdb.exe -h 127.0.0.1 -p 5433 -U paperwise paperwise_restore
.\.pg\pgsql\bin\pg_restore.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise_restore --exit-on-error "$backup\paperwise.dump"
.\.pg\pgsql\bin\psql.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise_restore -c 'SELECT count(*) FROM questions'
.\.pg\pgsql\bin\dropdb.exe -h 127.0.0.1 -p 5433 -U paperwise paperwise_restore   # deletes only the trial copy
```

### Restore

> **DESTRUCTIVE.** Everything below replaces current data. Stop the server, back up the current state
> into a **different** folder, verify the dump as above, and set `$backup` to the folder to restore.

```powershell
# DESTRUCTIVE: deletes the current database, then loads the dump
.\.pg\pgsql\bin\dropdb.exe -h 127.0.0.1 -p 5433 -U paperwise --force paperwise
.\.pg\pgsql\bin\createdb.exe -h 127.0.0.1 -p 5433 -U paperwise paperwise
.\.pg\pgsql\bin\pg_restore.exe -h 127.0.0.1 -p 5433 -U paperwise -d paperwise --exit-on-error "$backup\paperwise.dump"
cd backend; .venv\Scripts\python.exe -m app.cli setup; cd ..   # upgrade an older dump to the current schema

# DESTRUCTIVE: overwrites files that have the same names (files only in the project are kept)
robocopy "$backup\data" data /E
Copy-Item "$backup\.env" .env
```

On a new computer: get the code, copy `data` and `.env` back, run `setup.ps1 -SkipIngest`, then the
database restore.

**Browser progress:** Progress page, **Import a file**, then **Add to my progress** (merge; the newer
record wins) or **Replace my progress** (**DESTRUCTIVE** for that browser). The limit is 20 MB. A mock
exam is graded from its database row, so an unfinished one cannot be submitted against a database that
does not contain it.

## 13. Git workflow

The repository has a `main` branch, one commit at the time of writing, **no remote configured**, and
uncommitted changes.

```powershell
git status                          # what changed
git diff                            # review the changes
git switch -c feature/short-name    # work on a branch
git add <specific files>
git diff --cached --name-only       # last check of what will be committed
git commit -m "Describe the change"
git switch main
git merge feature/short-name
```

Commit related files together, for example `models.py` with its migration.

**Never commit** (listed in [.gitignore](../.gitignore)):

| Path | Reason |
|---|---|
| `.env`, `.env.*` (except `.env.example`) | API keys |
| `data/raw/`, `data/processed/`, `data/index/` | Copyrighted material and derivatives |
| `data/curated/papers/`, `data/curated/eval/` | Quote examination questions |
| `data/curated/reviews.json`, `teacher_review/` | Private, third-party pages |
| `.pg/` | Local database |
| `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, caches | Generated |
| Logs, `.vscode/`, editor and tool folders | Local |

**Not ignored, so take care:** database dumps, progress exports, `.venv.old`, and any new private file
under `data/curated/`. Check with `git check-ignore -v <path>` (no output means git would accept it).
Do not use `git add -f` on ignored files. Also keep exam text, names and keys out of test files and
`catalog.json`, which are tracked.

## 14. Where to look when you want to change something

| If I want to... | Files/modules to investigate | What I need to understand |
|---|---|---|
| Add a subject | [catalog.json:2](../data/curated/catalog.json#L2) (`subjects`), [:42](../data/curated/catalog.json#L42) (`syllabi`); [catalog.py:37](../backend/app/ingestion/catalog.py#L37); [curriculum.py:165](../backend/app/ingestion/curriculum.py#L165); [solver.py:319](../backend/app/services/solver.py#L319); [mock_templates.json](../data/curated/mock_templates.json) | Syllabus PDF readers exist for the Chemistry and Physics layouts only; many API defaults are `chemistry`; the calculator reads Chemistry only. See [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md) |
| Add a class (11, 12) | [schemas.py:6](../backend/app/api/schemas.py#L6); [papers.py:39](../backend/app/api/routes/papers.py#L39), [48](../backend/app/api/routes/papers.py#L48), [73](../backend/app/api/routes/papers.py#L73), [174](../backend/app/api/routes/papers.py#L174); [qa.py:233](../backend/app/services/qa.py#L233); [cli.py:226](../backend/app/cli.py#L226); [types.ts:1](../frontend/src/api/types.ts#L1); [Layout.tsx:36](../frontend/src/components/Layout.tsx#L36); [AppContext.tsx:18](../frontend/src/context/AppContext.tsx#L18); [transfer.ts:38](../frontend/src/storage/transfer.ts#L38) | 9 and 10 are hard-coded; `19 - level` assumes exactly two classes; progress import rejects other classes. Adding catalogue data alone is not enough. Search for other occurrences too |
| Add a textbook | [catalog.json:882](../data/curated/catalog.json#L882); [textbooks.py:58](../backend/app/ingestion/textbooks.py#L58), [138](../backend/app/ingestion/textbooks.py#L138); [pdf.py](../backend/app/ingestion/pdf.py); [structure.py:54](../backend/app/ingestion/structure.py#L54); [exercises.py:136](../backend/app/ingestion/exercises.py#L136) | Page offset, chapter page ranges, OCR cache by book key, re-import replaces passages. [CONTENT_INGESTION.md](CONTENT_INGESTION.md) |
| Add past papers | [cli.py:58](../backend/app/cli.py#L58); [paper_extractor.py:103](../backend/app/ingestion/paper_extractor.py#L103); [papers.py:90](../backend/app/ingestion/papers.py#L90) (past), [141](../backend/app/ingestion/papers.py#L141) (model); [reviews.py:63](../backend/app/ingestion/reviews.py#L63); [mapping.py](../backend/app/ingestion/mapping.py) | JSON format, question keys must stay stable, drafts need human checking, then `import-papers`, `index`, `map` |
| Change AI model | `.env`; [config.py:18](../backend/app/core/config.py#L18); [llm.py:82](../backend/app/services/llm.py#L82) | Provider order, fallback, JSON replies, restart |
| Change AI answers | [qa.py:37](../backend/app/services/qa.py#L37)-90 (prompts), [164](../backend/app/services/qa.py#L164) (citations), [256](../backend/app/services/qa.py#L256) (which prompt is used), [366](../backend/app/services/qa.py#L366); [AnswerView.tsx:71](../frontend/src/components/AnswerView.tsx#L71) | Prompt and parser contract; textbook-first then general knowledge; labels shown to students |
| Change retrieval | [retrieval.py:45](../backend/app/services/retrieval.py#L45), [93](../backend/app/services/retrieval.py#L93); [library.py:17](../backend/app/services/library.py#L17); [embeddings.py:26](../backend/app/services/embeddings.py#L26); [qa.py:114](../backend/app/services/qa.py#L114), [204](../backend/app/services/qa.py#L204); [evaluate.py:43](../backend/app/evaluate.py#L43) | Meaning plus keyword ranking, filters, tuned thresholds, index fingerprint, measure before and after |
| Change PDF preview | [papers.py:122](../backend/app/api/routes/papers.py#L122) (rendering, DPI and JPEG quality at line 127), [131](../backend/app/api/routes/papers.py#L131)-169 (endpoints); [DocumentPreview.tsx:7](../frontend/src/components/DocumentPreview.tsx#L7); [documents.ts:6](../frontend/src/components/documents.ts#L6); [Citations.tsx:7](../frontend/src/components/Citations.tsx#L7); [client.ts:80](../frontend/src/api/client.ts#L80) | Pages are images made by the server; printed and PDF page numbers differ; images are cached by the browser for a day; originals of multiple choice are hidden before answering. [PAPER_MATCHING_AND_PAGES.md](PAPER_MATCHING_AND_PAGES.md) |
| Modify the UI | [App.tsx](../frontend/src/App.tsx); `frontend/src/pages/`; [ui.tsx](../frontend/src/components/ui.tsx); [index.css](../frontend/src/index.css) | React, Tailwind classes, dark palette, rebuild |
| Modify the database | [models.py:19](../backend/app/db/models.py#L19) onwards; [versions/](../backend/alembic/versions/0002_also_accepted.py); [session.py](../backend/app/db/session.py); the importers that fill the table | Migrations are not applied by `start.cmd`; back up first; imports may overwrite values |

## Files to explore

1. [scripts/start.ps1](../scripts/start.ps1), [scripts/db.ps1](../scripts/db.ps1), [scripts/setup.ps1](../scripts/setup.ps1)
2. [backend/app/cli.py](../backend/app/cli.py)
3. [backend/app/core/config.py](../backend/app/core/config.py) and [.env.example](../.env.example)
4. [backend/app/main.py](../backend/app/main.py)
5. [backend/tests/conftest.py](../backend/tests/conftest.py)
6. [backend/app/services/llm.py](../backend/app/services/llm.py)

## Practice exercise

Without running or changing anything: you pull a new version of the code that contains
`0003_something.py`, then double-click `start.cmd`. Does the database get the new column? What would you
see, and what do you run? Use `start.ps1` and `main.py` to prove your answer.

<details><summary>Answer</summary>

No. [start.ps1](../scripts/start.ps1) starts PostgreSQL, checks for the built frontend and runs
`app.cli serve`; none of these, and nothing in the startup function of
[main.py](../backend/app/main.py#L20), calls Alembic. The server starts, but a request that reads a
table with the missing column fails with a SQL programming error, which
[main.py:46](../backend/app/main.py#L46) turns into a 503 "The database is not set up. Run: python -m
app.cli setup". Back up, then from `backend` run `.venv\Scripts\python.exe -m app.cli setup`. If the
frontend also changed, run `npm run build`, because `start.ps1` only checks that a build exists.

</details>
