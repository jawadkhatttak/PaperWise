# Database and content

**What this document covers.** How PaperWise represents subjects, classes, curriculum versions and
source files; how each file and question is identified; the real PostgreSQL structure (checked against
[models.py](../backend/app/db/models.py), the two Alembic migrations and the live database); the exact
formats of the curated JSON files; what is stored outside the database; useful read-only queries; and
what a re-import deletes and keeps. Row counts and database facts are a snapshot of the local database
as read while writing; they change after every import.

Related: [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md),
[CONTENT_INGESTION.md](CONTENT_INGESTION.md), [ROADMAP.md](ROADMAP.md).

## 1. The idea in short

- **Curated files** in `data/curated/` are the hand-maintained description of the content.
- **Raw files** in `data/raw/` are the PDFs, scans and typed pages.
- **Importers** in [backend/app/ingestion/](../backend/app/ingestion) copy both into PostgreSQL.
- **Search indexes** in `data/index/` are built from the database.
- **Student progress** stays in the browser. The database has no user or student table.

A **key** here means a readable text identifier (for example `chemistry-9-kptbb`) that stays the same
across imports. An **id** is the integer the database assigns; it can differ between computers or after
a rebuild.

## 2. Data-driven or hardcoded

"Curated JSON" means you change it by editing a file and re-importing. "Code" means editing source.

