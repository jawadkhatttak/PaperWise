# PaperWise project status

Last updated: 30 November 2026

## Summary

The application runs locally for Class 9 and 10 **Chemistry and Physics**. Two things limit it today:

1. **AI features are only partly measured.** In a first sample graded by an AI assistant, 30 of 37
   study questions were answered correctly (81%, target 80%; textbook questions 74%). AI marking and
   follow-up chat are essentially unmeasured. See [docs/AI_QUALITY.md](docs/AI_QUALITY.md).
2. **Almost no loaded content has been checked by a person.** A teacher reviewed 25 doubtful
   questions, then the 3 left open and 5 marking-scheme items. The other questions were
   transcribed by an AI assistant or by OCR and are unchecked; the owner has tried the app and
   decided to leave them as they are.

## Loaded content

| Item | Chemistry | Physics |
|---|---|---|
| Textbooks (third-party scans, awazeinqilab.com) | IX 2023-24, X 2024-25 | IX 2026-27 printing, X 2025-26 |
| Textbook passages | 672 | 882 |
| Past-paper questions, 2021-2025 (both classes) | 310 | 309 |
| Official model paper questions / with marking schemes | 62 / 38 | 63 / 39 |
| Textbook exercise questions | 250 | none (see known issues) |
| Topics / learning outcomes | 188 / 254 | 143 / 391 |
| Checked by a teacher: approved / advised against | 16 / 1 | 10 / 2 |

- 2021-2024 papers: scans from ilmkidunya.com, transcribed by an AI assistant.
- 2025 papers: typed text and scans from tayarri.com (the site removed the shaded answer bubbles),
  compared with the scans by an AI assistant. Headed "Fresh/Reappear"; annual or supplementary is
  not stated.
- Model papers, marking schemes, syllabus and specifications: bisep.edu.pk. Chemistry IX 2022-23,
  X 2024; Physics IX 2022-23, X 2024.
- Exam patterns: 65 marks, 180 minutes, four patterns from the Tables of Specification.
- Physics topic numbers and titles follow the textbooks; the syllabus document does not number them.

## Research findings

