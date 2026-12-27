import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ResourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ResumeResponse(ResourceResponse):
    id: uuid.UUID
    user_id: uuid.UUID
    filename: str
    storage_key: str
    extracted_text: str | None
    parsed_json: dict[str, Any] | list[Any] | None
    created_at: datetime
    updated_at: datetime


class JobDescriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    raw_text: str = Field(min_length=1, max_length=45_000)

    @field_validator("title", "raw_text")
    @classmethod
    def require_non_whitespace(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank")
        return cleaned

    @field_validator("company")
    @classmethod
    def normalize_company(cls, value: str | None) -> str | None:
        cleaned = (value or "").strip()
        return cleaned or None


class JobDescriptionResponse(ResourceResponse):
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    company: str | None
    raw_text: str
    created_at: datetime
    updated_at: datetime


class AnalysisResponse(ResourceResponse):
    id: uuid.UUID
    resume_id: uuid.UUID
    job_description_id: uuid.UUID | None
    analysis_type: str
    status: Literal["pending", "running", "done", "failed"]
    result_json: dict[str, Any] | list[Any] | None
    error_message: str | None
    model: str | None
    prompt_version: str | None
    created_at: datetime
    updated_at: datetime


class GeneratedResumeResponse(ResourceResponse):
    id: uuid.UUID
    source_resume_id: uuid.UUID
    job_description_id: uuid.UUID
    content_json: dict[str, Any] | list[Any]
    created_at: datetime
    updated_at: datetime
