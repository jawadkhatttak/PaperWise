"""Local management commands.  python -m app.cli --help"""
import argparse
import sys

from sqlalchemy import func, select

from app.core.config import BACKEND_DIR, get_settings
from app.core.logging import configure_logging
from app.db import models as m
from app.db.session import session_scope


def cmd_setup(_: argparse.Namespace) -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    print("Database schema is up to date.")


def cmd_import_catalog(_: argparse.Namespace) -> None:
    from app.ingestion.catalog import import_catalog, import_extra_documents

    with session_scope() as session:
        import_catalog(session)
        import_extra_documents(session)
    print("Imported classes, subjects, curricula and learning outcomes.")


def cmd_import_textbooks(args: argparse.Namespace) -> None:
    from app.ingestion.catalog import load_catalog
    from app.ingestion.exercises import import_exercises
    from app.ingestion.reviews import apply_reviews
    from app.ingestion.textbooks import import_textbook

    from app.ingestion.textbooks import validate_textbook_set

    validate_textbook_set(load_catalog()["textbooks"])
    books = [b for b in load_catalog()["textbooks"] if args.key in (None, b["key"])]
    if not books:
        raise SystemExit(f"No textbook with key '{args.key}' in data/curated/catalog.json.")
    for book in books:
        if not (get_settings().raw_dir / book["file"]).exists():
            print(f"Skipped {book['key']}: {book['file']} is not in data/raw.")
            continue
        with session_scope() as session:
            textbook = import_textbook(session, book, workers=args.workers)
            exercises = import_exercises(session, textbook, book)
            apply_reviews(session)
            chunks = session.scalar(select(func.count()).select_from(m.TextbookChunk).where(m.TextbookChunk.textbook_id == textbook.id))
        print(f"Imported {book['key']}: {chunks} passages, {exercises} exercise questions.")


def cmd_import_papers(_: argparse.Namespace) -> None:
    from app.ingestion.papers import import_all_papers

    with session_scope() as session:
        print(f"Imported {import_all_papers(session)} questions.")


def cmd_extract_paper(args: argparse.Namespace) -> None:
    from pathlib import Path

    from app.ingestion.paper_extractor import extract_paper
    from app.services.library import get_library

    with session_scope() as session:
        library = get_library()

        def suggest(text: str) -> int:
            """Chapter of the closest textbook passage (a suggestion to be checked)."""
            chunks = library.chunks(session)
            hits = chunks.search(text, k=1, where=lambda meta: meta["class"] == args.class_level
                                 and meta["subject"] == args.subject and meta["kind"] != "exercise")
            if not hits:
                return 0
            return session.get(m.TextbookChunk, hits[0].id).chapter.number

        try:
            output, parsed = extract_paper([Path(f) for f in args.files], args.class_level, args.subject, args.year,
                                           args.exam_type, args.source_url, suggest)
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
    print(f"Read {len(parsed['mcq'])} multiple choice, {len(parsed['short'])} short and {len(parsed['long'])} long parts.")
    print(f"Draft written to {output}")
    print("Check it against the original, then move it to data/curated/papers/ and run: import-papers, index, map")


def cmd_import_templates(_: argparse.Namespace) -> None:
    from app.ingestion.catalog import import_templates

    with session_scope() as session:
        print(f"Imported {import_templates(session)} mock exam patterns.")


def cmd_index(_: argparse.Namespace) -> None:
    from app.services.library import get_library

    with session_scope() as session:
        library = get_library()
        library.refresh()
        print(f"Indexed {len(library.chunks(session))} textbook passages and {len(library.questions(session))} questions.")


def cmd_map(_: argparse.Namespace) -> None:
    from app.ingestion.mapping import map_questions
    from app.services.library import get_library
    from app.services.question_views import current_curriculum

    with session_scope() as session:
        print("Curriculum relevance:", map_questions(session, get_library(), current_curriculum(session)))


def cmd_ingest(args: argparse.Namespace) -> None:
    for step in (cmd_setup, cmd_import_catalog, cmd_import_textbooks, cmd_import_papers, cmd_import_templates,
                 cmd_index, cmd_map):
        step(args)


def cmd_status(_: argparse.Namespace) -> None:
    with session_scope() as session:
        for label, model in (("Textbooks", m.Textbook), ("Passages", m.TextbookChunk), ("Papers", m.PastPaper),
                             ("Questions", m.Question), ("Marking schemes", m.MarkingScheme),
                             ("Learning outcomes", m.LearningOutcome), ("Mock patterns", m.MockExamTemplate)):
            print(f"{label:18} {session.scalar(select(func.count()).select_from(model))}")
        for title, column, model in (("Questions by source", m.Question.source_type, m.Question),
                                     ("Review status", m.Question.review_status, m.Question),
                                     ("Relevance", m.QuestionRelevance.status, m.QuestionRelevance)):
            rows = session.execute(select(column, func.count()).select_from(model).group_by(column)).all()
            print(f"{title}: " + ", ".join(f"{k}={v}" for k, v in rows))
    from app.services.llm import get_router

    providers = get_router().describe()
    print("AI providers:", ", ".join(f"{p['provider']} ({p['model']})" for p in providers) or "none configured")