- **Applicable curriculum:** the BISE Peshawar SLO document is the National Curriculum 2006. News
  reports ([Pakera](https://pakera.pk/kp-national-curriculum-2026-class-9-12-from-2027-subjects-textbooks/),
  [TechJuice](https://www.techjuice.pk/kp-replaces-20-year-old-curriculum-with-new-ncp-2026-for-grades-ix-xii/))
  say Khyber Pakhtunkhwa adopts the National Curriculum 2026 for grades 9-12 from academic year 2027.
  The official notification was not reviewed. PaperWise targets the 2006 curriculum for 2026-27.
- **Editions:** all four loaded textbooks follow the 2006 curriculum. Whether a later reprint is current
  was not confirmed with the Textbook Board.
- **Official downloads:** bisep.edu.pk supplied the curriculum, model papers, marking schemes and
  specifications. No official textbook download was found; the book listing on the Textbook Board
  portal was not retrieved.

### Not obtained

- Any paper identified as supplementary.
- Class 9 specifications newer than 2022-23.
- 2026 papers (not wanted yet, owner's decision).
- An official answer key for any past paper.
- Official copies of the textbooks.
- The 2026 curriculum documents and textbooks.

## Features

| Feature | State | Notes |
|---|---|---|
| A. Textbook question answering and citations | Working | Answers from the book when it can, otherwise from AI with a warning (owner's request). Sources shown openly, closest past-paper questions listed, other class suggested. Without a key, quotes relevant sentences. |
| B. Explanation styles | Working, AI only | Style selector removed (owner's decision). Follow-up chat with five quick buttons does the same job. |
| C. External sources with consent | **Removed** | Owner's decision: the AI answers instead, with a warning. |
| D. Past-paper search, repeats, originals | Working | Closest matches first, ten at a time. Each question offers only the sheet it is printed on. |
| E. Analytics | Working | Counts and marks by chapter and topic, repeated questions. |
| F. Five practice modes | Working | AI-generated questions need a key. |
| G. Mock exams | Working | Official distribution; timer survives reload; auto-submit. |
| H. Answer evaluation | Working | See limits below. |
| I. Numerical solver | Chemistry only | Reads chemistry questions in Ask AI and marking. A few Physics formulas exist in the API (`/api/solver`) but do not read Physics question text. |
| J. Photo questions | Working | Printed English; editable preview. |
| K. Guest progress | Working | Dashboard, weak areas, bookmarks, lists, export/import, dated revision history with saved conversations. |
| Appearance | Working | Light and dark mode; works at phone width. |
| Curriculum-aware model | Working | See limits on adding a second syllabus. |
| Ingestion and review | Working (command line) | No web admin screen. |

## Measured quality (30 November 2026)

`python -m app.cli evaluate`. The evaluation sets were compiled by an AI assistant and should be
treated as **development results**. One Physics test page number was corrected after a first run.

| Measure | Result | Target |
|---|---|---|
| Relevant textbook page in top 3, hybrid (101 questions) | **96.0%** (top 1: 86.1%) | 85% |
| of which Chemistry (64) | 95.3% (top 1: 87.5%) | |
| of which Physics (37) | 97.3% (top 1: 83.8%) | |
| Cited excerpt found on the cited pages (303 citations) | **100%** | |
| Numerical final answer, Chemistry only (21 questions) | **95.2%**; the one miss is Kc, not supported | 90% |
| Answer correctness (37 study questions, AI-graded) | 81%; needs a human judge | 80% |
| Textbook questions recognised as covered (101) | 100% | |
| Off-syllabus questions declined without AI (12, written for Chemistry) | 75% | |
| Repeated/similar/related labels (20 pairs) | 80% | |
| Keyword marker on the scheme's own wording / unrelated text (73) | 100% / 2.5% | |

The marker figures are a sanity check only. They do not show how accurately real student answers
are marked.

Tests: 216 backend tests and 25 frontend tests passed. In Microsoft Edge, 7 checks of the latest
interface changes (with a Groq key) and 13 walk-throughs (AI off) passed. The browser scripts were temporary
and are not part of the repository.

The retrieval and numerical figures above were not re-run; those parts did not change. The search
limits and the calculation check were tuned on a handful of examples and are not measured. The
"other class" suggestion never named the wrong class on the 101 retrieval questions it was
calibrated on.

## Known issues and limits

**Content accuracy**
- OCR loses some subscripts and symbols (for example C3H8 read as "CHg"), mostly in formulas and
  equations. The page image is the reference.
- Only a minority of Class 9 textbook multiple choice questions parsed (15), none with answers
  (the book prints no key). Some short questions carry OCR noise or merged sub-parts.
- Past-paper MCQ answers are **unofficial**. Marks filled in on the scans disagreed in several places.
- A second teacher review on 4 December 2026 settled the last doubtful items: rock weathering is B
  (oxides of carbon), inland water is C, wave reflection is B (frequency; speed and wavelength are
  also accepted), and the weather-balloon answer stays B. The same review confirmed four changes to
  official marking schemes (vitamin B list, radioactivity definition, Pascal's law, and 3 marks for
  Chemistry IX 2023 model Q4 part ii).
- Three questions a teacher advised against are removed from practice, search and paper lists:
  Chemistry IX 2023 Q10, Physics IX 2021 Q6 and 2025 Q2.
- The teacher's weather-balloon answer (Chemistry X 2024 Q1) is general knowledge: the textbook never mentions weather balloons (checked by text search on 4 December 2026), and the note on the question says so.
- Class 9 Chemistry printed pages 243 and 244 (halogen reactions) were typed from the page images because OCR dropped the arrows of their equations.
- One official marking scheme (Chemistry X 2024 model paper, vitamin B) listed nine vitamins while saying eight; the textbook's list of eight is shown instead, with a note.
- Physics IX printed pages 64 and 65 were missing from the downloaded scan. The owner supplied
  them; their text is typed (formulas written in plain characters), and figures are only in the page
  image.
- **No Physics textbook exercise questions**: their question numbers are lost in OCR.
- Several 2023-2025 long questions have no printed part marks; mock exams assign them and say so.
- Annual or supplementary status is unstated for the 2021-2023 papers.
- Chapter of each past question was assigned by AI. Topic mapping is automatic and sometimes wrong.
- Relevance is "current" for almost everything because paper and student curricula are the same;
  this is an automatic judgement, not a review.

**Marking**
- Only 77 official-scheme questions can be marked automatically in writing (plus chemistry
  numericals). Other
  written questions are **self-marked** unless an AI key is set, when the mark is a labelled estimate.
  A mock exam therefore relies largely on self-marking without a key.
- Keyword marking cannot tell whether a sentence using the right words is true.
- Diagrams and structural formulae are always self-marked.
- Without a scheme, numerical marks split 75% result / 25% working by PaperWise's own rule.
- When a mock exam needs a long-question part with different marks, marks are scaled and a warning shown.

**Features**
- Re-running `import-papers` updates question text from the file. Verified or rejected status and
  reviewed answers are kept; to change wording permanently, edit the JSON file.
- `extract-paper` reads digital PDFs well and photographs poorly.
- Scans of 2021-2024 papers show filled-in answer bubbles. Practice hides the original of a
  multiple choice question until it is answered; Ask AI and Past Papers do not.
- AI answers can be wrong or go beyond the syllabus. Citation markers are only checked to exist,
  not to support the sentence.
- A practice session is lost if the student leaves the Practice page.
- A conversation that is still waiting for its answer is lost if the tab is closed.
- Search can still miss a related question, or list a loosely related one further down.
- The calculation check reads only simple "a ÷ b = c" and "a × b = c" statements; other wrong
  numbers pass unnoticed.
- Some citation section headings are wrong (for example Electric Field pages in Physics X are
  headed "Electrostatic Induction"). The page numbers and images are correct.
- Revision history entries saved before 30 November 2026 hold the question only.
- Free AI tiers limit requests per minute; a busy chat can hit the limit.
- Answers labelled "From your textbook" can still contain a wrong or misplaced citation.
- English only. No handwriting recognition.

## Pending, in suggested order

1. Re-measure the AI answers after the fixes listed in docs/AI_QUALITY.md; have a teacher judge a sample of AI answers. (Phase 0 and Phase 1 of docs/ROADMAP.md are done: backup, safe tests, fresh indexes, consistent imports, clearer errors.)
2. Optional: have a teacher spot-check past-paper answers and chapter assignments (the owner has
   decided to leave them for now).
3. Replace third-party textbooks with official or owned copies.
4. Marking schemes for past-paper written questions.
5. Held-out evaluation sets written by someone who did not build the system.
6. Physics calculator and textbook exercises; Kc calculations; web review screen.
7. Later, by the owner's decision: 2026 papers and the 2026 curriculum.

## Architectural decisions

| Decision | Reason |
|---|---|
| Portable PostgreSQL 18 on port 5433 | Meets the PostgreSQL requirement without admin rights (chosen by the owner). |
| Gemini, Groq, OpenRouter, optional Ollama, with fallback | Free tiers, configurable (owner's choice). |
| RapidOCR with an English recognition model instead of EasyOCR/Tesseract | Tested on textbook pages: RapidOCR's default model dropped spaces; EasyOCR took 22 s/page and misread formulas; the English model took about 7 s/page and read best. Tesseract was not tested (not installed). Both alternatives remain selectable. |
| Cross-encoder reranker off by default | With `ms-marco-MiniLM-L-6-v2`, top 3 rises from 96.0% to 98.0% but top 1 falls from 86.1% to 80.2% and MRR from 0.906 to 0.885. |
| BM25 and FAISS indexes in memory/files, rank fusion | Small corpus; simple and fast. |
| Curated JSON for papers | Reading scans directly was more accurate than OCR for formulas, and gives a reviewable record. |
| AI may use general knowledge when the book is not enough, and in follow-ups | Owner's request. Replaces the original textbook-only and consent-first rules for AI answers; a visible warning keeps it from being mixed in silently. |
| Conversation held in the browser, sent with each follow-up | No accounts or server-side student data. |
| Originals of multiple choice questions hidden in practice until answered | Owner's decision. |
| Answers never sent before marking | Practice and exam responses omit keys and schemes. |
| Mock exams stored without student data | Grading stays consistent while progress remains in the browser. |
| Question `key` used in browser storage | Survives database re-imports and moves between computers. |
| Typed page text kept in files beside the scan | A new OCR run does not lose it. |
| Several accepted options (`also_accepted`) | Some past-paper questions have more than one correct choice; wording is never changed. |
| Textbook rows updated in place | Re-import keeps linked questions and review decisions. |
| Page offsets can change within a book (`offset_changes`) | Keeps citations right for scans with missing pages. |
| Chemistry calculator not applied to Physics | Its text patterns would misread Physics numericals. |