| Item | Where it is defined | Stored in | Hardcoded parts |
|---|---|---|---|
| Subjects | `catalog.json` `subjects` | `subjects` | API default `chemistry` ([papers.py:39](../backend/app/api/routes/papers.py#L39), [schemas.py:14](../backend/app/api/schemas.py#L14)); UI default ([AppContext.tsx:12](../frontend/src/context/AppContext.tsx#L12)) |
| Classes | `catalog.json` `classes` | `classes` | Only 9 and 10 accepted: [schemas.py:6](../backend/app/api/schemas.py#L6), [papers.py:39](../backend/app/api/routes/papers.py#L39), [cli.py:226](../backend/app/cli.py#L226), [AppContext.tsx:18](../frontend/src/context/AppContext.tsx#L18), [transfer.ts:38](../frontend/src/storage/transfer.ts#L38), [qa.py:233](../backend/app/services/qa.py#L233) |
| Curriculum versions | `catalog.json` `curriculum_versions` | `curriculum_versions` | Papers default to `NC-2006` ([papers.py:65](../backend/app/ingestion/papers.py#L65)) |
| Chapters | `catalog.json` `syllabi[].chapters` | `curriculum_chapters` | None |
| Topics | `catalog.json` (`topics`) or parsed from the syllabus PDF | `curriculum_topics` | PDF parsers [curriculum.py:166](../backend/app/ingestion/curriculum.py#L166); default parser `chemistry` ([catalog.py:65](../backend/app/ingestion/catalog.py#L65)) |
| Learning outcomes (SLOs, the syllabus statements of what a student should be able to do) | Parsed from the syllabus PDF only | `learning_outcomes` | Code format: first letter of subject, chapter, number ([catalog.py:76](../backend/app/ingestion/catalog.py#L76)) |
| Textbooks | `catalog.json` `textbooks` | `textbooks` and four child tables | Chapter splitting and exercise regexes ([structure.py](../backend/app/ingestion/structure.py), [exercises.py](../backend/app/ingestion/exercises.py)) |
| Past papers | `data/curated/papers/*.json` | `past_papers`, `questions` | Title, publisher, licence text, `provenance="third_party"` ([papers.py:97-104](../backend/app/ingestion/papers.py#L97)); board `BISE Peshawar` ([models.py:190](../backend/app/db/models.py#L190)) |
| Model papers and official marking schemes | Same folder, the format with a `paper` key | `past_papers`, `questions`, `marking_schemes` | `provenance="official"`, publisher ([papers.py:143](../backend/app/ingestion/papers.py#L143)) |
| Official documents (syllabus, specifications) | `catalog.json` `syllabi[].document`, `extra_documents` | `source_documents` | `provenance="official"` ([catalog.py:63](../backend/app/ingestion/catalog.py#L63), [catalog.py:92](../backend/app/ingestion/catalog.py#L92)); missing `subject` means `chemistry` ([catalog.py:91](../backend/app/ingestion/catalog.py#L91)) |
| Mock exam patterns | `mock_templates.json` | `mock_exam_templates` | Long questions have at most two parts, `a` and `b` ([mock_exam.py:89](../backend/app/services/mock_exam.py#L89)) |
| Review decisions | `reviews.json`, or `app.cli review` | `questions`, `marking_schemes`, `question_relevance` | Decision-to-status map ([reviews.py:22](../backend/app/ingestion/reviews.py#L22)) |
| Allowed status values | Code only | plain text columns | [models.py:12-16](../backend/app/db/models.py#L12) |
| Display labels for sources and answers | Code only | not stored | [question_views.py:10](../backend/app/services/question_views.py#L10), [marker.py:15](../backend/app/services/evaluation/marker.py#L15) |

## 3. Subjects, classes and curriculum versions

- A **class** is a row with a unique `level` (9, 10) and a `name`.
- A **subject** is a row with a unique `code` (`chemistry`), a `name` and `is_active`. The only effect
  of `is_active=false` found in the code is that the subject selector shows it disabled
  ([Layout.tsx:39](../frontend/src/components/Layout.tsx#L39)). The API does not check it.
- A **curriculum version** has a unique `code`. Exactly one should have `is_default=true`.
  [current_curriculum()](../backend/app/services/question_views.py#L30) picks it. Nothing in the
  database prevents two defaults or none: with two, an arbitrary one is used; with none, an error is
  raised.
- A **curriculum chapter** belongs to one (curriculum, class, subject) and has a `number`, unique within
  that triple. Topics and learning outcomes hang off the chapter.

Current rows: subjects `chemistry`, `physics`; classes 9, 10; curricula `NC-2006` (default) and
`NCP-2026-KP` (no chapters).

| Subject | Class | Chapters | Topics | Learning outcomes |
|---|---|---|---|---|
| Chemistry | 9 | 8 | 100 | 146 |
| Chemistry | 10 | 8 | 88 | 108 |
| Physics | 9 | 9 | 63 | 198 |
| Physics | 10 | 9 | 80 | 193 |

## 4. How files are registered

Every file the app knows about gets one row in `source_documents`. Its `key` is the file path relative
to `data/raw` (all 54 rows have `key` equal to `file_path`).

| `kind` | Rows | `provenance` | Registered by |
|---|---|---|---|
| `textbook` | 4 | `third_party` (from the catalogue; default `user_supplied`) | [textbooks.py:68](../backend/app/ingestion/textbooks.py#L68) |
| `past_paper` (one row per scan file) | 36 | `third_party` | [papers.py:97](../backend/app/ingestion/papers.py#L97) |
| `model_paper` | 4 | `official` | [papers.py:145](../backend/app/ingestion/papers.py#L145) |
| `marking_scheme` | 4 | `official` | [papers.py:147](../backend/app/ingestion/papers.py#L147) |
| `curriculum` | 2 | `official` | [catalog.py:60](../backend/app/ingestion/catalog.py#L60) |
| `tos` (table of specification: the board's exam blueprint) | 4 | `official` | [catalog.py:83](../backend/app/ingestion/catalog.py#L83) |

**Mock exam templates** are not files. They are rows in `mock_exam_templates` that may point at a `tos`
document through `source_file`. If that document is not registered, the template is stored with
`verified=false` ([catalog.py:131](../backend/app/ingestion/catalog.py#L131)).

**sha256** (a fingerprint of a file's bytes) is computed by
[file_sha256()](../backend/app/ingestion/pdf.py#L33) and stored. **Not implemented:** no code compares
it later, so a swapped or damaged file is not detected. It is useful only for your own comparison.

A file that is missing at import time behaves differently by type: a paper scan is still registered with
`sha256` null ([papers.py:78](../backend/app/ingestion/papers.py#L78)); a textbook is skipped
([cli.py:40](../backend/app/cli.py#L40)); an extra document is silently skipped
([catalog.py:88](../backend/app/ingestion/catalog.py#L88)).

Files present in `data/raw` but not registered: `official/emarking4.pdf`, `official/slo_press_2023.pdf`,
`official/tbb_new_books_notification.pdf`, `textbooks/physics_9_kptbb.original.pdf`,
`textbooks/physics_9_pages_64_65.pdf`. The two `physics_9_page_06x.txt` files are used through
`transcriptions` but have no document row.

## 5. How each thing is identified

| Thing | Key pattern | Example | Built at |
|---|---|---|---|
| Document | path under `data/raw` | `past_papers/chem9_2025.pdf` | importers |
| Textbook | written by hand | `physics-10-kptbb` | `catalog.json` |
| Past paper | `{subject}-{level}-{year}-{exam_type}` | `chemistry-9-2024-annual` | [papers.py:107](../backend/app/ingestion/papers.py#L107) |
| Model paper | `{subject}-{level}-{year}-model` | `physics-10-2024-model` | [papers.py:149](../backend/app/ingestion/papers.py#L149) |
| Past MCQ / short / long | `{paper}-A-{n}`, `{paper}-B-{n}`, `{paper}-C-{n}{part}` | `...-annual-C-2a` | [papers.py:117](../backend/app/ingestion/papers.py#L117) |
| Model written | `{paper}-{section}-{n}-{part}` | `...-model-B-1-iii` | [papers.py:164](../backend/app/ingestion/papers.py#L164) |
| Textbook exercise | `{textbook}-ex-{chapter}-{type}-{n}` | `chemistry-10-kptbb-ex-9-mcq-5` | [exercises.py:155](../backend/app/ingestion/exercises.py#L155) |
| AI-generated | `ai-` + 20 hex of sha256(level, chapter, text) | none stored now | [generation.py:114](../backend/app/services/generation.py#L114) |
| Mock template | written by hand | `bisep-physics-9` | `mock_templates.json` |
| Generated mock exam | random UUID (the `id` itself) | - | [mock_exam.py:58](../backend/app/services/mock_exam.py#L58) |

Consequences you need to know:

- A past-paper key does **not** contain the paper code, group or shift. Two papers with the same
  subject, class, year and exam type overwrite each other.
- Changing `exam_type` (say `unspecified` to `annual`) creates a **new** paper and new question keys.
  The old rows stay, and `reviews.json` entries still point at the old keys.
- Exercise keys depend on what the parser reads from OCR. A different scan or parser can renumber them.
- The AI key omits the subject. Two subjects with the same text, class and chapter would collide
  (very unlikely).
- The browser stores question **keys** for attempts, bookmarks and lists
  ([db.ts:9](../frontend/src/storage/db.ts#L9), [Saved.tsx:26](../frontend/src/pages/Saved.tsx#L26)),
  and the API resolves them with `GET /api/questions?keys=...`. Answer marking uses the integer id.

## 6. How extracted content connects to its file

```mermaid
flowchart LR
  F["file in data/raw"] --> D["source_documents"]
  D --> T["textbooks"]
  T --> P["textbook_pages (pdf_page, printed_page, text)"]
  T --> CH["textbook_chapters (printed page range)"]
  CH --> S["textbook_sections"]
  CH --> C["textbook_chunks (page_start, page_end)"]
  D --> PP["past_papers (source_document_id, document_ids)"]
  PP --> Q["questions"]
  T --> Q
```

- A **chunk** is a passage of about 170-230 words used for search
  ([structure.py:7](../backend/app/ingestion/structure.py#L7)). Its page numbers are **printed** page
  numbers.
- To show a cited page, the API looks up `pdf_page` for that textbook and printed page
  ([papers.py:158-169](../backend/app/api/routes/papers.py#L158)). `textbooks.page_offset` is stored
  but this route does not recalculate from it.
- Paper questions have **no page number** (`source_page` is null for all 744). They link to files only
  through `past_papers.document_ids`, a JSON list with no foreign key. For two scans the frontend
  assumes the first is Section A ([documents.ts:6-13](../frontend/src/components/documents.ts#L6)); for
  model papers the second file is the marking scheme.
- Exercise questions have `textbook_id` and `source_page` (printed page) for all 250 rows.

## 7. Telling textbooks and past papers apart

| | Textbook content | Past or model paper |
|---|---|---|
| Parent table | `textbooks` | `past_papers` |
| `source_documents.kind` | `textbook` | `past_paper`, `model_paper`, `marking_scheme` |
| `questions.source_type` | `textbook_exercise`, `ai_generated` | `past_paper`, `model_paper` |
| Question foreign key | `textbook_id` | `past_paper_id` |
| Searched as | passages (`textbook_chunks` index) and questions index | questions index |

In the live data every question has exactly one of the two foreign keys. No database constraint
enforces this.

## 8. Review status and relevance

These are two separate judgements.

**Review status** (`questions.review_status`): is the transcription and answer trustworthy?

| Value | Set by | Effect |
|---|---|---|
| `unreviewed` | importers | Usable in practice, not shown as checked |
| `verified` | `reviews.json` `approve`, `review approve`, `review set --answer` | Shown as checked; importers keep it |
| `flagged` | importers (doubt notes, suspect textbook answers), `hold` | Out of practice (the web option to include them was removed on 4 Dec 2026; the API still accepts `include_unchecked`) |
| `rejected` | `reject` | Out of practice, question search, analytics and paper lists; still returned when asked for by id or key ([papers.py:55](../backend/app/api/routes/papers.py#L55)) |

**Relevance** (`question_relevance.status`, one row per question and curriculum): does the question
belong to this syllabus? Values: `current`, `modified`, `moved`, `out_of_syllabus`, `needs_review`.
[map_questions()](../backend/app/ingestion/mapping.py#L26) writes only `current` or `needs_review`.
The other three come only from `app.cli review set <id> --relevance ...`, which sets `reviewed=true`;
reviewed rows are never overwritten.

**Eligible for practice and mock exams** ([eligible_query()](../backend/app/services/question_views.py#L47)):
relevance for the default curriculum in `current`, `modified`, `moved` **and** review status
`unreviewed` or `verified`. Practice also skips MCQs with no answer
([practice.py:55](../backend/app/services/practice.py#L55)). A question without a relevance row is
invisible to practice, so **run `map` after importing**.

The chapter counts shown in the UI do not apply the missing-answer rule
([meta.py:34-43](../backend/app/api/routes/meta.py#L34)), so they can be slightly higher than what
practice offers (15 textbook MCQs have no answer today).

## 9. Database structure

PostgreSQL 18.6, schema `public`. Alembic (the migration tool that changes the schema in numbered
steps) is at revision `0002`. Models: [models.py](../backend/app/db/models.py). Migrations:
[0001_initial_schema.py](../backend/alembic/versions/0001_initial_schema.py),
[0002_also_accepted.py](../backend/alembic/versions/0002_also_accepted.py). Apply with
`app.cli setup`. Connection: [session.py](../backend/app/db/session.py).

### 9.1 Models against migrations against the live database

I compared all columns, types, nullability, keys, unique constraints, foreign keys, delete rules and
indexes. **No structural difference was found.** Points worth knowing:

- `questions.also_accepted` exists because of migration `0002`; it is the last column in the table.
- Only `source_documents.added_at`, `questions.created_at` and `mock_exams.created_at` have a database
  default. Other defaults (`is_active`, `review_status`, `note` and so on) are applied by SQLAlchemy, so
  a hand-written SQL `INSERT` must supply them.
- There are **no CHECK constraints and no database enum types**. Any text is accepted in status columns.
- The only non-unique indexes are `ix_question_filter` and `ix_chunk_book_chapter`. PostgreSQL does not
  index foreign keys automatically, so for example `questions.past_paper_id` and `questions.textbook_id`
  have none. At the current size (16 MB database) this does not matter.
- SQLAlchemy stores Python `None` in a JSON column as the JSON value `null`, not SQL `NULL`, when the
  value is passed explicitly. Live data has both: `questions.options` is JSON `null` in 193 rows and SQL
  `NULL` in 456; `numeric_spec` is JSON `null` in 65 of its 77 non-NULL rows. In SQL use
  `json_typeof(options) = 'array'`, not `options IS NOT NULL`.
- Code comments are slightly out of date: the mapping `method` comment
  ([models.py:257](../backend/app/db/models.py#L257)) omits `textbook`, which
  [mapping.py:62](../backend/app/ingestion/mapping.py#L62) writes, and lists `manual` and `embedding`,
  which no code writes to that table.

### 9.2 Diagram

```mermaid
erDiagram
  classes ||--o{ curriculum_chapters : has
  classes ||--o{ textbooks : has
  classes ||--o{ past_papers : has
  classes ||--o{ questions : has
  classes ||--o{ mock_exam_templates : has
  subjects ||--o{ curriculum_chapters : has
  subjects ||--o{ textbooks : has
  subjects ||--o{ past_papers : has
  subjects ||--o{ questions : has
  subjects ||--o{ mock_exam_templates : has
  curriculum_versions ||--o{ curriculum_chapters : has
  curriculum_versions ||--o{ textbooks : has
  curriculum_versions ||--o{ past_papers : has
  curriculum_versions ||--o{ question_topic_mappings : has
  curriculum_versions ||--o{ question_relevance : has
  curriculum_versions ||--o{ mock_exam_templates : has
  curriculum_chapters ||--o{ curriculum_topics : contains
  curriculum_chapters ||--o{ learning_outcomes : contains
  curriculum_chapters ||--o{ question_topic_mappings : target
  curriculum_topics |o--o{ learning_outcomes : optional
  curriculum_topics |o--o{ question_topic_mappings : optional
  source_documents ||--o{ textbooks : file
  source_documents ||--o{ past_papers : main_file
  source_documents |o--o{ marking_schemes : file
  source_documents |o--o{ mock_exam_templates : specification
  textbooks ||--o{ textbook_chapters : contains
  textbooks ||--o{ textbook_pages : contains
  textbooks ||--o{ textbook_chunks : contains
  textbooks |o--o{ questions : exercises
  textbook_chapters ||--o{ textbook_sections : contains
  textbook_chapters ||--o{ textbook_chunks : contains
  textbook_sections |o--o{ textbook_chunks : groups
  past_papers |o--o{ questions : contains
  questions ||--o| marking_schemes : scheme
  questions ||--o{ question_topic_mappings : mapped
  questions ||--o{ question_relevance : judged
  questions ||--o{ mock_exam_questions : used_in
  mock_exam_templates ||--o{ mock_exams : generates
  mock_exams ||--o{ mock_exam_questions : contains
```

### 9.3 Tables and columns

All `id` columns are auto-numbered integer primary keys unless stated. `?` marks a nullable column.
"FK" is a foreign key (a column that must match a row in another table). **Cascade** means deleting the
parent deletes the child; **set null** empties the column; **block** (no rule) means the parent cannot be
deleted while children exist.

**classes** (2 rows): `id`; `level` int, unique; `name` varchar(40).

**subjects** (2): `id`; `code` varchar(30), unique; `name` varchar(60); `is_active` bool.

**curriculum_versions** (2): `id`; `code` varchar(30), unique; `name` varchar(160);
`effective_from_year` int?; `effective_to_year` int?; `is_default` bool; `note` text.

**source_documents** (54): `id`; `key` varchar(200), unique; `kind` varchar(30); `title` varchar(300);
`class_level` int?; `subject_code` varchar(30)?; `year` int?; `exam_type` varchar(30)?; `edition`
varchar(80)?; `publisher` varchar(300)?; `source_url` text?; `file_path` varchar(400); `sha256`
varchar(64)?; `provenance` varchar(20); `license_note` text; `added_at` timestamptz, default `now()`.
`class_level` and `subject_code` are plain values, not foreign keys.

**textbooks** (4): `id`; `key` varchar(100), unique; `source_document_id`, `curriculum_version_id`,
`class_id`, `subject_id` (int FKs, block); `title` varchar(300); `academic_year` varchar(20)?;
`noc_reference` varchar(200)?; `page_offset` int; `is_active` bool. No importer sets `is_active` to
false; inactive books are left out of the chunk index and the catalogue.

**curriculum_chapters** (34): `id`; `curriculum_version_id`, `class_id`, `subject_id` (FKs, block);
`number` int; `title` varchar(200); `weight_marks` int?. Unique (`curriculum_version_id`, `class_id`,
`subject_id`, `number`).

**curriculum_topics** (331): `id`; `chapter_id` FK cascade; `code` varchar(20); `title` varchar(300);
`position` int. Unique (`chapter_id`, `code`).

**learning_outcomes** (645): `id`; `chapter_id` FK cascade; `topic_id` int? FK set null; `code`
varchar(30); `category` varchar(60); `text` text; `cognitive_level` varchar(40)?; `position` int. Unique
(`chapter_id`, `code`). No code fills `topic_id`.

**textbook_chapters** (34): `id`; `textbook_id` FK cascade; `number` int; `title` varchar(200);
`start_page`, `end_page` int (printed). Unique (`textbook_id`, `number`).

**textbook_sections** (544): `id`; `chapter_id` FK cascade; `number` varchar(20)?; `title`
varchar(300); `start_page` int; `position` int. No unique constraint. 468 have a number.

**textbook_pages** (1048): `id`; `textbook_id` FK cascade; `pdf_page` int (1-based position in the
file); `printed_page` int; `text` text (raw, uncleaned); `extraction` varchar(30); `confidence` double?.
Unique (`textbook_id`, `pdf_page`). `printed_page` is **not** unique by constraint; 24 front-matter pages
have values below 1. `extraction`: `rapidocr` 1046, `transcribed` 2.

**textbook_chunks** (1554): `id`; `textbook_id` FK cascade; `chapter_id` FK cascade; `section_id` int?
FK cascade; `position` int; `kind` varchar(20) (`body` 1387, `exercise` 143, `summary` 24); `text`
text; `page_start`, `page_end` int. Index `ix_chunk_book_chapter` (`textbook_id`, `chapter_id`).

**past_papers** (24: 4 model, 16 unspecified, 4 annual): `id`; `key` varchar(100), unique;
`source_document_id`, `curriculum_version_id`, `class_id`, `subject_id` (FKs, block); `board`
varchar(60); `year` int; `exam_type` varchar(30); `paper_code` varchar(60)?; `note` text;
`document_ids` json (list of document ids).

**questions** (994):

| Column | Type | Notes |
|---|---|---|
| `id` | int PK | |
| `key` | varchar(160), unique | section 5 |
| `source_type` | varchar(30) | `past_paper`, `model_paper`, `textbook_exercise`, `ai_generated` |
| `past_paper_id` | int? | FK cascade |
| `textbook_id` | int? | FK cascade |
| `class_id`, `subject_id` | int | FK block |
| `question_type` | varchar(10) | `mcq`, `short`, `long` |
| `section_label` | varchar(10)? | `A`, `B`, `C` for papers |
| `question_number` | varchar(20)? | as shown |
| `text` | text | |
| `options` | json? | four strings for MCQs |
| `marks` | int? | |
| `answer_key` | varchar(1)? | `A`-`D` |
| `also_accepted` | varchar(3)? | other correct letters (1 row) |
| `answer_source` | varchar(40) | `none` 588, `unofficial_ai` 183, `official_marking_scheme` 124, `unofficial_web` 43, `textbook_answer_key` 39, `teacher_review` 17 |
| `answer_note` | text | shown after answering |
| `original_chapter` | int? | chapter number as transcribed |
| `original_topic` | varchar(300)? | never written by any code |
| `source_page` | int? | textbook exercises and AI questions |
| `numeric_spec` | json? | `[{label, value, unit, marks}]` |
| `self_mark` | bool | student marks it (diagrams); 4 rows |
| `review_status` | varchar(20) | section 8 |
| `evidence` | json? | AI questions only: `chunk_id`, `quote`, `model`, `outcomes` |
| `created_at` | timestamptz | default `now()` |

Index `ix_question_filter` (`class_id`, `subject_id`, `source_type`).

| Source | MCQ | Short | Long |
|---|---|---|---|
| past_paper | 240 | 220 | 159 |
| model_paper | 48 | 44 | 33 |
| textbook_exercise | 57 | 141 | 52 |
| ai_generated | 0 | 0 | 0 |

Review status today: 972 `unreviewed`, 19 `verified`, 3 `rejected`, 0 `flagged`.

**marking_schemes** (77, all `official`): `id`; `question_id` FK cascade, unique; `source_document_id`
int? FK block; `origin` varchar(30) (`official` or `ai_generated`); `points` json
`[{marks, label, expected}]`; `note` text.

**question_topic_mappings** (994): `id`; `question_id` FK cascade; `curriculum_version_id` FK block;
`chapter_id` FK cascade (to `curriculum_chapters`); `topic_id` int? FK set null; `method` varchar(30)
(`ai_transcription` 744, `textbook` 250); `confidence` double?; `review_status` varchar(20) (always
`unreviewed`; no code changes it). Unique (`question_id`, `curriculum_version_id`).

**question_relevance** (994, all `current`, `chapter_mapping`, `reviewed=false`): `id`; `question_id` FK
cascade; `curriculum_version_id` FK block; `status` varchar(20); `method` varchar(30); `note` text;
`reviewed` bool. Unique (`question_id`, `curriculum_version_id`). "Current" here is an automatic
judgement, not a human check.

**mock_exam_templates** (4, all verified): `id`; `key` varchar(80), unique; `name` varchar(200);
`class_id`, `subject_id`, `curriculum_version_id` (FKs, block); `source_document_id` int? FK block;
`duration_minutes`, `total_marks` int; `verified` bool; `verification_note` text; `structure` json
`{"sections": [...]}`.

**mock_exams** (6): `id` varchar(36) primary key (UUID); `template_id` FK cascade; `warnings` json;
`created_at` timestamptz. One row per generated paper; no answers or results; no code deletes them.

**mock_exam_questions** (186): `id`; `mock_exam_id` FK cascade; `question_id` FK cascade; `section`
varchar(4); `group_number` int; `part` varchar(4)?; `marks` int; `position` int.

**alembic_version** (1): `version_num` varchar(32), primary key.

The ORM also declares delete-orphan relationships (chapter to topics and outcomes; question to scheme,
mappings and relevance; mock exam to items), which delete children when removed through SQLAlchemy.

## 10. Curated JSON formats

`data/curated/papers/`, `reviews.json` and `eval/` are excluded from Git
([.gitignore](../.gitignore)); `catalog.json` and `mock_templates.json` are not. All values in the
examples below are invented.

### 10.1 catalog.json

Read by [catalog.py](../backend/app/ingestion/catalog.py),
[textbooks.py](../backend/app/ingestion/textbooks.py) and
[exercises.py](../backend/app/ingestion/exercises.py). Importers **upsert** (insert, or update the row
with the same key); they do not delete rows you remove from the file.

| Path | Required | Meaning |
|---|---|---|
| `subjects[]`: `code`, `name`, `is_active` | all | Match on `code` |
| `classes[]`: `level`, `name` | all | Match on `level` |
| `curriculum_versions[]`: `code`, plus column names (`name`, `is_default`, `effective_from_year`, `effective_to_year`, `note`) | `code`, `name`, `is_default`, `note` for a new row | Every key except `code` is passed straight to the table, so no extra keys |
| `syllabi[]` (or a single `syllabus`) | one of them | [catalog.py:32](../backend/app/ingestion/catalog.py#L32) |
| `syllabi[].curriculum`, `.subject` | yes | Codes |
| `syllabi[].format` | no, default `chemistry` | PDF parser: `chemistry` or `physics` |
| `syllabi[].document`: `file`, `title`, `url`, `publisher` | `file`, `title` | If the file is missing, parsed topics and SLOs are skipped with a warning |
| `syllabi[].chapters[]`: `class`, `number`, `title`, `weight`, `topics` | first three | `topics` is `[[code, title], ...]`. Within one syllabus entry, `number` must be unique **across classes** ([catalog.py:41-44](../backend/app/ingestion/catalog.py#L41)) |
| `textbooks[]`: `key`, `class`, `subject`, `curriculum`, `title`, `file`, `page_offset`, `chapters` | all (checked at [textbooks.py:19](../backend/app/ingestion/textbooks.py#L19)) | `file` is relative to `data/raw`; `page_offset` = PDF page minus printed page |
| `textbooks[].chapters[]`: `number`, `start`, `end`, `title` | first three | Printed pages, ascending, not overlapping. Title falls back to the curriculum chapter title |
| `textbooks[]`: `publisher`, `academic_year`, `noc`, `source_url`, `provenance`, `license_note` | no | `provenance` defaults to `user_supplied` |
| `textbooks[].offset_changes[]`: `from_pdf`, `offset` | no | New offset from that PDF page onwards |
| `textbooks[].transcriptions[]`: `pdf_page`, `file` | no | Typed text replaces OCR; a missing file is ignored |
| `textbooks[].exercise_answer_key.units` | no | `{"3": "bdaac..."}`: one letter per MCQ number, per chapter |
| `textbooks[].exercise_answer_key.suspect` | no | `{"3-2": "reason"}`: flags that answer |
| `textbooks[].back_matter`, `exercise_answer_key.note`, `_topics`, `_scan_note` | - | **Not read** by any code |
| `extra_documents[]`: `file`, `kind`, `title`, `class`, `subject`, `year`, `url` | `file`, `kind`, `title` | `subject` defaults to `chemistry` |

### 10.2 mock_templates.json

Read by [import_templates()](../backend/app/ingestion/catalog.py#L113). Only `templates` is read;
`_note` is a comment.

| Field | Meaning |
|---|---|
| `key`, `name`, `class`, `subject`, `curriculum`, `total_marks` | required |
| `verified`, `verification_note`, `source_file` | optional; `source_file` is a document key |
| `sections[]`: `code`, `title`, `type` (`mcq`, `short`, `long`), `set`, `attempt`, `marks_each` | `set` = questions printed, `attempt` = questions to answer |
| `sections[].minutes` | optional; summed into `duration_minutes` |
| `sections[].chapters` (mcq, short) | `{"1": 2, "2": 1}`; counts must add up to `set` |
| `sections[].questions` (long) | `[[{"chapter": 1, "marks": 3}, {"chapter": 2, "marks": 4}], ...]`; length equals `set`, each pair adds to `marks_each` |

[validate_template()](../backend/app/ingestion/catalog.py#L96) also requires the sum of
`attempt * marks_each` to equal `total_marks`. `code` must fit 4 characters.

### 10.3 papers/*.json

Every `*.json` directly in the folder is imported in name order; the `drafts/` subfolder is not
([papers.py:186-188](../backend/app/ingestion/papers.py#L186)). A file with a top-level `paper` key is
read as a **model paper**, otherwise as **past papers**
([papers.py:180](../backend/app/ingestion/papers.py#L180)). `_format` and `_transcription` are comments.

Past-paper format ([import_past_file()](../backend/app/ingestion/papers.py#L90)):

```json
{
  "class": 9,
  "subject": "chemistry",
  "source_site": "example.invalid",
  "answer_source": "unofficial_ai",
  "papers": [{
    "year": 2031, "exam_type": "annual", "paper_code": "XX 01", "note": "", "curriculum": "NC-2006",
    "scans": [{"file": "past_papers/example_2031.pdf", "url": "https://example.invalid/paper"}],
    "mcq":   [[1, 1, "Invented question?", ["w", "x", "y", "z"], "B", null]],
    "short": [[1, 1, 4, "Invented short question."]],
    "long":  [[2, "a", 1, 3, "Invented long part."]]
  }]
}
```

| Array | Positions |
|---|---|
| `mcq` | number, chapter, text, 4 options, answer (`A`-`D` or null), option marked on the scan (or null), then optional note strings. At least 6 items |
| `short` | number, chapter, marks, text |
| `long` | question number, part (`""` if none), chapter, marks (may be null), text |

Required per paper: `year`, `exam_type`, `scans` (at least one), `mcq`, `short`, `long`. `curriculum`
defaults to `NC-2006`; `answer_source` to `unofficial_ai`. Any MCQ note, or a scan mark that disagrees
with the answer, makes the question `flagged`. The **last** scan becomes the paper's main document.

Model-paper format ([import_model_file()](../backend/app/ingestion/papers.py#L141)):

```json
{
  "class": 9,
  "subject": "chemistry",
  "paper": {
    "year": 2031, "exam_type": "model", "label": "Model Paper 2031",
    "paper_pdf": "official/example_mp.pdf", "paper_url": "https://example.invalid/mp",
    "scheme_pdf": "official/example_ms.pdf", "scheme_url": "https://example.invalid/ms"
  },
  "mcq": [[1, 1, "Invented question?", ["w", "x", "y", "z"], "C"]],
  "written": [{
    "section": "B", "q": 1, "part": "i", "chapter": 1, "marks": 4, "text": "Invented numerical.",
    "rubric": [[2, "Formula", "invented expected text"], [2, "Answer", "10 units"]],
    "numeric": [{"label": "speed", "value": 10, "unit": "m/s", "marks": 2}],
    "self_mark": false, "flagged": false, "scheme_note": ""
  }]
}
```

`exam_type` must be given (it is copied to the paper row) and should be `model`. A sixth MCQ item is a
note that flags the question. Section `B` becomes `short`, anything else `long`.

Validation for both ([validate_question()](../backend/app/ingestion/papers.py#L27)): non-empty text;
MCQs need exactly four distinct options and an answer `A`-`D` or null; rubric marks may exceed the
question marks by at most 1.

### 10.4 reviews.json

Read by [apply_reviews()](../backend/app/ingestion/reviews.py#L63). Only `decisions` is read; `_about`,
reviewer and date fields, and per-item `teacher` or `settled_by` are records for people.

```json
{"decisions": [{
  "key": "chemistry-9-2031-annual-A-1",
  "decision": "approve",
  "answer": "B",
  "keep_source": false,
  "also_accept": ["C"],
  "note": "Shown to students after answering.",
  "points": [{"index": 0, "expected": "replacement text for marking point 0"}]
}]}
```

| Field | Rule |
|---|---|
| `key`, `decision` | required; `approve` to `verified`, `reject` to `rejected`, `hold` to `flagged`, `release` to `unreviewed` |
| `answer` | MCQ only; sets `answer_source` to `teacher_review` (`unofficial_ai` for `release`) unless `keep_source` |
| `also_accept` | other correct letters; **cleared** when omitted |
| `note` | replaces `answer_note`; **emptied** when omitted |
| `points` | replaces `expected` in an existing marking scheme; the scheme note becomes `note` |

An unknown key is counted as `missing` and skipped. An invalid entry raises `ReviewError`, which aborts
the whole import transaction.

## 11. Outside the database

| Place | Content | Can it be rebuilt? |
|---|---|---|
| `data/raw/textbooks` (about 274 MB), `past_papers` (15 MB), `official` (8 MB) | Source files | **No.** Back it up |
| `data/curated/` | Catalogue, papers, templates, reviews, evaluation sets | **No.** Back it up |
| `data/processed/ocr/<textbook key>/page_0001.json` | OCR cache: `pdf_page`, `text`, `extraction`, `confidence` | Yes, slowly (OCR of four books takes about 80 minutes according to [setup.ps1](../scripts/setup.ps1)) |
| `data/processed/evaluation_report.json` | Output of `app.cli evaluate` | Yes |
| `data/index/textbook_chunks.faiss` + `.json`, `questions.faiss` + `.json` | FAISS vector indexes (lists of numbers used to find similar meaning); the `.json` holds `fingerprint`, `model`, `count` (1554 and 991 now) | Yes, automatically when the fingerprint of the content or model changes ([retrieval.py:64-82](../backend/app/services/retrieval.py#L64)) |
| `.pg/` | PostgreSQL program and data files | Data can be rebuilt by `ingest`, **except** items listed in section 13 |
| Browser IndexedDB `paperwise`, version 1 | Stores `attempts` (key `uid`), `bookmarks` (`key`), `lists` (`id`), `mocks` (`id`), `history` (`uid`) ([db.ts](../frontend/src/storage/db.ts)) | **No.** Use the app's export ([transfer.ts](../frontend/src/storage/transfer.ts)) |
| Browser localStorage | `paperwise.preferences`, `paperwise.theme` | Preferences only |
| Browser sessionStorage | `paperwise.chat.<scope>`, current conversation, last 30 turns | Lost with the tab |
| `teacher_review/` | Review PDFs; no code reads this folder | Not applicable |

The keyword (BM25) part of search is rebuilt in memory at start-up and is not saved.

## 12. Useful read-only queries

Open a session that cannot write (PowerShell, from the project root):

```powershell
$env:PGOPTIONS='-c default_transaction_read_only=on'
& '.\.pg\pgsql\bin\psql.exe' -h 127.0.0.1 -p 5433 -U paperwise -d paperwise
```

Questions by subject, class and source, and how many practice can use:

```sql
SELECT s.code, c.level, q.source_type, count(*) AS total,
       count(*) FILTER (WHERE r.status IN ('current','modified','moved')
         AND q.review_status IN ('unreviewed','verified')
         AND NOT (q.question_type = 'mcq' AND q.answer_key IS NULL)) AS practisable
FROM questions q
JOIN classes c ON c.id = q.class_id
JOIN subjects s ON s.id = q.subject_id
LEFT JOIN curriculum_versions v ON v.is_default
LEFT JOIN question_relevance r ON r.question_id = q.id AND r.curriculum_version_id = v.id
GROUP BY 1,2,3 ORDER BY 1,2,3;
```

Questions the app cannot show in practice because `map` has not run:

```sql
SELECT q.key FROM questions q
WHERE NOT EXISTS (SELECT 1 FROM question_relevance r
  JOIN curriculum_versions v ON v.id = r.curriculum_version_id AND v.is_default
  WHERE r.question_id = q.id);
```

Everything about one question:

```sql
SELECT q.key, q.review_status, q.answer_key, q.answer_source, p.key AS paper, t.key AS book,
       ch.number AS chapter, tp.title AS topic, r.status AS relevance
FROM questions q
LEFT JOIN past_papers p ON p.id = q.past_paper_id
LEFT JOIN textbooks t ON t.id = q.textbook_id
LEFT JOIN question_topic_mappings m ON m.question_id = q.id
LEFT JOIN curriculum_chapters ch ON ch.id = m.chapter_id
LEFT JOIN curriculum_topics tp ON tp.id = m.topic_id
LEFT JOIN question_relevance r ON r.question_id = q.id
  AND r.curriculum_version_id = m.curriculum_version_id
WHERE q.key = 'chemistry-9-2024-annual-A-4';
```

Files belonging to each paper:

```sql
SELECT p.key, d.id, d.file_path
FROM past_papers p
CROSS JOIN LATERAL json_array_elements_text(p.document_ids) AS x(doc_id)
JOIN source_documents d ON d.id = x.doc_id::int
ORDER BY p.key, d.id;
```

Textbook coverage per chapter:

```sql
SELECT t.key, ch.number, ch.start_page, ch.end_page, count(c.id) AS chunks
FROM textbooks t
JOIN textbook_chapters ch ON ch.textbook_id = t.id
LEFT JOIN textbook_chunks c ON c.chapter_id = ch.id
GROUP BY 1,2,3,4 ORDER BY 1,2;
```

Pages with the weakest OCR:

```sql
SELECT t.key, p.pdf_page, p.printed_page, p.confidence
FROM textbook_pages p JOIN textbooks t ON t.id = p.textbook_id
WHERE p.confidence IS NOT NULL ORDER BY p.confidence LIMIT 20;
```

## 13. What a re-import deletes and keeps

> **Warning.** Every command in this section writes to the database.

| Step | Deletes | Updates (overwrites) | Keeps |
|---|---|---|---|
| `import-catalog` | Learning outcomes of each chapter found in the syllabus PDF, then re-creates them ([catalog.py:72](../backend/app/ingestion/catalog.py#L72)) | Subjects, classes, curricula, chapters, topics, official documents | Rows removed from the file |
| `import-textbooks` ([store_textbook](../backend/app/ingestion/textbooks.py#L58)) | That book's chunks, pages, chapters (sections by cascade), then re-inserts with **new ids** | Textbook row and its document row | Textbook id and `is_active`; AI questions (their `evidence.chunk_id` then points to nothing) |
| exercise import, same command ([exercises.py:136](../backend/app/ingestion/exercises.py#L136)) | Exercise questions no longer parsed, unless `verified` or `rejected`; their schemes, mappings, relevance and mock exam items cascade | Other exercise questions, including answer and status | `verified` and `rejected` ones, untouched |
| `import-papers` ([papers.py](../backend/app/ingestion/papers.py)) | **Nothing** | Papers, documents, question text, options, marks, chapter, marking scheme points | For `verified` and `rejected`: status, `answer_key`, `answer_note`, `answer_source` ([papers.py:47-52](../backend/app/ingestion/papers.py#L47)). `also_accepted` is not touched by the file. Questions removed from the file stay in the database |
| `apply_reviews` (after textbooks and papers, or `review apply`) | Nothing | `answer_key`, `also_accepted`, status, note, scheme points for each listed key | Questions not listed. Removing an entry does **not** undo it |
| `import-templates` | Nothing | Templates by key | Removed templates and generated exams |
| `map` | Nothing | Relevance and chapter/topic mapping for every question whose relevance is not `reviewed` | `reviewed=true` rows and their mappings |
| `index` | Rewrites index files if content changed | - | Database |

Notes:

- `unreviewed` and `flagged` questions are overwritten from the file; `release` and `hold` decisions
  survive only because reviews are applied again at the end of the import
  ([papers.py:189](../backend/app/ingestion/papers.py#L189)).
- Marking scheme points are overwritten even for verified questions
  ([papers.py:54-56](../backend/app/ingestion/papers.py#L54)); corrections in `reviews.json` restore
  them.
- `map` also overwrites the topic chosen when an AI question was generated.
- **Lost if the database is rebuilt from files:** decisions made with `app.cli review approve`,
  `reject` or `set` (they are written only to the database), relevance overrides, AI-generated
  questions, mock exams, and any `is_active` change. Put lasting decisions in `reviews.json`.
- Each textbook import is one transaction; all papers together are one transaction
  ([cli.py:43-55](../backend/app/cli.py#L43)). A failure rolls that unit back.
- Tests erase the **test** database schema (`DROP SCHEMA public CASCADE`,
  [conftest.py](../backend/tests/conftest.py)) and refuse to run if it equals the main database URL.

## Files to explore

1. [backend/app/db/models.py](../backend/app/db/models.py) - the schema.
2. [backend/app/ingestion/catalog.py](../backend/app/ingestion/catalog.py) - how the catalogue becomes rows.
3. [backend/app/ingestion/papers.py](../backend/app/ingestion/papers.py) - paper formats and keys.
4. [backend/app/ingestion/textbooks.py](../backend/app/ingestion/textbooks.py) - replace-on-import.
5. [backend/app/services/question_views.py](../backend/app/services/question_views.py) - eligibility.
6. [frontend/src/storage/db.ts](../frontend/src/storage/db.ts) - browser data.

## Practice exercise

Using a read-only session, find the `source_documents` rows that no textbook, past paper or mock
template refers to. Which kind are they, and why is that expected?

<details><summary>Answer</summary>

```sql
SELECT d.id, d.kind, d.file_path FROM source_documents d
WHERE NOT EXISTS (SELECT 1 FROM textbooks t WHERE t.source_document_id = d.id)
  AND NOT EXISTS (SELECT 1 FROM past_papers p WHERE p.document_ids::jsonb @> to_jsonb(d.id))
  AND NOT EXISTS (SELECT 1 FROM mock_exam_templates x WHERE x.source_document_id = d.id);
```

Two rows of kind `curriculum` (the Chemistry and Physics syllabus PDFs). The catalogue import
registers them so they can be listed and previewed, but no table has a foreign key to them: chapters
and learning outcomes do not record which document they came from.
</details>
