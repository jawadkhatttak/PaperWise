"""Request bodies. Limits protect the local server from accidental huge inputs."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ClassLevel = Literal[9, 10]
Subject = str
QuestionType = Literal["mcq", "short", "long"]
SourceType = Literal["past_paper", "model_paper", "textbook_exercise", "ai_generated"]


class Scoped(BaseModel):
    class_level: ClassLevel
    subject: Subject = Field("chemistry", pattern=r"^[a-z_]{2,30}$")


class QARequest(Scoped):
    question: str = Field(min_length=3, max_length=2000)
    chapter: int | None = Field(None, ge=1, le=99)
    marks: Literal[1, 2, 3, 4, 7] | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=6000)


class FollowUpRequest(Scoped):
    messages: list[ChatMessage] = Field(min_length=2, max_length=40)

    @field_validator("messages")
    @classmethod
    def ends_with_the_student(cls, messages: list[ChatMessage]) -> list[ChatMessage]:
        last = messages[-1]
        if last.role != "user" or not last.content.strip() or len(last.content) > 2000:
            raise ValueError("The last message must be the student's, up to 2000 characters.")
        return messages


class PracticeRequest(Scoped):
    mode: Literal["chapter", "topic", "past_paper", "weak", "random"]
    count: int = Field(10, ge=1, le=50)
    chapters: list[int] = Field(default_factory=list, max_length=40)
    topics: list[int] = Field(default_factory=list, max_length=100)
    years: list[int] = Field(default_factory=list, max_length=30)
    types: list[QuestionType] = Field(default_factory=list)
    sources: list[SourceType] = Field(default_factory=list)
    exclude_ids: list[int] = Field(default_factory=list, max_length=2000)
    include_unchecked: bool = False


class GenerateRequest(Scoped):
    chapter: int = Field(ge=1, le=99)
    topic_id: int | None = None
    type: QuestionType = "mcq"
    count: int = Field(5, ge=1, le=10)


class EvaluateRequest(BaseModel):
    question_id: int
    answer: str = Field(max_length=8000)
    use_ai: bool = True


class MockCreateRequest(BaseModel):
    template_key: str = Field(max_length=80)
    include_unchecked: bool = False


class MockSubmitRequest(BaseModel):
    answers: dict[int, str] = Field(default_factory=dict, max_length=200)
    use_ai: bool = False


class SolveRequest(BaseModel):
    text: str | None = Field(None, max_length=1000)
    formula_id: str | None = Field(None, max_length=60)
    inputs: dict[str, dict | str] = Field(default_factory=dict, max_length=10)
