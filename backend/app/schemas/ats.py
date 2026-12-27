from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ATSCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["pass", "warning", "fail"]
    message: str
    fix: str


class ATSCheckReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimated_score: int = Field(ge=0, le=100)
    estimate_note: str = "Estimate only: real ATS products differ."
    checks: dict[str, ATSCheck]
