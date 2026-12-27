import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class JobMatchSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobMatchRequest(JobMatchSchema):
    job_description_id: uuid.UUID


class ExtractedJobRequirements(JobMatchSchema):
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    seniority: str | None = None
    responsibilities: list[str] = Field(default_factory=list)


class RequirementMatch(JobMatchSchema):
    requirement: str
    status: Literal["matched", "partial", "missing"]
    evidence: list[str] = Field(default_factory=list)
    gap_suggestion: str | None = None


class JobMatchWeights(JobMatchSchema):
    required: int = 2
    preferred: int = 1


class JobMatchResult(JobMatchSchema):
    overall_match_percentage: int = Field(ge=0, le=100)
    weights: JobMatchWeights = Field(default_factory=JobMatchWeights)
    required_skills: list[RequirementMatch]
    preferred_skills: list[RequirementMatch]
    seniority: RequirementMatch | None
    responsibilities: list[RequirementMatch]
