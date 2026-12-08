"""Relational schema.

Source metadata (source_documents, past_papers, questions.original_*) is kept apart from
curriculum mappings (question_topic_mappings, question_relevance), so a new curriculum
version only adds rows.
"""
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

RELEVANCE_STATUSES = ("current", "modified", "moved", "out_of_syllabus", "needs_review")
PRACTICE_ELIGIBLE = ("current", "modified", "moved")
SOURCE_TYPES = ("past_paper", "model_paper", "textbook_exercise", "ai_generated")
QUESTION_TYPES = ("mcq", "short", "long")
REVIEW_STATUSES = ("unreviewed", "verified", "flagged", "rejected")


class Base(DeclarativeBase):
    pass


class SchoolClass(Base):
    __tablename__ = "classes"
    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[int] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(String(40))


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    is_active: Mapped[bool] = mapped_column(default=False)


class CurriculumVersion(Base):
    __tablename__ = "curriculum_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    effective_from_year: Mapped[int | None]
    effective_to_year: Mapped[int | None]
    is_default: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(Text, default="")


class SourceDocument(Base):
    __tablename__ = "source_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))
    class_level: Mapped[int | None]
    subject_code: Mapped[str | None] = mapped_column(String(30))
    year: Mapped[int | None]
    exam_type: Mapped[str | None] = mapped_column(String(30))
    edition: Mapped[str | None] = mapped_column(String(80))
    publisher: Mapped[str | None] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(String(400))  # relative to data/raw
    sha256: Mapped[str | None] = mapped_column(String(64))
    provenance: Mapped[str] = mapped_column(String(20))  # official | third_party | user_supplied
    license_note: Mapped[str] = mapped_column(Text, default="")
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Textbook(Base):
    __tablename__ = "textbooks"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"))
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    title: Mapped[str] = mapped_column(String(300))
    academic_year: Mapped[str | None] = mapped_column(String(20))
    noc_reference: Mapped[str | None] = mapped_column(String(200))
    page_offset: Mapped[int] = mapped_column(default=0)  # pdf_page - printed_page at the start of the book
    is_active: Mapped[bool] = mapped_column(default=True)
    source: Mapped[SourceDocument] = relationship()
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()


class CurriculumChapter(Base):
    __tablename__ = "curriculum_chapters"
    id: Mapped[int] = mapped_column(primary_key=True)
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    number: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    weight_marks: Mapped[int | None]
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()
    topics: Mapped[list["CurriculumTopic"]] = relationship(
        back_populates="chapter", order_by="CurriculumTopic.position", cascade="all, delete-orphan"
    )
    outcomes: Mapped[list["LearningOutcome"]] = relationship(
        order_by="LearningOutcome.position", cascade="all, delete-orphan"
    )
    __table_args__ = (UniqueConstraint("curriculum_version_id", "class_id", "subject_id", "number"),)


class CurriculumTopic(Base):
    __tablename__ = "curriculum_topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("curriculum_chapters.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    position: Mapped[int]
    chapter: Mapped[CurriculumChapter] = relationship(back_populates="topics")
    __table_args__ = (UniqueConstraint("chapter_id", "code"),)


class LearningOutcome(Base):
    __tablename__ = "learning_outcomes"
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("curriculum_chapters.id", ondelete="CASCADE"))
    # The 2006 document lists outcomes per chapter, so the topic link is optional.
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_topics.id", ondelete="SET NULL"))
    code: Mapped[str] = mapped_column(String(30))  # assigned by PaperWise; the source has no codes
    category: Mapped[str] = mapped_column(String(60))
    text: Mapped[str] = mapped_column(Text)
    cognitive_level: Mapped[str | None] = mapped_column(String(40))
    position: Mapped[int]
    __table_args__ = (UniqueConstraint("chapter_id", "code"),)


class TextbookChapter(Base):
    __tablename__ = "textbook_chapters"
    id: Mapped[int] = mapped_column(primary_key=True)
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    number: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    start_page: Mapped[int]
    end_page: Mapped[int]
    __table_args__ = (UniqueConstraint("textbook_id", "number"),)


class TextbookSection(Base):
    __tablename__ = "textbook_sections"
    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("textbook_chapters.id", ondelete="CASCADE"))
    number: Mapped[str | None] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    start_page: Mapped[int]
    position: Mapped[int]


class TextbookPage(Base):
    __tablename__ = "textbook_pages"
    id: Mapped[int] = mapped_column(primary_key=True)
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    pdf_page: Mapped[int]
    printed_page: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    extraction: Mapped[str] = mapped_column(String(30))  # text_layer | rapidocr | ...
    confidence: Mapped[float | None]
    __table_args__ = (UniqueConstraint("textbook_id", "pdf_page"),)


class TextbookChunk(Base):
    __tablename__ = "textbook_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    textbook_id: Mapped[int] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    chapter_id: Mapped[int] = mapped_column(ForeignKey("textbook_chapters.id", ondelete="CASCADE"))
    section_id: Mapped[int | None] = mapped_column(ForeignKey("textbook_sections.id", ondelete="CASCADE"))
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(20), default="body")  # body | exercise | summary
    text: Mapped[str] = mapped_column(Text)
    page_start: Mapped[int]  # printed page numbers
    page_end: Mapped[int]
    textbook: Mapped[Textbook] = relationship()
    chapter: Mapped[TextbookChapter] = relationship()
    section: Mapped[TextbookSection | None] = relationship()
    __table_args__ = (Index("ix_chunk_book_chapter", "textbook_id", "chapter_id"),)


