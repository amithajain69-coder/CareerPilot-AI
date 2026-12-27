from pydantic import BaseModel, ConfigDict, Field, field_validator


class AnalysisSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CategoryAssessment(AnalysisSchema):
    score: int = Field(ge=0, le=100)
    evidence: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)

    @field_validator("improvements")
    @classmethod
    def require_improvements(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("At least one specific improvement is required")
        return value


class ResumeAnalysisScores(AnalysisSchema):
    skills: CategoryAssessment
    experience: CategoryAssessment
    projects: CategoryAssessment
    education: CategoryAssessment
    achievements_and_impact: CategoryAssessment
    clarity_and_formatting: CategoryAssessment