def cmd_review(args: argparse.Namespace) -> None:
    """Human review of transcriptions, answers and curriculum mappings."""
    from app.ingestion.reviews import apply_reviews, record_decision
    from app.services.question_views import current_curriculum

    with session_scope() as session:
        curriculum = current_curriculum(session)
        if args.action == "apply":
            counts = apply_reviews(session)
            print("Teacher decisions applied:", ", ".join(f"{k}={v}" for k, v in counts.items()))
            print("Now run: index, then map")
            return
        if args.action == "list":
            query = (
                select(m.Question, m.QuestionRelevance)
                .outerjoin(m.QuestionRelevance, (m.QuestionRelevance.question_id == m.Question.id)
                           & (m.QuestionRelevance.curriculum_version_id == curriculum.id))
                .where((m.Question.review_status == args.status) | (m.QuestionRelevance.status == "needs_review"))
                .order_by(m.Question.id).limit(args.limit)
            )
            for question, relevance in session.execute(query):
                print(f"[{question.id}] {question.key}  review={question.review_status} relevance={relevance.status if relevance else '-'}")
                print(f"     {question.text}")
                if question.options:
                    print("     " + " | ".join(f"{k}. {o}" for k, o in zip("ABCD", question.options)))
                    print(f"     answer={question.answer_key} ({question.answer_source})")
                for note in (question.answer_note, relevance.note if relevance and relevance.status != "current" else ""):
                    if note:
                        print(f"     note: {note}")
            return
        question = session.get(m.Question, args.id) if args.id else None
        if question is None:
            raise SystemExit("Give a valid question id (see 'review list').")
        if args.action == "show":
            paper = question.paper
            print(question.key, "|", question.text)
            if paper:
                for document in session.scalars(select(m.SourceDocument).where(m.SourceDocument.id.in_(paper.document_ids))):
                    print("  original:", get_settings().raw_dir / document.file_path, document.source_url or "")
            return
        if args.action in ("approve", "reject"):
            question.review_status = "verified" if args.action == "approve" else "rejected"
        if args.answer:
            if question.question_type != "mcq":
                raise SystemExit("Only multiple choice questions have an answer letter.")
            question.answer_key, question.answer_note = args.answer, "Corrected by a human reviewer."
            question.also_accepted = None
            if args.action != "reject":
                question.review_status = "verified"
        relevance = args.relevance or ("current" if args.action == "approve" else None)
        if relevance:
            row = session.scalar(select(m.QuestionRelevance).where(
                m.QuestionRelevance.question_id == question.id,
                m.QuestionRelevance.curriculum_version_id == curriculum.id))
            if row is None:
                row = m.QuestionRelevance(question_id=question.id, curriculum_version_id=curriculum.id)
                session.add(row)
            row.status, row.method, row.reviewed, row.note = relevance, "manual", True, args.note or "Reviewed by a person."
        # The database is rebuilt from files, so the decision is also written to reviews.json.
        decision = "reject" if args.action == "reject" else "approve" if (args.action == "approve" or args.answer) else None
        note = args.note or ("Corrected by a human reviewer." if args.answer else question.answer_note or "")
        record_decision(get_settings().curated_dir / "reviews.json", question,
                        {"decision": decision, "answer": args.answer, "note": note, "relevance": relevance})
        print(f"Updated question {question.id} and saved the decision to data/curated/reviews.json.")
        print("The running server picks up the change within a few seconds; no restart is needed.")


def cmd_evaluate(args: argparse.Namespace) -> None:
    from app.evaluate import run

    run(use_llm=args.llm)


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.api_host, port=args.port or settings.api_port, reload=args.reload)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="paperwise", description="PaperWise management commands")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, help_text):
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(function=function, key=None, workers=3)
        return sub

    add("setup", cmd_setup, "create or upgrade the database tables")
    add("import-catalog", cmd_import_catalog, "import subjects, curriculum topics and SLOs")
    textbooks = add("import-textbooks", cmd_import_textbooks, "extract/OCR textbooks listed in catalog.json")
    textbooks.add_argument("--key", help="only this textbook")
    textbooks.add_argument("--workers", type=int, default=3, help="parallel OCR processes")
    add("import-papers", cmd_import_papers, "import data/curated/papers/*.json")
    add("import-templates", cmd_import_templates, "import mock exam patterns")
    extract = add("extract-paper", cmd_extract_paper, "read a new past paper (PDF or photos) into a draft for checking")
    extract.add_argument("files", nargs="+")
    extract.add_argument("--class", dest="class_level", type=int, required=True, choices=[9, 10])
    extract.add_argument("--subject", default="chemistry")
    extract.add_argument("--year", type=int, required=True)
    extract.add_argument("--exam-type", default="annual", choices=["annual", "supplementary", "unspecified"])
    extract.add_argument("--source-url", default="")
    add("index", cmd_index, "build the search indexes")
    add("map", cmd_map, "suggest topic mappings and curriculum relevance")
    add("ingest", cmd_ingest, "run all of the above in order")
    add("status", cmd_status, "show what has been imported")
    review = add("review", cmd_review, "check transcriptions and mappings")
    review.add_argument("action", choices=["list", "show", "approve", "reject", "set", "apply"])
    review.add_argument("id", nargs="?", type=int)
    review.add_argument("--status", default="flagged", choices=m.REVIEW_STATUSES)
    review.add_argument("--relevance", choices=m.RELEVANCE_STATUSES)
    review.add_argument("--answer", choices=list("ABCD"))
    review.add_argument("--note")
    review.add_argument("--limit", type=int, default=50)
    evaluate = add("evaluate", cmd_evaluate, "measure retrieval, citation and numerical accuracy")
    evaluate.add_argument("--llm", action="store_true", help="also measure answers using the configured AI provider")
    serve = add("serve", cmd_serve, "start the API and web interface")
    serve.add_argument("--port", type=int)
    serve.add_argument("--reload", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    configure_logging(get_settings().log_level)
    args.function(args)


if __name__ == "__main__":
    main()
