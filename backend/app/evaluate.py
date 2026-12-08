"""Measure quality on the evaluation sets in data/curated/eval.

    python -m app.cli evaluate [--llm]

Everything reported here is measured; anything that cannot be measured says so.
"""
import json
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models as m
from app.db.session import session_scope
from app.services.evaluation.written import deterministic_mark
from app.services.library import Library, get_library
from app.services.llm import LLMRouter, get_router
from app.services.qa import AnswerService, relevant
from app.services.question_search import relation
from app.services.retrieval import HybridIndex, cross_encoder_reranker
from app.services.solver import solve_text

TARGETS = {"retrieval_top3": 0.85, "answer_correctness": 0.80, "numerical": 0.90}
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _load(name: str) -> list[dict]:
    path = get_settings().curated_dir / "eval" / f"{name}.json"
    if not path.exists():
        raise SystemExit(
            f"{path} is missing. The evaluation sets quote examination questions, so they are not part of the "
            "repository; add your own in data/curated/eval to measure quality."
        )
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def _where(level: int, subject: str):
    return lambda meta: meta["class"] == level and meta["subject"] == subject and meta["kind"] != "exercise"


def retrieval_scores(session: Session, index: HybridIndex, cases: list[dict], mode: str = "hybrid") -> dict:
    """A hit means a retrieved passage covers one of the pages known to answer the question."""
    spans = {
        c.id: (c.page_start, c.page_end)
        for c in session.scalars(select(m.TextbookChunk))
    }
    top1 = top3 = 0
    reciprocal = 0.0
    misses = []
    for case in cases:
        hits = index.search(case["question"], k=10, where=_where(case["class"], case.get("subject", "chemistry")),
                            mode=mode)
        rank = next(
            (i for i, h in enumerate(hits, 1) if any(spans[h.id][0] <= p <= spans[h.id][1] for p in case["pages"])), None
        )
        top1 += rank == 1
        top3 += bool(rank and rank <= 3)
        reciprocal += 1 / rank if rank else 0
        if not rank or rank > 3:
            misses.append({"question": case["question"], "expected_pages": case["pages"], "rank": rank,
                           "got": [list(spans[h.id]) for h in hits[:3]]})
    n = len(cases)
    return {"cases": n, "top1": round(top1 / n, 3), "top3": round(top3 / n, 3), "mrr": round(reciprocal / n, 3), "misses": misses}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def citation_accuracy(session: Session, service: AnswerService, cases: list[dict]) -> dict:
    """Check that every citation's excerpt really is on the pages it names."""
    from app.ingestion.cleaning import clean_page, join_lines

    checked = correct = 0
    pages: dict[tuple[int, int], str] = {}
    for case in cases:
        response = service.answer(session, case["question"], case["class"], case.get("subject", "chemistry"))
        for citation in response.citations:
            parts = []
            for number in range(citation["page_start"], citation["page_end"] + 1):
                key = (citation["textbook_id"], number)
                if key not in pages:
                    row = session.scalar(select(m.TextbookPage).where(
                        m.TextbookPage.textbook_id == key[0], m.TextbookPage.printed_page == number))
                    pages[key] = join_lines(clean_page(row.text)) if row else ""
                parts.append(pages[key])
            haystack = " ".join(_words(" ".join(parts)))
            excerpt = _words(citation["excerpt"])
            # Compare runs of eight words, ignoring headings that ingestion rewrote.
            runs = [" ".join(excerpt[i : i + 8]) for i in range(0, max(len(excerpt) - 7, 1), 8)]
            checked += 1
            correct += sum(run in haystack for run in runs) / len(runs) >= 0.8
    return {"citations_checked": checked, "excerpt_found_on_cited_pages": round(correct / checked, 3) if checked else None}


def coverage_detection(session: Session, service: AnswerService, in_scope: list[dict], out_of_scope: list[dict]) -> dict:
    def covered(case):
        return relevant(service.retrieve(session, case["question"], case["class"], case.get("subject", "chemistry"), None))

    wrong_in = [c["question"] for c in in_scope if not covered(c)]
    wrong_out = [c["question"] for c in out_of_scope if covered(c)]
    return {
        "textbook_questions_accepted": round(1 - len(wrong_in) / len(in_scope), 3),
        "off_syllabus_questions_declined": round(1 - len(wrong_out) / len(out_of_scope), 3),
        "wrongly_declined": wrong_in, "wrongly_accepted": wrong_out,
    }


def numerical_accuracy(cases: list[dict]) -> dict:
    correct, failures = 0, []
    for case in cases:
        answers = {a.label: a.value for s in solve_text(case["question"]) for a in s.answers}
        good = all(
            label in answers and abs(answers[label] - value) <= max(abs(value) * 0.01, 0.005)
            for label, value in case["answers"].items()
        )
        correct += good
        if not good:
            failures.append({"question": case["question"], "got": answers})
    return {"cases": len(cases), "correct": round(correct / len(cases), 3), "failures": failures}


