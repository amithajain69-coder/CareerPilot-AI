import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ResumeSection = Literal[
    "summary",
    "skills",
    "experience",
    "education",
    "projects",
    "certifications",
]
ResumeFactKind = Literal["skill", "employer", "role"]
ResumeFlagKind = Literal[
    "source_evidence",
    "skill",
    "employer",
    "organization",
    "role",
    "date",
    "number",
]
ResumeChangeStatus = Literal["pending", "accepted", "rejected"]


class TailoredResumeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenerateTailoredResumeRequest(TailoredResumeSchema):
    job_description_id: uuid.UUID


class ReviewResumeChangeRequest(TailoredResumeSchema):
    decision: Literal["accepted", "rejected"]


class ResumeFactClaim(TailoredResumeSchema):
    kind: ResumeFactKind
    value: str


class ResumeFactFlag(TailoredResumeSchema):
    kind: ResumeFlagKind
    value: str
    message: str


class TailoredResumeChangeDraft(TailoredResumeSchema):
    section: ResumeSection
    source_index: int | None = None
    before: str
    after: str
    claims: list[ResumeFactClaim] = Field(default_factory=list)
    metric_question: str | None = None


class TailoredResumeSelection(TailoredResumeSchema):
    section: ResumeSection
    source_index: int | None


class TailoredResumeDraft(TailoredResumeSchema):
    selected_items: list[TailoredResumeSelection]
    changes: list[TailoredResumeChangeDraft]


class TailoredResumeChange(TailoredResumeSchema):
    id: uuid.UUID
    section: ResumeSection
    source_index: int | None
    before: str
    after: str
    claims: list[ResumeFactClaim]
    metric_question: str | None
    flags: list[ResumeFactFlag]
    status: ResumeChangeStatus


class TailoredResumeContent(TailoredResumeSchema):
    version: Literal[1] = 1
    source_flags: list[ResumeFactFlag] = Field(default_factory=list)
    selected_items: list[TailoredResumeSelection]
    changes: list[TailoredResumeChange]
