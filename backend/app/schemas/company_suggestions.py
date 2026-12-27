from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CompanySuggestionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CompanySuggestionRequest(CompanySuggestionSchema):
    notes: str = Field(default="", max_length=3_000)

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str) -> str:
        return value.strip()


class CompanySuggestionSupport(CompanySuggestionSchema):
    source: Literal["company_name", "job_description", "company_notes"]
    evidence_quote: str


class CompanySuggestion(CompanySuggestionSchema):
    suggestion: str
    supports: list[CompanySuggestionSupport]


class CompanySuggestionDraft(CompanySuggestionSchema):
    information_sufficiency: Literal["sufficient", "limited", "insufficient"]
    information_note: str
    suggestions: list[CompanySuggestion]


class CompanySuggestionReport(CompanySuggestionDraft):
    limitations_note: str = (
        "Suggestions use only the provided inputs; no internal hiring rules "
        "or ATS behavior are claimed."
    )