class PastPaper(Base):
    __tablename__ = "past_papers"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"))
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    board: Mapped[str] = mapped_column(String(60), default="BISE Peshawar")
    year: Mapped[int]
    exam_type: Mapped[str] = mapped_column(String(30))  # annual | supplementary | model | unspecified
    # Tells apart two papers of one year and exam type (for example fresh and reappear); part of the key.
    session: Mapped[str | None] = mapped_column(String(40))
    paper_code: Mapped[str | None] = mapped_column(String(60))
    note: Mapped[str] = mapped_column(Text, default="")
    document_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    source: Mapped[SourceDocument] = relationship()
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(160), unique=True)
    source_type: Mapped[str] = mapped_column(String(30))
    past_paper_id: Mapped[int | None] = mapped_column(ForeignKey("past_papers.id", ondelete="CASCADE"))
    textbook_id: Mapped[int | None] = mapped_column(ForeignKey("textbooks.id", ondelete="CASCADE"))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    question_type: Mapped[str] = mapped_column(String(10))
    section_label: Mapped[str | None] = mapped_column(String(10))
    question_number: Mapped[str | None] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str] | None] = mapped_column(JSON)
    marks: Mapped[int | None]
    answer_key: Mapped[str | None] = mapped_column(String(1))
    # Other options that are also correct, for a question whose wording allows more than one.
    also_accepted: Mapped[str | None] = mapped_column(String(3))
    # official_marking_scheme | textbook_answer_key | unofficial_ai | unofficial_web | teacher_review
    # | ai_generated | none
    answer_source: Mapped[str] = mapped_column(String(40), default="none")
    answer_note: Mapped[str] = mapped_column(Text, default="")
    original_chapter: Mapped[int | None]  # chapter number under the source curriculum
    original_topic: Mapped[str | None] = mapped_column(String(300))
    source_page: Mapped[int | None]
    numeric_spec: Mapped[list | None] = mapped_column(JSON)
    self_mark: Mapped[bool] = mapped_column(default=False)
    review_status: Mapped[str] = mapped_column(String(20), default="unreviewed")
    evidence: Mapped[dict | None] = mapped_column(JSON)  # grounding for generated questions
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    paper: Mapped[PastPaper | None] = relationship()
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()
    marking_scheme: Mapped["MarkingScheme | None"] = relationship(cascade="all, delete-orphan", uselist=False)
    topic_mappings: Mapped[list["QuestionTopicMapping"]] = relationship(cascade="all, delete-orphan")
    relevance: Mapped[list["QuestionRelevance"]] = relationship(cascade="all, delete-orphan")
    __table_args__ = (Index("ix_question_filter", "class_id", "subject_id", "source_type"),)


class MarkingScheme(Base):
    __tablename__ = "marking_schemes"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), unique=True)
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id"))
    origin: Mapped[str] = mapped_column(String(30))  # official | ai_generated
    points: Mapped[list[dict]] = mapped_column(JSON)  # [{marks, label, expected}]
    note: Mapped[str] = mapped_column(Text, default="")


class QuestionTopicMapping(Base):
    __tablename__ = "question_topic_mappings"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    chapter_id: Mapped[int] = mapped_column(ForeignKey("curriculum_chapters.id", ondelete="CASCADE"))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("curriculum_topics.id", ondelete="SET NULL"))
    method: Mapped[str] = mapped_column(String(30))  # manual | ai_transcription | embedding | generated
    confidence: Mapped[float | None]
    review_status: Mapped[str] = mapped_column(String(20), default="unreviewed")
    chapter: Mapped[CurriculumChapter] = relationship()
    topic: Mapped[CurriculumTopic | None] = relationship()
    __table_args__ = (UniqueConstraint("question_id", "curriculum_version_id"),)


class QuestionRelevance(Base):
    __tablename__ = "question_relevance"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    status: Mapped[str] = mapped_column(String(20))
    method: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    reviewed: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (UniqueConstraint("question_id", "curriculum_version_id"),)


class MockExamTemplate(Base):
    __tablename__ = "mock_exam_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    curriculum_version_id: Mapped[int] = mapped_column(ForeignKey("curriculum_versions.id"))
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id"))
    duration_minutes: Mapped[int]
    total_marks: Mapped[int]
    verified: Mapped[bool] = mapped_column(default=False)
    verification_note: Mapped[str] = mapped_column(Text, default="")
    structure: Mapped[dict] = mapped_column(JSON)
    school_class: Mapped[SchoolClass] = relationship()
    subject: Mapped[Subject] = relationship()


class MockExam(Base):
    """A generated paper. Holds no student data; answers and results stay in the browser."""

    __tablename__ = "mock_exams"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("mock_exam_templates.id", ondelete="CASCADE"))
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    template: Mapped[MockExamTemplate] = relationship()
    items: Mapped[list["MockExamQuestion"]] = relationship(
        cascade="all, delete-orphan", order_by="MockExamQuestion.position"
    )


class MockExamQuestion(Base):
    __tablename__ = "mock_exam_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    mock_exam_id: Mapped[str] = mapped_column(ForeignKey("mock_exams.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    section: Mapped[str] = mapped_column(String(4))
    group_number: Mapped[int]  # question number within the section
    part: Mapped[str | None] = mapped_column(String(4))
    marks: Mapped[int]
    position: Mapped[int]
    question: Mapped[Question] = relationship()
