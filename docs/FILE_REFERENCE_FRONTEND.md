# File reference: frontend, scripts and top-level files

**What this document covers.** Every file under `frontend/` that you edit (all of `src/`, plus `index.html`, `vite.config.ts`, `tsconfig.json`, `package.json`), the PowerShell scripts in `scripts/`, and the top-level files `start.cmd`, `stop.cmd`, `.env.example`, `.gitignore` and `.gitattributes`. It also explains routing, global state, how the class and subject choice reaches the server, where classes 9/10 and the subjects are hardcoded, and how to change the interface. Everything comes from reading the source as it is on disk. Nothing was built, tested or run in a browser, so statements about on-screen behaviour are read from code unless marked otherwise. Backend files are in [FILE_REFERENCE_BACKEND.md](FILE_REFERENCE_BACKEND.md), technology versions in [TECH_STACK.md](TECH_STACK.md), the whole-system flow in [ARCHITECTURE.md](ARCHITECTURE.md).


> **Interface redesign (4 Dec 2026).** Line numbers and some descriptions below describe the earlier top-bar layout. What changed:
> [Layout.tsx](../frontend/src/components/Layout.tsx) is now a sidebar on a wide screen and a top bar with bottom tabs on a phone (the Ask tab is first, and the phone home screen is the question box);
> [Dashboard.tsx](../frontend/src/pages/Dashboard.tsx) holds the desktop home (a welcome banner, the study cards and your numbers) and the phone home;
> [preview.tsx](../frontend/src/components/preview.tsx) is the side panel (a bottom sheet on a phone) that shows textbook pages and original papers, used by `Citations.tsx` and `DocumentPreview.tsx`, which now only hold buttons;
> [Logo.tsx](../frontend/src/components/Logo.tsx) and [icons.tsx](../frontend/src/components/icons.tsx) are new, and the colours and font are in [index.css](../frontend/src/index.css).
> The "include questions flagged for checking" option was removed from Practice and Mock Exams.
> Second round (4 Dec 2026): the page preview is docked beside the content on a wide screen (the navigation shrinks to icons while it is open), sits below the content on a phone, and can be zoomed (`ZOOM_STEPS` in `preview.tsx`);
> [Ask.tsx](../frontend/src/pages/Ask.tsx) is now a chat layout (conversation list on the left from [ChatList.tsx](../frontend/src/components/ChatList.tsx), question box fixed at the bottom for the first question and every follow-up);
> the mock exam's timer bar is flush with the top edge; Past Papers no longer links to the source websites, and the Trends tab lists every original paper for preview.

## Terms used here

| Term | Meaning |
|---|---|
| Component | A TypeScript function that returns a piece of screen (React). |
| Props | The inputs a component receives from its parent. |
| Hook | A function starting with `use` that gives a component state or behaviour. |
| Context | React's way to share a value with all components below a "provider", without passing props. |
| Scope | In this code, the pair `{ class_level, subject }` sent to the server. |
| IndexedDB | A database inside the browser. |
| `localStorage` / `sessionStorage` | Small key/value stores in the browser. The first persists; the second lasts for one tab. |
| SPA | Single-page application: one HTML page, and JavaScript swaps the screens. |

## 1. Frontend at a glance

```
frontend/
  index.html          page shell and the early dark-mode script
  vite.config.ts      build tool and development proxy
  tsconfig.json       TypeScript settings
  package.json        dependencies and npm scripts
  src/
    main.tsx, App.tsx start-up and routes
    index.css         colours, dark mode, answer text styles
    api/              server calls and response types
    context/          global state (class, subject, server catalogue)
    storage/          everything saved in the browser
    components/       reusable screen parts and hooks
    pages/            one file per screen
    tests/            Vitest unit tests
```

Layering, from the top: `pages` use `components`, `context`, `api` and `storage`. `components` use `api` and `storage`. `api` and `storage` render nothing.

## 2. How routing works

