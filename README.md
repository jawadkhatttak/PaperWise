<div align="center">

<img src="frontend/public/favicon.svg" alt="PaperWise logo" width="84">

# PaperWise

**An AI exam tutor for BISE Peshawar Class 9 and 10 Chemistry and Physics**

Ask a question, get an exam-style answer with textbook page citations, see where it appeared in past
papers, then practise until it sticks.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![Runs locally](https://img.shields.io/badge/Runs-locally%20on%20Windows-0078D4?logo=windows&logoColor=white)

[Features](#-features) · [Screenshots](#-screenshots) · [Try it](#-trying-it-yourself) · [AI pipeline](#-the-ai-pipeline) · [Tech stack](#-tech-stack) · [Get started](#-getting-started) ·
[Add content](#-adding-content) · [Docs](#-documentation)




https://github.com/user-attachments/assets/37aea3f1-4730-4fbb-aac9-34310146c19e



</div>

> **Note**
> PaperWise is an independent study aid. It is not affiliated with BISE Peshawar or the Khyber
> Pakhtunkhwa Textbook Board. **This repository holds the code only**: textbooks, examination papers,
> transcribed questions and evaluation sets are not included, because they belong to others.

> ### Not a tutorial project: built for a real exam, with real exam material
> PaperWise is not a generic "chat with your PDF" demo. It is built around one concrete problem: a Class 9/10 student in Peshawar has a textbook, years of board papers and nobody to connect the two. It ties them together:
>
> - **Answers cite the exact textbook page.** Page numbers and past-paper references come from the database, never from the model, and a citation that matches no retrieved passage is removed.
> - **It knows the exam.** It shows how often a topic was asked in past BISE papers, in which years and for how many marks, then runs timed mock exams in the board's 65-mark, 180-minute pattern.
> - **It measures itself.** The right textbook page is in the top 3 results for **96.0%** of 101 development questions, and the calculator solves **95.2%** of 21 chemistry numericals. Both figures come from small sets, and the README says so.
> - **It fails safely.** With no AI key or a failing provider it quotes the textbook instead of inventing an answer. Transcribed past-paper questions stay *unreviewed* until a person approves them.
> - **It is tested like software, not a notebook:** 266 backend and 37 frontend automated tests, Alembic migrations and a documented architecture.
>
> It runs entirely on one student's computer: no accounts, and progress stays in the browser.

## 🎯 What is PaperWise?

Students preparing for the board exams usually have a textbook, a pile of past papers and no one to ask.
PaperWise puts them together on your own computer:

1. **Ask** anything from the syllabus and get an answer written for the exam, with the textbook page it came from.
2. **See** how often the topic was asked before, in which years, and for how many marks.
3. **Practise** by chapter, topic or paper, with instant marking, then **sit a timed mock exam** in the board's pattern.

Everything runs locally. The only thing that leaves your computer is the question (with a few textbook
passages) sent to the AI provider you choose. Progress stays in your browser.

## ✨ Features

| | Feature | What the student gets |
|---|---|---|
| 💬 | **Ask AI** | An exam-style answer from the textbook with page citations. If the book does not cover the question, the answer says so and falls back to general knowledge with a warning. |
| 🔁 | **Follow-up chat** | "Explain it more simply", "Give me an example", or any other follow-up. Earlier chats are listed in the sidebar, as in any chat app. |
| 📖 | **Page preview** | The scanned textbook page or original paper opens in a docked side panel. Zoom with the mouse wheel, touchpad or pinch; drag to move around; double-click to zoom in and out. |
| 🗂 | **Past papers** | Search questions, see repeated, similar and related ones, read a paper's questions in the side panel, and open the original scan. |
| 📊 | **Trends** | Marks and questions by chapter and topic across the loaded years. |
| ✍️ | **Practice** | By chapter, topic, past paper, weak area or at random, with marking. |
| ⏱ | **Mock exams** | Timed papers that follow the board's marks distribution (65 marks, 180 minutes). |
| ✅ | **Marking** | Multiple choice and numericals checked exactly; written answers matched against marking points. |
| 📷 | **Photo questions** | Read a printed question from a photo, then edit it before asking. |
| 📈 | **Progress** | Weak chapters, history, bookmarks and revision lists, stored only in your browser. |
| 🌗 | **Light and dark mode** | A computer layout with a sidebar and top bar, and a phone layout where the chat comes first. |

## 🖼 Screenshots

These show the interface only. No textbook or examination-paper content is included.

<table>
  <tr>
    <td width="50%"><img src="docs/images/home.png" alt="PaperWise home screen in dark mode"><p align="center"><b>Home</b>: sidebar, top bar and ways to study (dark mode)</p></td>
    <td width="50%"><img src="docs/images/home-light.png" alt="PaperWise home screen in light mode"><p align="center"><b>Light mode</b></p></td>
  </tr>
  <tr>
    <td><img src="docs/images/ask.png" alt="Ask AI chat"><p align="center"><b>Ask AI</b>: one chat box at the bottom, earlier chats in the sidebar</p></td>
    <td><img src="docs/images/practice.png" alt="Practice set-up"><p align="center"><b>Practice</b>: by chapter, topic, paper, weak area or random</p></td>
  </tr>
  <tr>
    <td><img src="docs/images/mock.png" alt="Mock exam pattern"><p align="center"><b>Mock exams</b>: the board's paper pattern, timed</p></td>
    <td align="center"><img src="docs/images/phone.png" alt="PaperWise on a phone" width="240"><p align="center"><b>On a phone</b>: the chat comes first, with tabs along the bottom</p></td>
  </tr>
</table>

Textbook pages, original papers and a paper's questions open in a **docked side panel** (a sheet from
the bottom on a phone), so the content you are reading never moves.

## 🧠 The AI pipeline

PaperWise uses **retrieval-augmented generation (RAG)**: it finds the relevant textbook passages
first, then asks an AI model to answer from them. There is no RAG framework; the pipeline is plain Python.

```mermaid
flowchart TD
    A(["💬 Student asks a question"]) --> B["🔎 Hybrid search of this class and subject<br/>meaning (FAISS) + keywords (BM25) + rank fusion"]
    B --> C{"Does the book<br/>cover it?"}
    C -->|Yes| D["🤖 AI answers using only<br/>the numbered passages"]
    C -->|No| E["🤖 AI answers from general knowledge<br/>with a clear warning"]
    D -->|"Not enough, or no citation"| E
    D --> F["🧪 Check citation markers and simple calculations"]
    E --> F
    C -->|"No AI key, or the provider fails"| G["📄 Quote the textbook itself<br/>or say it is not covered"]
    F --> H["🗂 Add close past-paper questions<br/>and chemistry calculations"]
    G --> H
    H --> I(["✅ Answer with page sources<br/>shown beside it"])
```

> Page numbers and past-paper references always come from the database, never from the AI. A citation marker
> that matches no supplied passage is removed.

### How the system fits together

```mermaid
flowchart LR
    subgraph Browser["🌐 Browser"]
        UI["⚛️ React interface"]
        IDB[("🗃 IndexedDB<br/>progress and chats")]
    end
    subgraph PC["🖥 Your computer"]
        API["⚡ FastAPI server"]
        SVC["⚙️ Services<br/>answering · matching · practice · marking"]
        IDX["🔎 Search indexes<br/>FAISS + BM25"]
        PG[("🐘 PostgreSQL")]
        FILES["📚 Textbooks and paper scans"]
        OCR["👁 OCR engine"]
    end
    LLM["☁️ AI provider<br/>Gemini · Groq · OpenRouter · Ollama"]

    UI <--> IDB
    UI <-->|HTTP| API
    API --> SVC
    SVC --> IDX
    SVC --> PG
    API --> FILES
    API --> OCR
    SVC <-->|"question + passages"| LLM
```

### How books and papers get in

```mermaid
flowchart LR
    P["📕 Textbook PDF"] --> T["Read text,<br/>or OCR the scan"]
    T --> S["Split into chapters,<br/>sections and passages"]
    S --> D[("🐘 Database<br/>with printed page numbers")]
    Q["🗞 Past-paper scans"] --> J["Transcribed question files<br/>unreviewed until a person checks"]
    J --> D
    D --> V["Embeddings and<br/>search indexes"]
    D --> M["Map questions to<br/>chapters and topics"]
```

## 🧰 Tech stack

### 🖥 Frontend

![React](https://img.shields.io/badge/React_19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS_4-06B6D4?logo=tailwindcss&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-646CFF?logo=vite&logoColor=white)
![React Router](https://img.shields.io/badge/React_Router-CA4245?logo=reactrouter&logoColor=white)
![IndexedDB](https://img.shields.io/badge/IndexedDB-idb-F7931E?logo=javascript&logoColor=white)
![Vitest](https://img.shields.io/badge/Vitest-6E9F18?logo=vitest&logoColor=white)

The interface, the preview viewer and the chat. Progress, bookmarks, mock exams and chat history live in IndexedDB, in your browser.

### ⚙️ Backend

![Python](https://img.shields.io/badge/Python_3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-E92063?logo=pydantic&logoColor=white)
![Uvicorn](https://img.shields.io/badge/Uvicorn-499848?logo=gunicorn&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)

The HTTP API, answering, matching, practice, marking and the command line.

### 🐘 Database

![PostgreSQL](https://img.shields.io/badge/PostgreSQL_18-4169E1?logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy_2-D71F00?logo=sqlalchemy&logoColor=white)
![Alembic](https://img.shields.io/badge/Alembic-migrations-6BA81E)

A portable PostgreSQL runs from a `.pg` folder inside the project; no administrator rights or system install.

### 🤖 AI and search

![Gemini](https://img.shields.io/badge/Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-F55036)
![OpenRouter](https://img.shields.io/badge/OpenRouter-6467F2)
![Ollama](https://img.shields.io/badge/Ollama_(offline)-000000?logo=ollama&logoColor=white)
![Hugging Face](https://img.shields.io/badge/BGE_embeddings-FFD21E?logo=huggingface&logoColor=black)
![PyTorch](https://img.shields.io/badge/PyTorch_(CPU)-EE4C2C?logo=pytorch&logoColor=white)
![FAISS](https://img.shields.io/badge/FAISS-0467DF?logo=meta&logoColor=white)
![BM25](https://img.shields.io/badge/BM25-keyword_search-555)

Providers are tried in order until one answers. Retrieval is hybrid: `BAAI/bge-small-en-v1.5` embeddings in FAISS plus BM25 keywords, merged by rank fusion.

### 📄 Documents and OCR

![PyMuPDF](https://img.shields.io/badge/PyMuPDF-PDF-D32F2F)
![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-005CED?logo=onnx&logoColor=white)
![RapidOCR](https://img.shields.io/badge/RapidOCR-reads_scans-34A853)
![Pillow](https://img.shields.io/badge/Pillow-images-3776AB?logo=python&logoColor=white)

Reads PDF text, and runs OCR on scanned pages and on photos of questions, all locally.

### 🪟 Platform

![Windows](https://img.shields.io/badge/Windows_10%2F11-0078D4?logo=windows&logoColor=white)
![PowerShell](https://img.shields.io/badge/PowerShell-5391FE?logo=powershell&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js_22+-5FA04E?logo=nodedotjs&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?logo=git&logoColor=white)

Setup, start and backup are PowerShell scripts. Versions and the role of each library: [docs/TECH_STACK.md](docs/TECH_STACK.md).

## 📥 Trying it yourself

This repository holds **the code only**. The textbooks and past papers belong to the Khyber Pakhtunkhwa
Textbook Board and BISE Peshawar, so they are not included. **To see PaperWise working, watch the demo
video at the top of this page.** To run it on your own computer with real content:

1. Download the Class 9 and 10 Chemistry and Physics textbooks (KPTBB) as PDFs. They are freely available
   online; search for "KPK textbook board chemistry 9th class PDF" and so on.
2. Download BISE Peshawar past papers (2021 to 2025) from the board's website or a past-paper site.
3. Put them in `data/raw/textbooks` and `data/raw/past_papers`, check the file names and page offsets in
   [`data/curated/catalog.json`](data/curated/catalog.json), and follow [Adding content](#-adding-content).
   Past papers must be turned into question files first (`extract-paper`, then checked by hand).

Without any content the app still starts, but Ask AI, Past papers and Practice have nothing to work with.

## 🚀 Getting started

### Requirements

| Need | Notes |
|---|---|
| Windows 10 or 11 | The setup scripts are PowerShell. The Python and web code is portable; the database script is not. |
| Python 3.12 | Check with `py -3.12 --version` |
| Node.js 22.12 or newer | Only to build the web interface |
| About 3 GB free disk | Database, Python packages and models |
| Internet on first setup | Downloads PostgreSQL (about 340 MB), packages and models |

No administrator rights are needed. PostgreSQL runs from a `.pg` folder inside the project.

### Install

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

This sets up the database, Python and web packages, builds the interface, and imports whatever
documents are in `data`. Scanned books are read with OCR once (four books take about 80 minutes on a
Ryzen 5 laptop) and cached. A fresh copy has no documents, so it starts empty.

### Add an AI key (free tiers work)

1. Open `.env` (created by setup).
2. Set at least one of `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENROUTER_API_KEY`, or set
   `OLLAMA_MODEL` for offline use.
3. Restart PaperWise.

Providers are tried in the order of `LLM_PROVIDER_ORDER`. Free tiers limit how many questions you can
ask. Without a key, **Ask AI** quotes the most relevant textbook sentences instead.

### Start and stop

```powershell
.\start.cmd      # starts PaperWise at http://127.0.0.1:8000 (or double-click it)
.\stop.cmd       # stops the database; press Ctrl+C first to stop the server
```

## 📚 Adding content

Git ignores these paths, because their contents are copyrighted or private:

| Path | Contents |
|---|---|
| `data/raw/textbooks` | Textbook PDFs |
| `data/raw/past_papers` | Past-paper scans |
| `data/raw/official` | Model papers, marking schemes, specifications, syllabus documents |
| `data/curated/papers` | Transcribed questions (JSON) |
| `data/curated/eval` | Evaluation sets |
| `data/curated/reviews.json` | Review decisions |

Books, chapters and page offsets are declared in [`data/curated/catalog.json`](data/curated/catalog.json).
Full guides: [Content ingestion](docs/CONTENT_INGESTION.md) and
[Adding subjects and classes](docs/ADDING_SUBJECTS_AND_CLASSES.md).

<details>
<summary><b>Replace a textbook with your own copy</b></summary>

1. Back up the `data` folder.
2. Save the PDF over the matching file in `data/raw/textbooks`.
3. In `catalog.json` check the book's `page_offset` (PDF page number minus printed page number),
   chapter page ranges, edition, `source_url`, `provenance` (`user_supplied`) and exercise answer
   key. `offset_changes` handles scans that skip pages; `transcriptions` replaces the OCR text of a
   page with a typed file.
4. Delete `data/processed/ocr/<textbook key>`, or the old text is reused.
5. From `backend`, run the commands below, then restart PaperWise.

```powershell
.venv\Scripts\python.exe -m app.cli import-textbooks
.venv\Scripts\python.exe -m app.cli index
.venv\Scripts\python.exe -m app.cli map
```
</details>

<details>
<summary><b>Add a past paper</b></summary>

```powershell
.venv\Scripts\python.exe -m app.cli extract-paper C:\path\paper.pdf --class 9 --subject chemistry --year 2025 --exam-type annual --source-url "where you got it"
```

This writes a **draft** to `data/curated/papers/drafts`. Compare every question, chapter, mark and
answer with the original, move the file to `data/curated/papers`, then run `import-papers`, `index`
and `map`, and restart. Extraction works well on digital PDFs and poorly on photographs. Multiple
choice answers are always left empty. Two papers with the same subject, class, year and exam type
overwrite each other.
</details>

<details>
<summary><b>Review questions</b></summary>

Every transcription starts as *unreviewed*. Doubtful items are *flagged* and kept out of practice.

```powershell
.venv\Scripts\python.exe -m app.cli review list                     # flagged and uncertain items
.venv\Scripts\python.exe -m app.cli review show 38                  # where the original file is
.venv\Scripts\python.exe -m app.cli review approve 38 --answer B    # verify (optionally fix the answer)
.venv\Scripts\python.exe -m app.cli review reject 38
.venv\Scripts\python.exe -m app.cli review set 38 --relevance out_of_syllabus --note "Removed topic"
```

Write a teacher's decisions to `data/curated/reviews.json` so that rebuilding the database does not
lose them. Each entry has a question `key`, a `decision`, an optional `answer`, and a `note` that
students see. `approve`, `reject` and `hold` record a teacher's decision; `release` settles an answer
without marking it as checked; `also_accept` lists other correct options. Run `review apply`, `index`
and `map` afterwards.
</details>

## 🛠 Commands

Run from `backend` as `.venv\Scripts\python.exe -m app.cli <command>`.

| Command | Purpose |
|---|---|
| `setup` | Create or upgrade database tables (run after updating the code) |
| `import-catalog` | Subjects, curriculum versions, topics and learning outcomes |
| `import-textbooks [--key K] [--workers N]` | OCR and structure textbooks |
| `extract-paper` | Draft a new paper for review |
| `import-papers` | Load `data/curated/papers/*.json` |
| `import-templates` | Load mock exam patterns |
| `index` | Rebuild search indexes |
| `map` | Suggest topic mappings and curriculum relevance |
| `ingest` | Setup and all imports, in order |
| `status` | Counts and configured AI providers |
| `review` | Human review; `review apply` applies `reviews.json` |
| `evaluate [--llm]` | Measure quality |
| `serve [--reload] [--port P]` | Start the server |

> After an import or review, a running server notices the change within a few seconds and rebuilds its search indexes. Restart PaperWise only after changing code or `.env`.

### Development

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start
# Terminal 1, in backend
.venv\Scripts\python.exe -m app.cli serve --reload
# Terminal 2, in frontend, then open http://localhost:5173
npm run dev
```

Run `npm run build` to update the interface served on port 8000. API documentation:
http://127.0.0.1:8000/docs

## 🗂 Project structure

```text
PaperWise/
├── start.cmd, stop.cmd      Windows launchers
├── scripts/                 Setup, start, database, backup and update scripts
├── backend/
│   ├── app/
│   │   ├── api/             HTTP routes and request validation
│   │   ├── services/        Search, answering, matching, practice, marking, AI, OCR
│   │   ├── ingestion/       PDF, OCR, structuring, papers, curriculum, mapping
│   │   ├── db/              Database models
│   │   └── core/            Settings and logging
│   ├── alembic/             Database migrations
│   └── tests/
├── frontend/src/            pages · components · storage · api
├── data/curated/            Catalogue and exam patterns
└── docs/                    Technical documentation
```

## 📊 Quality and testing

| Measure | Result |
|---|---|
| Relevant textbook page in the top 3 search results (101 development questions) | 96.0% |
| Chemistry numerical answers solved by the calculator (21 questions) | 95.2% |
| AI answers judged correct (37 study questions, one model) | 81% (textbook questions: 74%) |

These are development measurements on small sets, written and judged with AI assistance, not by an
examiner. Details: [AI quality](docs/AI_QUALITY.md) and [project status](PROJECT_STATUS.md).

```powershell
cd backend
.venv\Scripts\python.exe -m pytest                                  # 266 tests
.venv\Scripts\python.exe -m pytest -m "not models and not corpus"   # faster, no models or content
cd ..\frontend
npm test                                                            # 37 tests
npm run build                                                       # includes the type check
```

Backend tests need the database running. They **erase and rebuild** `paperwise_test`. Never point
`TEST_DATABASE_URL` at your real database, even with a different spelling of the same address.

## ⚠ Limitations

- AI answers can be wrong, even with a textbook citation. A citation shows the passage supplied, not
  proof that it supports the sentence.
- Most questions and past-paper answers have not been checked by a teacher; past-paper multiple
  choice answers are unofficial.
- OCR loses some symbols and formulas. The page image is the reference.
- Only Classes 9 and 10 Chemistry and Physics are supported. The calculator reads Chemistry only.
- There is no admin screen or user accounts. `scripts\backup.ps1` backs up the database and content; `scripts\update.ps1` backs up and then updates the database schema. It is built for one personal computer.

Full list and the planned order of work: [Roadmap](docs/ROADMAP.md).

## 📖 Documentation

Start with the [**technical handbook**](PAPERWISE_TECHNICAL_HANDBOOK.md).

| Topic | Document |
|---|---|
| Architecture and request flow | [ARCHITECTURE](docs/ARCHITECTURE.md) |
| Search and AI | [RAG_AND_AI](docs/RAG_AND_AI.md) |
| Past-paper matching and page previews | [PAPER_MATCHING_AND_PAGES](docs/PAPER_MATCHING_AND_PAGES.md) |
| Database and content | [DATABASE_AND_CONTENT](docs/DATABASE_AND_CONTENT.md) |
| Running, debugging, backup | [DEVELOPER_MAINTENANCE](docs/DEVELOPER_MAINTENANCE.md) |
| Files, one by one | [Backend](docs/FILE_REFERENCE_BACKEND.md) · [Frontend](docs/FILE_REFERENCE_FRONTEND.md) |

## 🔒 Privacy and security

- The server and database listen on `127.0.0.1` only. The database uses password-free login, which
  suits only a personal computer. Do not expose either to a network.
- There are no accounts. Progress never leaves the browser unless you export it.
- The question, textbook passages and (for AI marking) your answer are sent to the AI provider you
  configure. Uploaded photos are processed locally and not stored.
- API keys live in `.env`, which git ignores, and are redacted from logs.

## 🩺 Troubleshooting

| Problem | Fix |
|---|---|
| "Running scripts is disabled on this system" | Use `.\start.cmd`, or `powershell -ExecutionPolicy Bypass -File <script>` |
| Package install fails and mentions long paths | Move the project to a shorter folder path |
| "The database is not running" | `powershell -ExecutionPolicy Bypass -File .\scripts\db.ps1 start`; see `.pg\postgres.log` |
| "The database is not set up" | From `backend`: `.venv\Scripts\python.exe -m app.cli setup` |
| Port 5433 or 8000 in use | Change the port in `scripts\db.ps1` and `DATABASE_URL`, or `API_PORT` in `.env` |
| "The web interface is not built" | `cd frontend; npm run build` |
| AI answers fail | Check the key and model name in `.env`; `status` lists configured providers |
| FAISS logs an AVX2 message | Harmless; it falls back to the standard build |
| Progress disappeared | Browser data was cleared. Import your last export from the Progress page |

## ⚖ Content and licence

Do not redistribute textbooks, examination papers or page images that are not yours to share. No
licence has been chosen for this code yet, so no permission to reuse it is granted. PyMuPDF, which
PaperWise uses, is licensed under the AGPL or a commercial licence.
