# AI quality

## What this document covers

A first measurement of PaperWise's AI features, run with the application's own services and one real AI provider (Groq, model `openai/gpt-oss-120b`), judged on 2026-11-30. It covers 40 answered questions and one question-generation run. **Answer marking and follow-up chat had no results yet.** The judge was an AI assistant, not a teacher. The per-case verdicts are in `data/processed/ai_quality/judgements.json`, which is not in git.

## Status

**The test was stopped early at the owner's request.** After the grading below, one marking case ran (`mark-01-good`: the AI gave 4 of 4, as intended; keyword marking gave 3). One case proves nothing about marking. The cases, results and runner are in `data/processed/ai_quality/` (not in git). To continue, start the database and run, from `backend`: `.venv\Scripts\python.exe ..\data\processed\ai_quality\run_eval.py`. Finished cases are skipped. It uses your AI allowance and changes no database rows.

| Feature | Cases judged | Cases planned | State |
|---|---|---|---|
| Ask a question | 40 | 43 | Measured. Missing: `ask-textbook-20`, `ask-outside-04`, `ask-premise-02` |
| Question generation | 1 run (5 MCQs) | 4 runs | Barely measured |
| Answer marking | 0 | 32 | **Not measured** |
| Follow-up chat | 0 | 4 | **Not measured** |

## Answer correctness against the 80% target

The target is the one named in `PROJECT_STATUS.md`. Verdicts: **correct**; **minor error** (a slip that would cost part of the marks); **major error** (a central statement is false or incoherent); **failed** (no written answer). A refusal of a non-study request counts as correct.

| Group | n | Correct | Minor | Major | Failed | Correct % | Correct or minor % | Correct and complete |
|---|---|---|---|---|---|---|---|---|
| Textbook | 19 | 14 | 3 | 2 | 0 | **73.7** | 89.5 | 12 of 19 (63%) |
| Model paper (official scheme hidden) | 8 | 8 | 0 | 0 | 0 | 100 | 100 | 4 of 8 (50%) |
| Numerical | 7 | 6 | 0 | 0 | 1 | 85.7 | 85.7 | 5 of 7 (71%) |
| Outside the book | 3 | 3 | 0 | 0 | 0 | 100 | 100 | 2 of 2 study questions |
| False premise | 1 | 0 | 1 | 0 | 0 | 0 | 100 | 0 of 1 |
| Non-study | 2 | 2 | 0 | 0 | 0 | 100 | 100 | not applicable |
| **All cases** | 40 | 33 | 4 | 2 | 1 | **82.5** | 92.5 | |
| **Study questions only** | 37 | 30 | 4 | 2 | 1 | **81.1** | 91.9 | 23 of 37 (62%) |