[App.tsx](../frontend/src/App.tsx#L13) wraps the app in `AppProvider`, then `BrowserRouter` (React Router, which maps the URL path to a component). All routes are children of one layout route, so [Layout](../frontend/src/components/Layout.tsx#L27) (header, navigation, footer) stays on screen and the page appears where `<Outlet />` sits ([Layout.tsx:64](../frontend/src/components/Layout.tsx#L64)).

| Path | Component | Query string or route state it reads |
|---|---|---|
| `/` | `Dashboard` | none |
| `/ask` | `Ask` | `?chat=<id>` reopens a saved conversation. `?q=<text>` fills the box. `&send=<class>` also sends it once that class is selected. |
| `/papers` | `PastPapers` | `?q=<text>` fills the search box and searches immediately |
| `/practice` | `Practice` | `?mode=weak`, `?chapter=<number>`, or route state `{ questions }` (from Saved) |
| `/mock` | `MockHome` | none |
| `/mock/:id` | `MockExamPage` | `id` is the exam id; the exam is loaded from IndexedDB, not from the server |
| `/progress` | `Progress` | none |
| `/saved` | `Saved` | none |
| anything else | redirect to `/` | [App.tsx:27](../frontend/src/App.tsx#L27) |

- `Layout` renders no page until `/api/meta` has loaded. Before that it shows a spinner, and on failure an error with **Try again** ([Layout.tsx:59-64](../frontend/src/components/Layout.tsx#L59)). Pages can therefore assume `meta` exists.
- Typing a deep link such as `/progress` works in the built app because FastAPI returns `index.html` for any non-API path that is not a file ([main.py:55-65](../backend/app/main.py#L55)).
- The navigation links come from the `LINKS` array ([Layout.tsx:7-10](../frontend/src/components/Layout.tsx#L7)).
- There is no lazy loading of pages and no React error boundary (a component that catches rendering crashes): **Not implemented**.

## 3. How global state works

There is no state library. There are four separate mechanisms.

| State | Where it lives | Who changes it | How others learn of it |
|---|---|---|---|
| Server catalogue (`meta`: classes, subjects, chapters, textbooks, paper years, AI status) | React state in [AppProvider](../frontend/src/context/AppContext.tsx#L36) | `reload()` | `useApp()` |
| Class and subject (`prefs`) | React state in `AppProvider`, copied to `localStorage` | `setPrefs()` from the header, `Ask` and `Saved` | `useApp()`, `useScope()` |
| Theme | The `dark` CSS class on `<html>`, copied to `localStorage` | [useTheme](../frontend/src/components/theme.ts#L13), used only by the header button | CSS only |
| Progress (answers, bookmarks, lists, mock exams, history) | IndexedDB | functions in [db.ts](../frontend/src/storage/db.ts) | [useStore](../frontend/src/components/hooks.ts#L28), which subscribes to `onProgressChange` |

Details that matter:

- `meta` is fetched once when the app starts. After importing content on the command line, reload the browser page.
- The change notification in `db.ts` is an in-memory list of listeners ([db.ts:95-104](../frontend/src/storage/db.ts#L95)). A second open tab does not refresh when the first tab saves something.
- The theme is not in React context. The system's light/dark setting is read once at page load; changing it while the page is open has no effect until reload.

## 4. How class and subject are stored and sent to the server

```mermaid
flowchart TD
    H["Header: class buttons and subject list (Layout.tsx)"] -->|"setPrefs(changes)"| P["AppProvider state: prefs"]
    P -->|"localStorage key paperwise.preferences"| L[("Browser storage")]
    L -->|"loadPreferences() at start-up"| P
    P --> S["useScope() returns scope and chapters"]
    S -->|"JSON body"| B["POST /api/qa, /api/qa/follow-up, /api/practice/session, /api/practice/generate"]
    S -->|"query string"| Q["GET /api/questions, /api/questions/search, /api/papers, /api/analytics"]
    P -->|"filtered in the browser"| F["Progress, bookmarks, mock templates, mock history"]
```

1. **Stored** as `{"classLevel":9,"subject":"chemistry"}` under `paperwise.preferences` ([AppContext.tsx:47-57](../frontend/src/context/AppContext.tsx#L47)). If storage is blocked, the choice lasts for the visit only.
2. **Loaded** by [loadPreferences](../frontend/src/context/AppContext.tsx#L14). Any class other than exactly `10` becomes `9`. Any string is accepted as a subject, without checking it against `meta.subjects`.
3. **Converted** by [useScope](../frontend/src/context/AppContext.tsx#L69): `classLevel` becomes `class_level`, and `meta.chapters` is filtered to that class and subject.
4. **Sent** with each scoped request. The server validates the class again: `Literal[9, 10]` for JSON bodies ([schemas.py:6](../backend/app/api/schemas.py#L6)) and `ge=9, le=10` for query strings ([papers.py:39](../backend/app/api/routes/papers.py#L39)). The subject is a lower-case code; query routes default it to `chemistry`, but the frontend always sends it.
5. **Not sent** for marking and mock exams. `/api/evaluate` takes a question id, `/api/mock/exams` a template key; the server derives class and subject from those. The browser filters mock templates itself ([MockHome.tsx:20](../frontend/src/pages/MockHome.tsx#L20)).
6. **Reset on change.** Screens are given a `key` built from class and subject, so React throws the old screen away and builds a new one: Ask ([Ask.tsx:54-56](../frontend/src/pages/Ask.tsx#L54)), Past Papers ([PastPapers.tsx:260](../frontend/src/pages/PastPapers.tsx#L260)), Practice setup ([Practice.tsx:178](../frontend/src/pages/Practice.tsx#L178)).
7. **Changed by the app itself** when: reopening a saved conversation ([Ask.tsx:42](../frontend/src/pages/Ask.tsx#L42)); pressing "Ask again in Class N" ([Ask.tsx:122-125](../frontend/src/pages/Ask.tsx#L122)); practising saved questions, which switches to the first question's class and subject ([Saved.tsx:32-33](../frontend/src/pages/Saved.tsx#L32)).

A mock exam response carries `class_level` but no subject, so the browser reads the subject from the first question ([examSubject](../frontend/src/storage/progress.ts#L90)).

## 5. Component tree per page

Arrows mean "renders". Small shared parts (`Button`, `Card`, `Notice`, `Badge`, `Spinner`) from `ui.tsx` are mostly left out.

### Application shell

```mermaid
flowchart TD
    M["main.tsx"] --> A["App"] --> AP["AppProvider"] --> BR["BrowserRouter / Routes"] --> LY["Layout"]
    LY --> SG["Segmented (class)"]
    LY --> SEL["select (subject)"]
    LY --> TB["ThemeButton"]
    LY --> NAV["NavLink list"]
    LY --> OUT["Outlet: current page"]
```

### Home `/`

```mermaid
flowchart TD
    D["Dashboard"] --> PT["PageTitle"]
    D --> N["Notices: no AI key, no textbook, unfinished mock"]
    D --> AC["Four action links"]
    D --> ST["Four number cards"]
    D --> WK["Weak chapters card"] --> MT["Meter"]
```

### Ask AI `/ask`

```mermaid
flowchart TD
    AK["Ask"] --> CV["Conversation"]
    CV -->|"no turns yet"| FF["Question box, More options (Field)"]
    CV -->|"no turns yet"| PH["PhotoInput"]
    CV -->|"each answered turn"| AV["AnswerView"]
    CV --> FU["Follow-up buttons and box"]
    AV --> CALC["Calculation cards"]
    AV --> MD["Markdown"]
    AV --> SRC["Sources"] --> CL["CitationList"] --> CC["CitationCard"]
    AV --> MS["Marking scheme card"]
    AV --> PQ["PastQuestions"] --> QC["QuestionCard"]
```

### QuestionCard (used by Ask, Past Papers, Practice and Saved)

```mermaid
flowchart TD
    QC["QuestionCard"] --> QM["QuestionMeta"]
    QC --> BB["BookmarkButton"]
    QC --> AL["AddToList"]
    QC --> OP["OriginalPapers"] --> DT["DocumentToggles"] --> DP["DocumentPreview"]
    QC --> SLOT["answerArea and children slots"]
```

### Past Papers `/papers`

```mermaid
flowchart TD
    PP["PastPapers"] --> TABS["Segmented: Search, Papers, Trends"]
    PP --> S["Search"] --> G["Groups"] --> RC["ResultCard"] --> QC["QuestionCard"]
    PP --> P["Papers"] --> DP["DocumentPreview"]
    P --> QC2["QuestionCard"]
    PP --> T["Trends"] --> BC["BarChart"]
    T --> TT["Topics table and repeated questions"]
```

### Practice `/practice`

```mermaid
flowchart TD
    PR["Practice"] -->|"session active"| RUN["PracticeRunner"]
    PR -->|"hidden during a session"| SET["Setup"] --> CK["Segmented, Checks, Field"]
    RUN --> QC["QuestionCard"]
    QC --> AI["AnswerInput"]
    QC --> EV["EvaluationView"] --> CL["CitationList"]
    RUN -->|"finished"| SUM["Summary card with Meter"]
```

### Mock exams `/mock` and `/mock/:id`

```mermaid
flowchart TD
    MH["MockHome"] --> TC["One card per template"] --> DT["DocumentToggles (specification)"]
    MH --> HI["Your mock exams list"]
    ME["MockExamPage"] -->|"not yet submitted"| TIM["Timer bar, question number grid"]
    ME -->|"not yet submitted"| AI["AnswerInput"]
    ME -->|"submitted"| R["Results"]
    R --> QM["QuestionMeta"]
    R --> EV["EvaluationView"]
    R --> BB["BookmarkButton, OriginalPapers"]
```

### Progress `/progress` and Saved `/saved`

```mermaid
flowchart TD
    PG["Progress"] --> N["Number cards"]
    PG --> CH["Accuracy by chapter (Meter)"]
    PG --> LISTS["Weak topics, mock results, practice and revision history"]
    PG --> TR["Transfer: export, import, delete"]
    SV["Saved"] --> SG["Segmented: Bookmarks, Lists, To revisit"]
    SV --> QC["QuestionCard (bookmarks)"]
    SV --> RL["Revision list cards"]
```

## 6. Server calls

All calls go through [client.ts](../frontend/src/api/client.ts). Paths are relative (`/api/...`), so the same code works behind the built server and the development proxy.

| Method and path | Client function (line) | Called by | Backend route |
|---|---|---|---|
| `GET /api/meta` | `api.meta` (50) | `AppProvider` | [meta.py:19](../backend/app/api/routes/meta.py#L19) |
| `POST /api/qa` | `api.ask` (52) | `Ask` | [qa.py:15](../backend/app/api/routes/qa.py#L15) |
| `POST /api/qa/follow-up` | `api.followUp` (53) | `Ask` | [qa.py:28](../backend/app/api/routes/qa.py#L28) |
| `POST /api/ocr` (file upload) | `api.ocr` (55) | `PhotoInput` | [qa.py:41](../backend/app/api/routes/qa.py#L41) |
| `GET /api/questions/search` | `api.searchQuestions` (60) | Past Papers search | [papers.py:37](../backend/app/api/routes/papers.py#L37) |
| `GET /api/questions/{id}/related` | `api.related` (62) | `ResultCard` | [papers.py:66](../backend/app/api/routes/papers.py#L66) |
| `GET /api/questions?keys=` | `api.questionsByKeys` (63) | `Saved` | [papers.py:46](../backend/app/api/routes/papers.py#L46) |
| `GET /api/questions?paper_id=` | `api.paperQuestions` (64) | Past Papers "Papers" tab | [papers.py:46](../backend/app/api/routes/papers.py#L46) |
| `GET /api/papers` | `api.papers` (65) | same tab | [papers.py:72](../backend/app/api/routes/papers.py#L72) |
| `GET /api/documents/{id}` | `api.document` (67) | `DocumentPreview` | [papers.py:131](../backend/app/api/routes/papers.py#L131) |
| `GET /api/documents/{id}/pages/{page}/image` | `documentPageUrl` (80), an `<img>` address | `DocumentPreview` | [papers.py:143](../backend/app/api/routes/papers.py#L143) |
| `GET /api/textbooks/{id}/pages/{page}/image` | `pageImageUrl` (81), an `<img>` address | `CitationCard` | [papers.py:158](../backend/app/api/routes/papers.py#L158) |
| `GET /api/analytics` | `api.analytics` (68) | Past Papers "Trends" tab | [papers.py:172](../backend/app/api/routes/papers.py#L172) |
| `POST /api/practice/session` | `api.practice` (69) | `Practice` | [practice.py:20](../backend/app/api/routes/practice.py#L20) |
| `POST /api/practice/generate` | `api.generate` (71) | `Practice` | [practice.py:30](../backend/app/api/routes/practice.py#L30) |
| `POST /api/evaluate` | `api.evaluate` (73) | `PracticeRunner` | [practice.py:42](../backend/app/api/routes/practice.py#L42) |
| `GET /api/mock/templates` | `api.mockTemplates` (74) | `MockHome` | [practice.py:53](../backend/app/api/routes/practice.py#L53) |
| `POST /api/mock/exams` | `api.createMock` (75) | `MockHome` | [practice.py:66](../backend/app/api/routes/practice.py#L66) |
| `POST /api/mock/exams/{id}/submit` | `api.submitMock` (76) | `MockExamPage` | [practice.py:83](../backend/app/api/routes/practice.py#L83) |

- **Defined but never called:** `api.outcomes` (line 51) and `api.documents` (line 66).
- **Server routes the frontend does not use:** `/api/health` (used by `start.ps1`), `/api/documents/{id}/file`, `GET /api/mock/exams/{id}`, `/api/solver/formulas`, `/api/solver/solve`.
- AI marking differs by screen: practice always asks for it (`use_ai` defaults to `true`, [client.ts:73](../frontend/src/api/client.ts#L73)); a mock exam asks only if the "AI marking" box is ticked ([MockExamPage.tsx:175](../frontend/src/pages/MockExamPage.tsx#L175)).

## 7. Browser storage

| Store | Key | Content | Written by | Read by |
|---|---|---|---|---|
| `localStorage` | `paperwise.preferences` | class and subject | `AppContext.tsx:51` | `AppContext.tsx:16` |
| `localStorage` | `paperwise.theme` | `light` or `dark` | `theme.ts:21` | `index.html:12` (the app then reads the CSS class) |
| `sessionStorage` | `paperwise.chat.<class>-<subject>` | the conversation on screen, last 30 turns | `chat.ts:43-44` | `chat.ts:31` |
| IndexedDB `paperwise` v1 | five stores below | progress | `db.ts` | `db.ts` |

| IndexedDB store | Record key | Written by | Read by |
|---|---|---|---|
| `attempts` | `uid` | `PracticeRunner`, `MockExamPage` | `Dashboard`, `Practice`, `Progress`, `Saved`, `MockExamPage` |
| `bookmarks` | `key` (the question's stable key) | `BookmarkButton`, `AddToList` | `BookmarkButton`, `AddToList`, `Saved` |
| `lists` | `id` | `AddToList`, `Saved` | `AddToList`, `Saved` |
| `mocks` | `id` (server exam id) | `MockHome` (create, delete), `MockExamPage` | `MockHome`, `MockExamPage`, `Dashboard`, `Progress` |
| `history` | `uid` | `Ask` (kind `ask`), `Practice` (kind `revise`, weak-topic mode) | `Ask`, `Progress` |

Export and import ([transfer.ts](../frontend/src/storage/transfer.ts)) cover the five IndexedDB stores only. "Delete everything" ([db.ts:137](../frontend/src/storage/db.ts#L137)) also touches only those five: preferences, theme and the on-screen conversation remain. The route state used by Saved to start practice is kept by the browser in its history entry.

## 8. File by file: start-up, API and state

### [main.tsx](../frontend/src/main.tsx)
- **Job:** mounts `<App />` into `<div id="root">` inside React `StrictMode` (extra development checks) and imports `index.css`.
- **Imported by:** `index.html` (script tag). **API / storage:** none.

### [App.tsx](../frontend/src/App.tsx)
- **Job:** provider and route table. `App` (line 13), no props.
- **Imported by:** `main.tsx`. **API / storage:** none directly.

### [api/client.ts](../frontend/src/api/client.ts)
- **Job:** the only place that calls `fetch`.
- **Main parts:** `ApiError` (6) with `status`; `request<T>` (14) adds `/api`, turns network failures into a readable message (status 0) and uses the server's `detail` text for errors; `post` (35) sends JSON; `query` (38) builds query strings, repeats array values and skips `null`, `undefined` and empty strings; `Scope` (47); `api` object (49-78); image URL builders (80-81).
- **Output:** parsed JSON typed by `types.ts`. The types are not checked at run time.
- **Not implemented:** timeouts, retries, request cancelling.
- **Imported by:** `AppContext`, `Citations`, `DocumentPreview`, `PhotoInput`, `PracticeRunner`, and the pages `Ask`, `MockExamPage`, `MockHome`, `PastPapers`, `Practice`, `Saved`.
- **Storage:** none.

### [api/types.ts](../frontend/src/api/types.ts)
- **Job:** hand-written TypeScript shapes of server responses. No generator keeps them in step with the backend, so change both sides together.
- **Main types:** `ClassLevel` (1), `QuestionType` (2), `SourceType` (3), `Chapter` (5), `Meta` (16), `Question` (26), `Citation` (55), `Solution` (72), `QAResponse` (79), `PointResult` (93), `Evaluation` (102), `GroupedQuestions` (118), `SourceDocument` (124), `DocumentPreviewInfo` (140), `Paper` (144), `Analytics` (154), `MockTemplate` (165), `MockItem` (178), `MockExam` (186), `MockItemResult` (199), `MockResult` (209), `OcrResult` (221).
- **Imported by:** `client`, `AppContext`, almost every component and page, `storage/chat`, `storage/db`, `storage/progress`, `tests/chat.test.ts`.

### [context/AppContext.tsx](../frontend/src/context/AppContext.tsx)
- **Job:** global catalogue and class/subject preference.
- **Main parts:** `Preferences` (6); storage key and `DEFAULTS` (11-12); `loadPreferences` (14); `AppProvider` (36, prop `children`) with `reload` (41) and `setPrefs` (47, merges partial changes); `useApp` (62, returns `meta`, `error`, `reload`, `prefs`, `setPrefs`, throws outside the provider); `useScope` (69, returns `scope`, `chapters`).
- **Imported by:** `App`, `Layout`, `Ask`, `Dashboard`, `MockExamPage`, `MockHome`, `PastPapers`, `Practice`, `Progress`, `Saved`.
- **API:** `GET /api/meta`. **Storage:** `paperwise.preferences`.

## 9. File by file: storage

### [storage/db.ts](../frontend/src/storage/db.ts)
- **Job:** IndexedDB schema and access (library `idb`).
- **Record types:** `Attempt` (6), `Bookmark` (24, holds a full copy of the question), `RevisionList` (30), `MockRecord` (38, exam, answers, deadline `endsAt`, result), `HistoryEvent` (48), `Stores` (60).
- **Main parts:** `KEY_FIELD` (70); `database` (86, opens once); `onProgressChange` (99); `getAll` (106), `get` (110), `put` (114), `remove` (119); `writeAll` (125, one transaction, optional clear); `clearAll` (137); `newId` (141); `attemptFrom` (143, builds an attempt from a question and a mark); `toggleBookmark` (151).
- **Imported by:** `hooks`, `PracticeRunner`, `QuestionCard`, `Ask`, `MockExamPage`, `MockHome`, `Practice`, `Progress`, `Saved`, `storage/progress` (type), `storage/transfer`, tests `progress` and `transfer`.
- **API:** none.
- **Warning when changing it:** the database version is `1` and `upgrade` creates every store in `STORE_NAMES` ([db.ts:87-91](../frontend/src/storage/db.ts#L87)). To add a store you must raise the version **and** create only the missing stores; creating an existing store throws an error, which would block access to saved progress.

### [storage/chat.ts](../frontend/src/storage/chat.ts)
- **Job:** the Ask conversation of the current tab, and the message list sent with follow-ups.
- **Main parts:** `Turn` (7), `Chat` (14), `ChatMessage` (20); `newChat` (27); `loadChat` (29, marks unfinished turns "interrupted"); `saveChat` (41, keeps 30 turns, removes the key if empty); `chatHistory` (51, answered turns only, 6000 characters per message, last 20 messages).
- **Imported by:** `Ask`, `db.ts` (type `Turn`), `tests/chat.test.ts`. **Storage:** `sessionStorage`.

### [storage/progress.ts](../frontend/src/storage/progress.ts)
- **Job:** statistics computed in the browser. Pure functions (no storage, no API).
- **Rules:** `WEAK_THRESHOLD` 0.6 (5), `MIN_ATTEMPTS` 3 (6), `RECENT_WINDOW` 20 (8).
- **Functions:** `chapterStats` (21, marks earned over the last 20 attempts per chapter); `weakChapters` (43); `weakTopics` (49, needs 2 attempts, uses all attempts, groups by topic title); `summary` (65); `toRevisit` (77, latest attempt per question below the threshold); `examSubject` (90).
- **Imported by:** `Dashboard`, `MockHome`, `Practice`, `Progress`, `Saved`, `tests/progress.test.ts`.

### [storage/transfer.ts](../frontend/src/storage/transfer.ts)
- **Job:** export to and import from a JSON file.
- **Main parts:** `EXPORT_VERSION` 1 (4), 20 MB limit (5), `ProgressFile` (9), `exportProgress` (16), `isChat` (29), per-store validators `VALID` (36-44), `parseProgressFile` (47, rejects the whole file if one record is bad, and any other version), `importProgress` (81, `merge` or `replace`).
- **Imported by:** `Progress`, tests `chat` and `transfer`. **Storage:** IndexedDB through `db.ts`.
- **Limit found in code:** merge keeps the record with the larger `updatedAt`/`at`/`addedAt` ([transfer.ts:75-92](../frontend/src/storage/transfer.ts#L75)). A saved conversation has no `updatedAt`, and its `at` is the conversation's start time ([Ask.tsx:105-108](../frontend/src/pages/Ask.tsx#L105)). Importing a longer copy of a conversation that already exists therefore does not replace the shorter local one.

## 10. File by file: components

### [components/Layout.tsx](../frontend/src/components/Layout.tsx)
- **Parts:** `LINKS` (7), `ThemeButton` (12), `Layout` (27): header with class buttons, subject list (inactive subjects disabled, "coming later") and theme button; navigation; page outlet; footer with curriculum name and disclaimer.
- **Props:** none. **Imported by:** `App`. **API / storage:** indirectly through `useApp` and `useTheme`.

### [components/theme.ts](../frontend/src/components/theme.ts)
- **Parts:** `Theme` (4), `THEME_KEY` (7), `current` (9), `useTheme` (13) returning `[theme, toggle]`.
- **Imported by:** `Layout`. **Storage:** writes `paperwise.theme`.

### [components/ui.tsx](../frontend/src/components/ui.tsx)
Shared building blocks. Imported by `AnswerInput`, `AnswerView`, `DocumentPreview`, `EvaluationView`, `Layout`, `PhotoInput`, `PracticeRunner`, `QuestionCard` and every page. No API or storage.

| Name (line) | Props | Output |
|---|---|---|
| `Card` (3) | `children`, `className` | bordered box |
| `PageTitle` (7) | `title`, `subtitle?` | page heading |
| `Button` (23) | button attributes, `variant`: `primary`, `secondary`, `quiet`, `danger` (16-21) | button, `type="button"` unless overridden |
| `Segmented` (34) | `label`, `value`, `options`, `onChange` | row of mutually exclusive buttons |
| `Badge` (65) | `tone`: `neutral`, `brand`, `good`, `warn`, `bad` | small label |
| `Spinner` (69) | `label?` | loading indicator |
| `Notice` (78) | `tone`: `info`, `warn`, `error`, `good` | message box |
| `Empty` (88) | `children` | dashed placeholder |
| `Field` (92) | `label`, `children` | labelled form control |
| `inputClass` (101) | constant | shared input styling |
| `Meter` (103) | `value` 0..1, `label` | bar: green from 80%, teal from 60%, else amber |

### [components/hooks.ts](../frontend/src/components/hooks.ts)
- `useLoad(load, deps)` (5): runs a request when `deps` change, returns `data`, `error`, `loading`, `reload`; ignores stale responses.
- `useStore(name)` (28): live list of one IndexedDB store, returns `records`, `error`.
- **Imported by:** `DocumentPreview`, `QuestionCard`, `Dashboard`, `MockHome`, `PastPapers`, `Practice`, `Progress`, `Saved`.

### [components/AnswerView.tsx](../frontend/src/components/AnswerView.tsx)
- **Job:** draws one `QAResponse`.
- **Parts:** `LABELS` per answer mode (10-15), `pagesOf` (19), `PastQuestions` (24, shows 3 then all, links to `/papers?q=`), `Sources` (43), `AnswerView` (71).
- **Props:** `response`, `asked`, `first`, `seen` (question keys already listed), `onSwitchClass(level)`.
- **Behaviour:** the first answer, or an `insufficient` one, shows sources openly; follow-ups collapse them. Any mode other than `ai` shows notices as warnings (line 82).
- **Imported by:** `Ask`. **API / storage:** only through children.

### [components/Markdown.tsx](../frontend/src/components/Markdown.tsx)
- **Job:** renders answer text with `react-markdown`. Images are removed and links become plain text. Prop `text`. Imported by `AnswerView`.
- **Not implemented:** plugins. There is no maths typesetting and no table extension, which matters for a Mathematics subject (**Recommendation (future)**: add maths rendering for answers and for question text, which is plain text in `QuestionCard.tsx:99`).

### [components/Citations.tsx](../frontend/src/components/Citations.tsx)
- **Parts:** `pageLabel` (5), `CitationCard` (7, toggles the excerpt and page images; shows a message if an image fails), `CitationList` (47, nothing if empty).
- **Props:** `CitationList`: `citations`, `title`, `idPrefix?` (no importer passes `idPrefix`).
- **Imported by:** `AnswerView`, `EvaluationView`. **API:** textbook page image.

### [components/DocumentPreview.tsx](../frontend/src/components/DocumentPreview.tsx)
- **Parts:** `DocumentPreview` (7, prop `id`, page-by-page image viewer), `DocumentToggles` (30, prop `documents: {id, label}[]`, one open at a time).
- **Imported by:** `QuestionCard`, `MockHome` (toggles), `PastPapers` (preview). **API:** document details and page images.

### [components/documents.ts](../frontend/src/components/documents.ts)
- **Job:** decides which original files to offer.
- `paperDocuments` (6): model paper: first file "original paper", the rest "marking scheme". Otherwise, if there are several files, section `A` gets the first and any other section the last (assumes objective sheet then subjective sheet).
- `documentsBeforeAnswer` (19): nothing for multiple choice; for model papers only the first file.
- **Imported by:** `QuestionCard`, `tests/documents.test.ts`.

### [components/QuestionCard.tsx](../frontend/src/components/QuestionCard.tsx)
- **Parts:** `SOURCE_TONE` (9), `sourceLine` (11), `QuestionMeta` (21), `BookmarkButton` (34), `AddToList` (44, new list name via a browser prompt; also bookmarks the question so lists can show its text), `OriginalPapers` (78), `QuestionCard` (93).
- **Props of `QuestionCard`:** `question`, `answerArea?`, `children?`, `showOptions` (default true), `beforeAnswer` (default false: when true, hides originals that reveal answers).
- Only `PracticeRunner` sets `beforeAnswer`, so Ask, Past Papers and Saved show originals freely.
- **Imported by:** `AnswerView`, `PracticeRunner`, `MockExamPage`, `PastPapers`, `Saved`. **Storage:** `bookmarks`, `lists`.

### [components/AnswerInput.tsx](../frontend/src/components/AnswerInput.tsx)
- Props `question`, `value`, `onChange`, `disabled?`. Radio buttons lettered `ABCD` for multiple choice with options, otherwise a text area (8000 characters).
- **Imported by:** `PracticeRunner`, `MockExamPage`.

### [components/EvaluationView.tsx](../frontend/src/components/EvaluationView.tsx)
- Props `result`, `selfMarks?`, `onSelfMark?`. Shows marks, method (`METHOD`, line 5), feedback, correct answer, marking points, solution steps, references. When `marks_awarded` is `null` it offers whole-number self-marking buttons.
- **Imported by:** `PracticeRunner`, `MockExamPage`.

### [components/PracticeRunner.tsx](../frontend/src/components/PracticeRunner.tsx)
- **Props:** `questions`, `mode`, `onFinish`.
- **Parts:** `Entry` per question (12), `record` (34), `check` (46), `selfMark` (60, reuses one id so changing the mark updates the same attempt), `go` (68), summary screen (74-89).
- Session state is in memory only: leaving the page loses it.
- **Imported by:** `Practice`. **API:** `/api/evaluate`. **Storage:** `attempts`.

### [components/PhotoInput.tsx](../frontend/src/components/PhotoInput.tsx)
- Prop `onText`. Accepts JPEG, PNG, WebP up to 8 MB (lines 7-8), calls OCR, shows an editable preview, returns at most 2000 characters after confirmation. The 8 MB limit is separate from the server's `MAX_UPLOAD_MB`; change both.
- **Imported by:** `Ask`. **API:** `/api/ocr`.

### [components/BarChart.tsx](../frontend/src/components/BarChart.tsx)
- Props `title`, `unit`, `bars: Bar[]` (`key`, `label`, `value`, `detail`). Horizontal bars with tooltip and a table view whose first column is fixed to "Chapter". No chart library. Imported by `PastPapers`.

## 11. File by file: pages

All pages are imported by `App.tsx`. `formatRemaining` is also imported by a test.

### [pages/Dashboard.tsx](../frontend/src/pages/Dashboard.tsx)
- `Dashboard` (14), actions list (7-12). Shows totals, weak chapters, a warning if no AI key or textbook, and an unfinished mock exam.
- The unfinished-exam notice is **not** filtered by class or subject (line 24).
- **API:** none of its own. **Reads:** `attempts`, `mocks`.

### [pages/Ask.tsx](../frontend/src/pages/Ask.tsx)
- `FOLLOW_UPS` (13), `onEnter` (18), `Ask` (27, handles `?chat=`), `Conversation` (59, prop `chatKey`), `send` (83), automatic send after a class switch (116), `switchClass` (122), `startOver` (127).
- The first question uses `/api/qa` with optional chapter and marks (`1, 2, 3, 4, 7`, line 154). Later ones use `/api/qa/follow-up` with the history; chapter and marks are not sent.
- Follow-up controls appear only when `meta.ai.configured`.
- If you leave the page while waiting, the answer is still written to `history` when it arrives, but the on-screen conversation later shows "interrupted" (read from code).
- **Storage:** `sessionStorage` chat; `history` get and put.

### [pages/PastPapers.tsx](../frontend/src/pages/PastPapers.tsx)
- `Groups` (22, ten at a time), `ResultCard` (51), `Search` (81), `Papers` (133), `Trends` (193, top 15 topics), `PastPapers` (252).
- **API:** search, related, papers, paper questions, analytics. **Storage:** only through `QuestionCard`.

### [pages/Practice.tsx](../frontend/src/pages/Practice.tsx)
- Modes (14-17), question types (19), sources (20), `Checks` (24), `Setup` (39), `start` (62), `generate` (88, one chapter, at most 5 AI questions), `Practice` (163).
- `Setup` is hidden, not removed, during a session so the choices survive.
- **API:** practice session and generate. **Storage:** reads `attempts`; writes a `revise` history event in weak mode.

### [pages/MockHome.tsx](../frontend/src/pages/MockHome.tsx)
- `MockHome` (12), `start` (25): creates the exam on the server, saves it with its deadline, opens `/mock/:id`.
- The history list shows `total_awarded` from the server result, so self-awarded marks are not included (line 73), while the results screen adds them.
- **API:** templates, create. **Storage:** `mocks`.

### [pages/MockExamPage.tsx](../frontend/src/pages/MockExamPage.tsx)
- `formatRemaining` (12), `saveAttempt` (21), `Results` (27, props `record`, `onChange`), `MockExamPage` (94), `submit` (110), timer (137), auto-submit (146), `answer` (161).
- Every answer change is saved at once. The deadline is stored, so reloading does not reset the timer. Auto-submit happens only while this page is open.
- Self-awarded marks are stored as attempts with id `<exam id>:<item id>` and read back from there.
- **API:** submit. **Storage:** `mocks`, `attempts`.

### [pages/Progress.tsx](../frontend/src/pages/Progress.tsx)
- `Transfer` (10) with `download` (16), `choose` (27), `apply` (39); `Progress` (79). Shows up to 25 recent answers and 30 history events.
- The subtitle capitalises the subject **code** (line 96) instead of using the subject name from `meta`; a code with an underscore would show as is.
- **Storage:** reads `attempts`, `mocks`, `history`; export, import and delete all.

### [pages/Saved.tsx](../frontend/src/pages/Saved.tsx)
- `Saved` (12), `practise` (27, fetches up to 200 questions by key and opens Practice), `createList` (40), `drop` (50).
- Bookmarks and "To revisit" are filtered to the current class and subject; revision lists are not.
- The server returns questions requested by key without filtering rejected ones ([papers.py:55-56](../backend/app/api/routes/papers.py#L55)), so an old bookmark can bring a rejected question back into practice.
- **API:** questions by keys. **Storage:** `bookmarks`, `lists`, `attempts`.

## 12. Tests

Run with `npm test` in `frontend/` (not run for this document). Counted from source: 25 cases.

| File | Cases | Covers |
|---|---|---|
| [chat.test.ts](../frontend/src/tests/chat.test.ts) | 4 | follow-up history; imported conversations |
| [documents.test.ts](../frontend/src/tests/documents.test.ts) | 4 | which originals are offered |
| [progress.test.ts](../frontend/src/tests/progress.test.ts) | 8 | statistics and timer format |
| [transfer.test.ts](../frontend/src/tests/transfer.test.ts) | 9 (4 plus 5 bad-file cases) | export, import, validation, using `fake-indexeddb` |

**Not implemented:** tests that render components. `jsdom` and `@testing-library/react` are listed in `package.json` but no file imports or configures them.

## 13. Frontend configuration files

### [index.html](../frontend/index.html)
Page shell: title, description (line 6), inline SVG icon (line 8, teal colour hardcoded), early theme script (lines 9-17), root element, module script. Built by Vite into `frontend/dist/index.html`.

### [vite.config.ts](../frontend/vite.config.ts)
Vite is the development server and bundler. Plugins: React and Tailwind. Development server on port 5173, forwarding `/api` to `http://127.0.0.1:8000` (line 9). If you change `API_PORT` in `.env`, change this line too: the frontend reads no `.env` value.

### [tsconfig.json](../frontend/tsconfig.json)
Strict type checking, unused names are errors, `noEmit` (Vite produces the JavaScript). Only `src/` is checked, so `vite.config.ts` is outside `tsc --noEmit`.

### [package.json](../frontend/package.json)

| Command (in `frontend/`) | Effect |
|---|---|
| `npm run dev` | development server with live reload at `http://localhost:5173`; needs the backend running |
| `npm run build` | type check, then **replaces** `frontend/dist/` |
| `npm run preview` | Vite preview of the built files (**Not verified** in this project) |
| `npm test` | Vitest, one run |
| `npm run typecheck` | `tsc --noEmit` |

Runtime dependencies: `react`, `react-dom`, `react-router-dom`, `react-markdown`, `idb`. Build and test: `vite`, `@vitejs/plugin-react`, `tailwindcss`, `@tailwindcss/vite`, `typescript`, `vitest`, `fake-indexeddb`, type packages, and the two unused ones above. `package-lock.json` pins exact versions. There is no linter, although the source contains `eslint-disable` comments.

Node version: the README says "Node.js 20 or newer", but the installed packages declare stricter ranges: Vite needs `^20.19.0 || >=22.12.0`, Vitest `^22.12.0 || ^24.0.0 || >=26.0.0`, jsdom `^22.22.2 || ^24.15.0 || >=26.0.0`.

## 14. Scripts and top-level files

### [scripts/db.ps1](../scripts/db.ps1)
- **Job:** manages the portable PostgreSQL in `.pg\`.
- **Input:** one action: `setup`, `start`, `stop`, `status` (line 5). Fixed port 5433 and version 18.6-1 (13-14).
- **Parts:** `Get-Binaries` (16, downloads about 340 MB and extracts `bin`, `lib`, `share`; skipped if `pg_ctl.exe` exists; no checksum check), `Test-Running` (37), `Start-Database` (43), `switch` (53-75).
- `setup` also initialises the data folder with password-free local login and creates databases `paperwise` and `paperwise_test`.
- **Called by:** `setup.ps1`, `start.ps1`, `stop.cmd`.
- **Changes the machine:** `setup` downloads and creates files; `start` and `stop` start and stop the server.

### [scripts/setup.ps1](../scripts/setup.ps1)
- **Job:** first-time installation. Switch `-SkipIngest`.
- **Steps:** copy `.env.example` to `.env` if missing (20-23); `db.ps1 setup`; create the Python 3.12 environment; `pip install`; `npm install` and `npm run build`; then `python -m app.cli ingest`, or only `setup` with `-SkipIngest` (39-47). `Invoke-Checked` (13) stops on a failing command.
- > **Warning:** installs packages, replaces `frontend/dist` and, without `-SkipIngest`, writes to the database, search indexes and data cache. See [CONTENT_INGESTION.md](CONTENT_INGESTION.md).

### [scripts/start.ps1](../scripts/start.ps1)
- **Job:** daily start. Switch `-NoBrowser`.
- **Steps:** require the Python environment (12); start the database (13); require `frontend/dist/index.html` (14-16); read `API_PORT` from `.env`, default 8000 (18-23); a background job waits for `/api/health`, up to 60 tries, then opens the browser (24-33); run `python -m app.cli serve` in `backend/` (36-37). `Ctrl+C` stops the server; the database keeps running.
- It does not rebuild the frontend. After editing `src/`, run `npm run build`.

### [start.cmd](../start.cmd) and [stop.cmd](../stop.cmd)
Wrappers that run PowerShell with an execution-policy bypass for that run only. `start.cmd` passes its arguments to `start.ps1`. `stop.cmd` runs `db.ps1 stop` and stops only the database. Both pause if there is an error.

### [.env.example](../.env.example)
Template for `.env`, read by the backend settings class ([config.py:12-37](../backend/app/core/config.py#L12)).

| Group | Variables |
|---|---|
| Database | `DATABASE_URL`, `TEST_DATABASE_URL` (the port must match `db.ps1`) |
| AI providers | `LLM_PROVIDER_ORDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OLLAMA_MODEL`, `OLLAMA_BASE_URL`, `LLM_TIMEOUT_SECONDS` |
| Retrieval and OCR | `EMBEDDING_MODEL`, `RERANKER_MODEL`, `OCR_ENGINE` |
| Server | `API_HOST`, `API_PORT`, `MAX_UPLOAD_MB`, `LOG_LEVEL` |

The settings class also has `data_dir`, which the template does not list. Never commit `.env`.

### [.gitignore](../.gitignore)
Excludes secrets (`.env`, `.env.*` except the example), copyrighted or derived content (`data/raw`, `data/processed`, `data/index`, `data/curated/papers`, `data/curated/eval`, `data/curated/reviews.json`, `teacher_review/`), the local database, Python and Node build output, logs and editor folders. When you add content folders for a new subject, check that they fall under these paths.

### [.gitattributes](../.gitattributes)
Automatic line-ending handling; `*.cmd` and `*.ps1` always use Windows line endings.

## 15. Hardcoded classes and subjects

### Classes 9 and 10

| Place | What is fixed | Effect when adding Class 11 or 12 |
|---|---|---|
| [types.ts:1](../frontend/src/api/types.ts#L1) | `ClassLevel = 9 \| 10` | extend the type first |
| [Layout.tsx:36](../frontend/src/components/Layout.tsx#L36) | the two class buttons | buttons do not appear; `meta.classes` is available but unused |
| [AppContext.tsx:12](../frontend/src/context/AppContext.tsx#L12) | default class 9 | only the first-visit choice |
| [AppContext.tsx:18](../frontend/src/context/AppContext.tsx#L18) | anything but 10 becomes 9 | a saved 11 or 12 silently turns into 9 after reload |
| [transfer.ts:38](../frontend/src/storage/transfer.ts#L38) | imported attempts must be class 9 or 10 | an export containing Class 11 answers is rejected as a whole |
| [index.html:6](../frontend/index.html#L6) | description text | wording |

Related: the "other class" suggestion ([AnswerView.tsx:87-93](../frontend/src/components/AnswerView.tsx#L87), type at [types.ts:89](../frontend/src/api/types.ts#L89)) shows whatever the server sends, but the server computes it as `19 - level` ([qa.py:233](../backend/app/services/qa.py#L233)), which only pairs 9 with 10. Server-side class limits are at [schemas.py:6](../backend/app/api/schemas.py#L6), [papers.py:39](../backend/app/api/routes/papers.py#L39), lines 48, 73 and 174 of the same file, and [cli.py:226](../backend/app/cli.py#L226). The full backend list belongs to [ADDING_SUBJECTS_AND_CLASSES.md](ADDING_SUBJECTS_AND_CLASSES.md).

### Subjects

| Place | What is fixed |
|---|---|
| [AppContext.tsx:12](../frontend/src/context/AppContext.tsx#L12) | default subject `chemistry` |
| [Layout.tsx:38](../frontend/src/components/Layout.tsx#L38) | fallback list with Chemistry only, used while `meta` is missing |
| [PastPapers.tsx:115](../frontend/src/pages/PastPapers.tsx#L115) | chemistry example word in the search placeholder |
| [progress.test.ts:10](../frontend/src/tests/progress.test.ts#L10) (also lines 17-53), [transfer.test.ts:7-8](../frontend/src/tests/transfer.test.ts#L7), line 21 | test data |

`physics` appears nowhere in `frontend/src`. The subject list otherwise comes from the server, so a new subject appears in the header without a frontend change.

### Related assumptions to check for new subjects or boards

| Place | Assumption |
|---|---|
| `AnswerInput.tsx:15`, `QuestionCard.tsx:102`, `MockExamPage.tsx:75` | four options, A to D |
| `types.ts:2`, `Practice.tsx:19` | only `mcq`, `short`, `long` |
| `Ask.tsx:154` and [schemas.py:20](../backend/app/api/schemas.py#L20) | answer marks 1, 2, 3, 4, 7 |
| `documents.ts:11` | two scanned sheets, Section A on the first |
| `Markdown.tsx`, `QuestionCard.tsx:99` | no maths typesetting |
| `Dashboard.tsx:29`, `Layout.tsx:68`, `index.html:6` | BISE Peshawar wording |
| `index.html:2`, `PhotoInput.tsx:63` | English, left-to-right; no handwriting |

## 16. How to change the interface

### Styling
Tailwind CSS (utility classes written in `className`) is configured inside [index.css](../frontend/src/index.css); there is no `tailwind.config` file. Change shared looks in `ui.tsx` first, then individual pages.

### Dark mode mechanism

```mermaid
flowchart TD
    A["index.html script runs before drawing"] -->|"saved dark, or no choice and system is dark"| B["adds class dark to html"]
    C["ThemeButton calls toggle()"] --> D["theme.ts saves paperwise.theme"]
    D --> E["adds or removes class dark"]
    B --> F["index.css html.dark redefines colour variables"]
    E --> F
```

- Components use **no** `dark:` classes. `html.dark` ([index.css:15-57](../frontend/src/index.css#L15)) gives the same colour names new values: greys are inverted, status colours become dark backgrounds with light text.
- Three special rules ([index.css:60-62](../frontend/src/index.css#L60)): `bg-white` becomes the dark surface colour (`text-white` stays white), the primary button hover keeps a dark teal, and the chart tooltip stays black.
- `brand-700` is deliberately not redefined; it is the same in both themes.
- If you use a colour shade that is not redefined (for example a new `slate-400` or any new colour family), add it to the `html.dark` block, or it will look the same in both themes.
- The key `paperwise.theme` is written twice: [theme.ts:7](../frontend/src/components/theme.ts#L7) and [index.html:12](../frontend/index.html#L12). Keep them equal.
- **Bug found by reading the CSS:** in the built stylesheet, utility classes sit inside `@layer utilities`, while `html.dark .bg-white` is outside any layer, so it always wins. In dark mode, elements that combine `bg-white` with `hover:bg-slate-100` or `hover:bg-red-50` (secondary and danger buttons, unselected `Segmented` buttons, the theme button, follow-up chips, the photo and import labels) should show no hover background. Not checked visually.

### Common changes

| Goal | Edit |
|---|---|
| Brand colour | `index.css:4-8`, dark values `index.css:29-32`, hover `index.css:61`, icon colour in `index.html:8` |
| Button, badge or notice looks | `ui.tsx` (`BUTTON` line 16, `BADGE` line 57, `Notice` line 78) |
| Answer text spacing | `.prose-answer` rules, `index.css:76-83` |
| Add a page | new file in `pages/`, a `<Route>` in `App.tsx`, an entry in `LINKS` (`Layout.tsx:7`), optionally `ACTIONS` in `Dashboard.tsx:7` |
| Show a new server field | backend response, then `types.ts`, then the component |
| New server call | add it to the `api` object in `client.ts`; load it with `useLoad` |
| New saved data | see the warning under `db.ts`; also add a validator in `transfer.ts` (`VALID`) |
| Widen the page | `max-w-4xl` appears four times in `Layout.tsx` |

### Working loop

1. In `backend/`: `.venv\Scripts\python.exe -m app.cli serve --reload` (serves the API).
2. In `frontend/`: `npm run dev`, then open `http://localhost:5173`.
3. Before using the normal start script again: `npm run typecheck`, `npm test`, `npm run build` (the last replaces `frontend/dist`).

Using the app in a browser writes to that browser's storage, and creating a mock exam writes a row to the database. The development address and `127.0.0.1:8000` are different origins, so each has its own saved progress and preferences.

## Files to explore

1. [App.tsx](../frontend/src/App.tsx): the whole route table.
2. [context/AppContext.tsx](../frontend/src/context/AppContext.tsx): class and subject.
3. [api/client.ts](../frontend/src/api/client.ts) with [api/types.ts](../frontend/src/api/types.ts): the contract with the server.
4. [components/ui.tsx](../frontend/src/components/ui.tsx) and [index.css](../frontend/src/index.css): the look.
5. [pages/Ask.tsx](../frontend/src/pages/Ask.tsx) with [components/AnswerView.tsx](../frontend/src/components/AnswerView.tsx): the richest screen.
6. [storage/db.ts](../frontend/src/storage/db.ts) and [storage/transfer.ts](../frontend/src/storage/transfer.ts): saved progress.

## Practice exercise

Reading only, change nothing. Suppose the server already offers Class 11, and you add only a third button to `Layout.tsx`. A student selects it, answers questions, exports progress, and reloads the page. Using the source, name the places in `frontend/src` that still cause trouble and say what the student would see.

<details><summary>Answer</summary>

1. [types.ts:1](../frontend/src/api/types.ts#L1): `ClassLevel` allows only 9 or 10, so the type check in `npm run build` rejects a button with value 11 until the type is extended.
2. [AppContext.tsx:18](../frontend/src/context/AppContext.tsx#L18): after reload the saved 11 is read as 9, so the app silently returns to Class 9.
3. [transfer.ts:38](../frontend/src/storage/transfer.ts#L38): importing the exported file fails with a message that the "attempts" part contains a damaged record, and nothing is imported.
4. Outside the frontend, requests would still be refused by [schemas.py:6](../backend/app/api/schemas.py#L6) and the `le=10` limits in [papers.py](../backend/app/api/routes/papers.py#L39) unless the backend was changed too (the exercise assumes it was).

</details>
