import math
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.analysis import ANALYSIS_SCORE_CATEGORY_KEYS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,
    )

    database_url: str = (
        "postgresql+asyncpg://careerpilot:careerpilot_dev@localhost:5432/careerpilot"
    )
    cors_origins: str = ""
    jwt_secret_key: SecretStr
    access_token_ttl_minutes: int = Field(default=15, gt=0, le=30)
    refresh_token_ttl_days: int = Field(default=14, gt=0)
    resume_storage_path: Path = Path(__file__).resolve().parents[2] / "var" / "resumes"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""
    analysis_daily_limit: int = Field(default=5, ge=1)
    analysis_score_weights: dict[str, float] = Field(
        default_factory=lambda: dict.fromkeys(ANALYSIS_SCORE_CATEGORY_KEYS, 1.0)
    )

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 characters")
        return value

    @field_validator("analysis_score_weights")
    @classmethod
    def validate_analysis_score_weights(
        cls,
        value: dict[str, float],
    ) -> dict[str, float]:
        if set(value) != set(ANALYSIS_SCORE_CATEGORY_KEYS):
            raise ValueError(
                "ANALYSIS_SCORE_WEIGHTS must define exactly these categories: "
                + ", ".join(ANALYSIS_SCORE_CATEGORY_KEYS)
            )
        if any(not math.isfinite(weight) or weight < 0 for weight in value.values()):
            raise ValueError("Analysis score weights must be finite and non-negative")
        try:
            total_weight = math.fsum(value.values())
        except OverflowError as error:
            raise ValueError("Analysis score weights have an invalid total") from error
        if not math.isfinite(total_weight) or total_weight <= 0:
            raise ValueError("At least one analysis score weight must be positive")
        return value

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
