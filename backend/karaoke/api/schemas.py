"""HTTP and persisted request shapes for queued karaoke jobs."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from karaoke.domain.types import JobStatus, Language, RomanizedLine


class HealthResponse(BaseModel):
    status: str
    version: str


class WordEdit(BaseModel):
    line_index: int = Field(ge=0)
    word_index: int = Field(ge=0)
    text: str | None = Field(default=None, max_length=160, pattern=r"^[^\x00\r\n]*$")
    start: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    end: float | None = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_timing(self) -> WordEdit:
        if (self.start is None) != (self.end is None):
            raise ValueError("Provide both the start and end time for a timing edit.")
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError("A word must end after it starts.")
        return self


class EditLyricsRequest(BaseModel):
    words: list[WordEdit] = Field(max_length=10_000)

    @model_validator(mode="after")
    def validate_unique_words(self) -> EditLyricsRequest:
        ids = {(word.line_index, word.word_index) for word in self.words}
        if len(ids) != len(self.words):
            raise ValueError("Each word can be edited once per request.")
        return self


class JobRequest(BaseModel):
    language: Language
    filename: str
    guide_vocal: float = Field(ge=0, le=1, allow_inf_nan=False)
    edits: list[WordEdit] = Field(default_factory=list)
    source_url: str | None = None
    auto_lyrics: bool = False
    lyrics_approved: bool = False


class JobState(BaseModel):
    job_id: UUID
    status: JobStatus
    filename: str | None = None
    language: Language | None = None
    stage: str | None = None
    progress: float = 0
    stages_completed: list[str] = Field(default_factory=list)
    duration_seconds: float | None = None
    error: dict[str, str | None] | None = None
    fake_mode: bool = False
    auto_lyrics: bool = False


class JobLyrics(BaseModel):
    lines: list[RomanizedLine]


class ApproveDraft(BaseModel):
    lyrics: str = Field(max_length=262144)


class DraftLyrics(BaseModel):
    lyrics: str
    language: Language
    warning: str | None = None