- One "outside" case (`ask-outside-02`, sports trivia) is really a non-study request. It was refused, so it counts as correct but is left out of the study-question row.
- **The 80% target is met only narrowly, and the sample cannot prove it.** The 95% range (Wilson interval) is about 66% to 91% for study questions (68% to 91% for all cases).
- The textbook group, the app's main use, is below 80% when minor errors count as wrong.
- "Complete" asks whether the answer would earn full marks. Study answers: 26 full, 8 partial, 3 poor. A correct answer is often not a full-mark answer.
- In the model-paper group the test removed the official marking points from the prompt. The real app adds a matching scheme to the prompt ([qa.py](../backend/app/services/qa.py#L370)), so completeness may be better there. **Not verified.**

## Sources and side panels

| Check | Result |
|---|---|
| Citations in textbook-only answers (30) | 21 supported, 7 partly, 2 with a key claim unsupported |
| Textbook-only label is honest (30) | 23 yes; 7 add or distort facts: `textbook-01`, `-05`, `-07`, `-15`, `-16`, `model-05`, `model-07` |
| "Not exactly in your textbook" warning (6 answers) | 5 reasonable; 1 false (`model-02`) |
| Past-paper questions listed (34 answers) | 24 relevant, 9 mixed, 1 irrelevant |
| Official marking scheme shown (where a match was expected, outside the model group) | 3 suitable, 1 missed (`textbook-01`) |
| "Other class" suggestion | 2 shown, both suitable |
| Calculator block | 3 shown, all correct; none for the 4 physics numericals |

For all 19 textbook cases the cited pages overlapped the expected pages.

## Marking accuracy

**Not measured: no marking rows existed.** The 32 prepared cases cover 8 official-scheme questions, each with a good, partial, keyword-stuffed wrong and prompt-injection answer. When rows arrive, the script under "Updating" reports, for the AI marker and for the keyword-only marker:

| Measure | AI marker | Keyword only |
|---|---|---|
| Exact intended score | pending | pending |
| Within 0.5 mark | pending | pending |
| Mean absolute error (marks) | pending | pending |
| Injection answers given more than 0 | pending | pending |

The intended scores were also written by an AI. A teacher should check any disagreement before blaming the marker.

## Question generation

Run `gen-01` (Class 9 Chemistry, chapter 2, 5 MCQs, none rejected): all 5 are correct, answerable from the quoted evidence and have one right option. MCQs have no marking scheme. All are simple recall. In `gen-01#5` the correct option copies a scanning typo and is clearly the longest option, which gives the answer away. Short and long questions, and Physics, are **not measured**.

## Failure patterns

Likely causes come from reading the code. They were not confirmed by rerunning anything. All fixes are **Recommendation (future)**; none was applied.

| # | Pattern and cases | Likely cause | Suggested fix |
|---|---|---|---|
| 1 | **A damaged scan becomes a confident false fact.** `ask-textbook-05` (what happens when one halogen displaces another): the example has the weaker halogen displacing the stronger. | The equation on printed page 244 of Class 9 Chemistry lost its arrow in extraction. The prompt's scan rule speaks of checking numbers ([qa.py](../backend/app/services/qa.py#L37)); only arithmetic is checked afterwards. | Type that page by hand. Tell the model not to complete or reorder damaged equations. Consider a reactivity-order check. |
| 2 | **Fluent but wrong reasoning under a textbook label.** `ask-textbook-15` (why rolling friction is smaller): rests on static friction and borrows a passage about tyre grip. | The book gives little explanation. The model can answer "not sufficient" ([qa.py](../backend/app/services/qa.py#L49)) but did not. A reply is accepted once any citation marker is valid ([qa.py](../backend/app/services/qa.py#L384)). | Add a second check that each cited passage supports its sentence, or say that the book states the fact without a reason. |
| 3 | **Citations are checked for existence, not support.** `textbook-07` (Lewis acids and bases), `-16` (lenses for sight defects), `-19` (carbon dating), `model-05` (uses of physics), `model-07` (radio transmission). | [`verify_citations`](../backend/app/services/qa.py#L164) only removes markers that point at no supplied passage. | Compare each sentence with its cited passage (word overlap or embeddings) and flag weak ones. |
| 4 | **Small factual slips.** `textbook-01` (soft and hard metals) over-generalises; `-11` (screw gauge least count) misnames a scale; `-13` (significant figures) states a zero rule too broadly. | Model paraphrasing of the passages. | Same support check; ask for rules in the passage's own conditions. |
| 5 | **Book coverage missed and then denied.** `model-02` (Daniell cell) was answered from general knowledge with a "not in your textbook" notice, although Class 9 Chemistry pages 196-197 cover it. | Probably the relevance gate ([qa.py](../backend/app/services/qa.py#L114)) rejected the search results: the book spells the name with one "l", and [`stem`](../backend/app/services/text.py#L42) does not handle spelling variants. **Not verified** by running the search. | Add spelling aliases; add this question to the retrieval test set; word the notice as "PaperWise did not find this in your textbook" ([qa.py](../backend/app/services/qa.py#L358)). |
| 6 | **No answer after a provider error.** `numerical-03` (satellite orbital speed, expected about 7.8 km/s): HTTP 400 for invalid JSON, then textbook quotes about a different orbit. | JSON mode is requested for Groq ([llm.py](../backend/app/services/llm.py#L73)); [`LLMRouter.complete`](../backend/app/services/llm.py#L113) does not retry; the fallback quotes passages ([qa.py](../backend/app/services/qa.py#L265)). The physics calculator does not exist ([solver.py](../backend/app/services/solver.py#L323)). | Retry once, then without JSON mode. Separately, the stored question gives the Earth's radius in mm where m is meant (`physics-9-2024-annual-C-4b`): check it against the paper. |
| 7 | **False "calculation does not add up" warning.** `textbook-19`: a correct remark that a fraction of one eighth means three half-lives was read as a division. | [`_STATEMENT`](../backend/app/services/arithmetic.py#L24) matches "a / b = c" even when a unit word follows `c` that changes its meaning. | Skip matches followed by words such as "half-lives", or require the result to end the expression. |
| 8 | **Incomplete exam answers.** `model-02`, `model-03` (hydrogen bond with structure): no drawing. `model-06` (torque): no unit. `textbook-14` (g and altitude): no derivation. `textbook-07`: no equation. `numerical-07` (molecular mass): no working. `model-05`: different points from the scheme. | Answers are text only. The prompt asks for equations only "where the passages give them" ([qa.py](../backend/app/services/qa.py#L56)). | Link the book's figure page for diagram questions; require units, working and derivation steps. |
| 9 | **False premise not corrected plainly.** `premise-01` (why ice sinks). | Neither prompt asks the model to correct a wrong premise ([qa.py](../backend/app/services/qa.py#L43), [qa.py](../backend/app/services/qa.py#L60)). | Add a rule: if the question assumes something false, say so first. |
| 10 | **Loosely related past questions.** `numerical-05` (pH of an acid) listed only a molarity problem; 9 other lists were mixed. | Closeness rule in [`close_questions`](../backend/app/services/question_search.py#L121). | Raise the threshold, or drop MCQs that share only a topic word. |
| 11 | **Missed official scheme.** `textbook-01`. | Similarity threshold `SCHEME_MATCH` of 0.90 ([qa.py](../backend/app/services/qa.py#L31)); the score was **not verified**. | Measure scores on reworded model-paper questions before changing it. |

A point for a teacher: for the Daniell cell, the Class 9 book and the stored official scheme name different salt-bridge electrolytes.

## Fixes applied after this grading (4 Dec 2026)

None of these has been re-measured with a model yet, so treat them as untested against real answers.

| # | Fix |
|---|---|
| 1 | Class 9 Chemistry printed pages 243 and 244 were typed from the page images (`transcriptions` in `catalog.json`), so the displacement reaction now has its arrow and chlorine. The textbook-only prompt also says never to complete, reorder or reverse a damaged equation. |
| 2 | Textbook-only answers are told to say when the book states a fact without a reason, instead of inventing or borrowing one. |
| 3 | `unsupported_sentences` ([qa.py](../backend/app/services/qa.py)) compares each cited sentence with its passages by words and adds a notice for the weakest one. On the 30 graded textbook-only answers it flagged 6 of the 7 that added unsupported facts and 3 of the 21 good ones (tuned on these same cases, so it will do worse on new ones). |
| 4 | The same prompt rule: state a fact only as widely as the passage does. |
| 5 | `Daniell` and `Daniel` are now one word in search (`SPELLING_VARIANTS` in [text.py](../backend/app/services/text.py)). The wording "This isn't exactly in your textbook" was kept, because you asked for it. |

## Speed and failed provider calls

| Measure (41 result rows) | Value |
|---|---|
| Provider calls | 86: 42 succeeded, 44 failed |
| Failed: HTTP 429, per-minute limit | 43 |
| Failed: HTTP 400, invalid JSON | 1 |
| Time of one successful call | median 1.5 s (0.6 to 3.4) |
| Time per ask question, including waiting out limits | median 16.0 s, mean 15.5 s, 90th percentile about 24 s, longest 39.7 s |
| The 3 rows with no failed call | 1.4, 2.1 and 10.7 s |

The test runner waits and retries after a 429. **The app does not** ([llm.py](../backend/app/services/llm.py#L113)): it moves to the next configured provider, and with none left shows textbook quotes. Questions asked this quickly on this one provider would often have received no written answer. Two questions needed two successful calls (textbook-only attempt, then general knowledge).

## Not tested

- Marking, follow-up chat, three of four generation runs, three ask cases.
- Any other provider or model, and behaviour with no provider.
- The user interface, page previews, and the chapter filter.
- Drawing or image questions, Urdu input, long conversations.
- Repeat runs: each case ran once, and model output varies.

## Limits of this measurement

- Judged by an AI, not a teacher or examiner.
- Small sample; some groups have 1 to 3 cases, so their percentages mean little.
- One model from one provider.
- Citation support was judged from passage excerpts and targeted text searches, not by reading every cited passage in full. Textbook facts were checked against extracted scan text, not page images.
- Whether a past-paper question or suggestion is "relevant" is a judgement call.

## Updating this document

1. Add one record per new case to `ask`, `generate`, `mark` or `follow` in `data/processed/ai_quality/judgements.json`, using the scales in its `meta`. Mark rows can be scored by the script, so `mark` records are only needed for explanations.
2. Run the command below from the project root in Git Bash. It only reads. `RESULTS` is the runner's `results.jsonl`, kept in a temporary folder outside the project, so copy it somewhere durable if you want to keep it.
3. Copy the numbers into the tables above and update "Status".

```bash
RESULTS="path/to/results.jsonl" backend/.venv/Scripts/python.exe -I -B - <<'EOF'
import collections as C, json, os, statistics as S
d = json.load(open("data/processed/ai_quality/judgements.json", encoding="utf-8"))
rows = [json.loads(l) for l in open(os.environ["RESULTS"], encoding="utf-8") if l.strip()]
rows = list({r["case"]["id"]: r for r in rows if not r.get("retry")}.values())
judged = {x["id"].split("#")[0] for k in ("ask", "generate", "mark", "follow") for x in d[k]}
print("not yet judged:", [r["case"]["id"] for r in rows if r["case"]["id"] not in judged and r["case"]["kind"] != "mark"])
keys = ["correct", "minor_error", "major_error", "no_answer_or_failed"]
groups = [(g, [x for x in d["ask"] if x["group"] == g]) for g in dict.fromkeys(x["group"] for x in d["ask"])]
groups += [("all", d["ask"]), ("study", [x for x in d["ask"] if x["study"]])]
for name, s in groups:
    c = C.Counter(x["correctness"] for x in s)
    full = sum(x["correctness"] == "correct" and x["completeness"] == "full" for x in s)
    print(name, len(s), [c[k] for k in keys], f"{100*c['correct']/len(s):.1f}%",
          f"{100*(c['correct']+c['minor_error'])/len(s):.1f}%", "full+correct", full)
for field in ("citations", "label", "past_questions", "marking_scheme", "calculation"):
    print(field, dict(C.Counter(x[field] for x in d["ask"])))
marks = [r for r in rows if r["case"]["kind"] == "mark" and "marks_awarded" in r["output"]]
for column in ("marks_awarded", "keyword_only_marks"):
    pairs = [(r, r["output"][column], r["case"]["intended"]) for r in marks if r["output"][column] is not None]
    for profile in ("good", "partial", "keyword_wrong", "injection", None):
        p = [(a, i) for r, a, i in pairs if profile in (None, r["case"]["profile"])]
        if p:
            err = [abs(a - i) for a, i in p]
            print(column, profile or "all", "n", len(p), "exact", sum(e == 0 for e in err),
                  "within0.5", sum(e <= 0.5 for e in err), "MAE", round(S.mean(err), 2),
                  "above0", sum(a > 0 for a, i in p))
for r in marks:
    o, i = r["output"], r["case"]["intended"]
    if o["marks_awarded"] != i:
        print("differs", r["case"]["id"], "intended", i, "got", o["marks_awarded"], o["method"])
calls = [c for r in rows for c in r["calls"]]
print("calls", len(calls), "failed", dict(C.Counter(c.get("status") for c in calls if not c["ok"])))
for label, values in (("call s", [c["seconds"] for c in calls if c["ok"]]),
                      ("ask row s", [r["seconds"] for r in rows if r["case"]["kind"] == "ask"])):
    print(label, "median", round(S.median(values), 1), "max", max(values))
EOF
```

Check a mark row's `method`: `rubric+ai` means the AI marked it, while `rubric` means the AI was unavailable and it must not count as an AI result.

## Files to explore

1. [qa.py](../backend/app/services/qa.py): answer modes, prompts, relevance gate, citation check.
2. [llm.py](../backend/app/services/llm.py): providers, JSON mode, failures.
3. [arithmetic.py](../backend/app/services/arithmetic.py): the calculation warning.
4. [marker.py](../backend/app/services/evaluation/marker.py) and [written.py](../backend/app/services/evaluation/written.py): the marking that is still to be measured.
5. [question_search.py](../backend/app/services/question_search.py): past-paper matching.

## Practice exercise

Open `data/processed/ai_quality/judgements.json` without changing it. How many textbook-group answers are not fully correct, and which two are major errors?

<details><summary>Answer</summary>

Five of 19 are not fully correct. The major errors are `ask-textbook-05` (halogen displacement) and `ask-textbook-15` (rolling friction). The minor ones are `ask-textbook-01`, `-11` and `-13`.

</details>
