"""Single source of truth for all data shapes. Do not duplicate these elsewhere."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ContentType = Literal["worksheet", "quiz", "game", "story"]
Language = Literal["nb", "nn", "en"]
Channel = Literal["whatsapp", "webchat", "messenger", "sms", "email"]
Direction = Literal["E", "W", "S", "N", "SE", "SW", "NE", "NW"]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Request spec (output of parsing, input of generation) ----------

class RequestSpec(_Base):
    type: ContentType
    grade: int = Field(ge=1, le=7)
    subject: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    language: Language = "nb"
    items: int = Field(default=10, ge=1, le=30)
    with_answer_key: bool = True
    theme: str | None = None
    flags: list[str] = Field(default_factory=list)  # e.g. "character_substituted"


# ---------- Parsing a parent's message ----------

class ClarifyQuestion(_Base):
    """One short question to send back when a required field is missing."""

    text: str = Field(min_length=1)
    missing_field: Literal["grade", "topic"]


class ParsedRequest(_Base):
    """What the LLM extracts from a parent's message; every field may be missing."""

    type: ContentType | None = None
    grade: int | None = None
    subject: str | None = None
    topic: str | None = None
    language: Language | None = None
    items: int | None = None
    with_answer_key: bool | None = None
    theme: str | None = None
    flags: list[str] = Field(default_factory=list)
    missing_field: Literal["grade", "topic"] | None = None
    clarify_question: str | None = None


# ---------- Generated content ----------

class Worksheet(_Base):
    title: str = Field(min_length=1)
    instructions: str = ""
    items: list[str] = Field(min_length=1)
    answer_key: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _key_matches_items(self) -> Worksheet:
        if self.answer_key and len(self.answer_key) != len(self.items):
            raise ValueError("answer_key must have the same length as items")
        return self


class QuizQuestion(_Base):
    question: str = Field(min_length=1)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_index: int = Field(ge=0)

    @model_validator(mode="after")
    def _index_in_range(self) -> QuizQuestion:
        if self.correct_index >= len(self.options):
            raise ValueError("correct_index is out of range for options")
        return self


class Quiz(_Base):
    title: str = Field(min_length=1)
    instructions: str = ""
    questions: list[QuizQuestion] = Field(min_length=1)


class Story(_Base):
    title: str = Field(min_length=1)
    paragraphs: list[str] = Field(min_length=1)
    questions: list[str] = Field(default_factory=list)


class WordPlacement(_Base):
    word: str = Field(min_length=1)
    row: int = Field(ge=0)
    col: int = Field(ge=0)
    direction: Direction


class WordSearch(_Base):
    title: str = Field(min_length=1)
    words: list[str] = Field(min_length=1)
    grid: list[list[str]] = Field(min_length=1)
    solution: list[WordPlacement] = Field(default_factory=list)

    @model_validator(mode="after")
    def _grid_is_rectangular(self) -> WordSearch:
        width = len(self.grid[0])
        if width == 0 or any(len(row) != width for row in self.grid):
            raise ValueError("grid must be rectangular and non-empty")
        if any(len(cell) != 1 for row in self.grid for cell in row):
            raise ValueError("every grid cell must be exactly one character")
        return self


class WordList(_Base):
    """Words chosen by the LLM for a word search; the grid itself is built in code."""

    title: str = Field(min_length=1)
    words: list[str] = Field(min_length=3, max_length=30)


Content = Worksheet | Quiz | Story | WordSearch


# ---------- Validation ----------

class ValidationResult(_Base):
    ok: bool
    issues: list[str] = Field(default_factory=list)


class LLMReview(_Base):
    """Issues found by the optional LLM review; an empty list means no problems."""

    issues: list[str] = Field(default_factory=list)


# ---------- Channel-agnostic messages ----------

class Attachment(_Base):
    filename: str = Field(min_length=1)
    content_type: str = "application/pdf"
    path: str | None = None  # local or storage path
    url: str | None = None  # signed link, if any


class InboundMessage(_Base):
    user_id: str = Field(min_length=1)  # pseudonymous id, never a child's name
    channel: Channel
    text: str
    locale: str = "nb-NO"
    attachments: list[Attachment] = Field(default_factory=list)
    reply_ref: str | None = None  # channel-specific handle for replying


class OutboundMessage(_Base):
    user_id: str = Field(min_length=1)
    channel: Channel
    text: str = ""
    locale: str = "nb-NO"
    attachments: list[Attachment] = Field(default_factory=list)
    reply_ref: str | None = None