def matching_accuracy(library: Library, cases: list[dict]) -> dict:
    correct, failures = 0, []
    for case in cases:
        vectors = library.embedder.encode([case["a"], case["b"]])
        got = relation(case["a"], case["b"], float(vectors[0] @ vectors[1])) or "different"
        correct += got == case["label"]
        if got != case["label"]:
            failures.append({**case, "got": got, "similarity": round(float(vectors[0] @ vectors[1]), 3)})
    return {"pairs": len(cases), "correct": round(correct / len(cases), 3), "failures": failures}


def _model_written(session: Session) -> list[m.Question]:
    return [
        q for q in session.scalars(select(m.Question).where(m.Question.source_type == "model_paper",
                                                            m.Question.question_type != "mcq").order_by(m.Question.id))
        if q.marking_scheme and not q.self_mark
    ]


def marker_sanity(session: Session, library: Library) -> dict:
    """The keyword marker should score the scheme's own wording high and unrelated text low."""
    questions = _model_written(session)
    own, other = [], []
    for i, question in enumerate(questions):
        points = question.marking_scheme.points
        total = sum(p["marks"] for p in points)
        reference = " ".join(p["expected"] for p in points)
        unrelated = " ".join(p["expected"] for p in questions[(i + 7) % len(questions)].marking_scheme.points)
        own.append(sum(r.awarded for r in deterministic_mark(reference, points, library.embedder)) / total)
        other.append(sum(r.awarded for r in deterministic_mark(unrelated, points, library.embedder)) / total)
    return {"questions": len(questions), "model_answer_score": round(sum(own) / len(own), 3),
            "unrelated_answer_score": round(sum(other) / len(other), 3)}


def answer_proxy(session: Session, library: Library, router: LLMRouter) -> dict:
    """Generate answers to model-paper questions without showing the scheme, then mark against it."""
    service = AnswerService(library, router)
    service._scheme = lambda *args: None  # the marking scheme must not leak into the prompt
    scores, rows = [], []
    for question in _model_written(session):
        if question.numeric_spec:
            continue
        response = service.answer(session, question.text, question.school_class.level, question.subject.code,
                                  marks=question.marks)
        if response.status != "answered" or response.mode == "textbook_extract":
            rows.append({"question": question.text, "result": response.status})
            if response.status == "insufficient":
                scores.append(0.0)
            continue
        plain = re.sub(r"\[S\d+\]", "", response.answer)
        points = question.marking_scheme.points
        score = sum(r.awarded for r in deterministic_mark(plain, points, library.embedder)) / sum(p["marks"] for p in points)
        scores.append(score)
        rows.append({"question": question.text, "score": round(score, 2), "answer": response.answer})
    if not scores:
        return {"measured": False, "reason": "The AI provider did not return answers.", "rows": rows}
    return {"measured": True, "questions": len(scores), "mean_marking_point_score": round(sum(scores) / len(scores), 3),
            "note": "An automatic proxy using keyword marking. A teacher must read the answers to confirm correctness.",
            "rows": rows}


def run(use_llm: bool = False) -> dict:
    library, router = get_library(), get_router()
    report: dict = {"date": datetime.now().isoformat(timespec="seconds"), "targets": TARGETS}
    with session_scope() as session:
        index = library.chunks(session)
        if not len(index):
            raise SystemExit("No textbook is imported, so retrieval cannot be evaluated.")
        cases = _load("retrieval")
        report["retrieval"] = {mode: retrieval_scores(session, index, cases, mode) for mode in ("hybrid", "dense", "keyword")}
        index.reranker = cross_encoder_reranker(RERANKER)
        report["retrieval"]["hybrid_with_reranker"] = retrieval_scores(session, index, cases)
        index.reranker = None
        service = AnswerService(library, LLMRouter([]))
        report["citations"] = citation_accuracy(session, service, cases)
        report["coverage"] = coverage_detection(session, service, cases, _load("out_of_scope"))
        report["numerical"] = numerical_accuracy(_load("numerical"))
        report["matching"] = matching_accuracy(library, _load("matching"))
        report["marker"] = marker_sanity(session, library)
        if use_llm and router.configured:
            report["answers"] = answer_proxy(session, library, router)
        else:
            report["answers"] = {"measured": False, "reason": "Run with --llm and a configured AI provider."}
    path = get_settings().processed_dir / "evaluation_report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _print(report)
    print(f"\nFull report: {path}")
    return report


def _print(report: dict) -> None:
    print("\nRetrieval (relevant textbook page in the top results)")
    for mode, s in report["retrieval"].items():
        print(f"  {mode:22} top1={s['top1']:.1%}  top3={s['top3']:.1%}  MRR={s['mrr']}  (n={s['cases']})")
    top3 = report["retrieval"]["hybrid"]["top3"]
    print(f"  target top3 >= {TARGETS['retrieval_top3']:.0%}: {'met' if top3 >= TARGETS['retrieval_top3'] else 'NOT met'}")
    for name in ("citations", "coverage", "numerical", "matching", "marker", "answers"):
        print(f"\n{name}: " + json.dumps({k: v for k, v in report[name].items() if k not in ('rows', 'misses', 'failures')}, ensure_ascii=False))
