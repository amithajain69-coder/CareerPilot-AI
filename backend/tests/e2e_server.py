import asyncio
import os
import secrets
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TypeVar

import uvicorn
from pydantic import BaseModel
from sqlalchemy.engine import make_url

os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ.setdefault("JWT_SECRET_KEY", secrets.token_urlsafe(48))

from app.api.dependencies.llm import get_llm_client, get_llm_client_factory
from app.core.database import engine
from app.main import app
from app.models import Base
from app.schemas.analysis import ResumeAnalysisScores
from app.schemas.job_match import ExtractedJobRequirements
from app.schemas.parsed_resume import ParsedResume
from app.schemas.tailored_resume import TailoredResumeDraft
from app.services.llm.client import LLMResult, LLMUsage
from app.storage.dependencies import get_resume_storage
from app.storage.local import LocalResumeStorage

T = TypeVar("T", bound=BaseModel)
RESUME_TEXT = (
    "Maya Rivera\nmaya@example.com\nPython developer\n"
    "Senior Software Engineer at Acme Labs\n"
    "Built Python APIs for customer accounts.\n"
    "Python\n2020 - 2024"
)


def _fake_output[T: BaseModel](response_model: type[T]) -> dict[str, object]:
    if response_model is ParsedResume:
        return {
            "contact": {"name": "Maya Rivera", "email": "maya@example.com"},
            "summary": "Python developer",
            "skills": ["Python"],
            "experience": [
                {
                    "title": "Senior Software Engineer",
                    "company": "Acme Labs",
                    "start_date": "2020",
                    "end_date": "2024",
                    "description": ["Built Python APIs for customer accounts."],
                }
            ],
        }
    if response_model is ResumeAnalysisScores:
        return {
            category: {
                "score": 80,
                "evidence": [],
                "improvements": ["Add more measurable detail where available."],
            }
            for category in (
                "skills",
                "experience",
                "projects",
                "education",
                "achievements_and_impact",
                "clarity_and_formatting",
            )
        }
    if response_model is ExtractedJobRequirements:
        return {
            "required_skills": ["Python"],
            "preferred_skills": ["Docker"],
            "seniority": "Senior",
            "responsibilities": ["Built Python APIs"],
        }
    if response_model is TailoredResumeDraft:
        return {
            "selected_items": [
                {"section": "summary", "source_index": None},
                {"section": "skills", "source_index": 0},
            ],
            "changes": [],
        }
    raise AssertionError(f"Unexpected LLM response schema: {response_model.__name__}")


class FakeStructuredLLM:
    async def generate_structured(
        self,
        *,
        response_model: type[T],
        prompt_version: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult[T]:
        del system_prompt, user_prompt
        return LLMResult(
            output=response_model.model_validate(_fake_output(response_model)),
            model="e2e-fake-model",
            prompt_version=prompt_version,
            usage=LLMUsage(input_tokens=10, output_tokens=5),
        )

    async def close(self) -> None:
        return None


class FakeLLMFactory:
    def create(self) -> FakeStructuredLLM:
        return FakeStructuredLLM()


async def _fake_llm_dependency() -> AsyncIterator[FakeStructuredLLM]:
    yield FakeStructuredLLM()


async def _create_test_schema() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


def main() -> None:
    database_url = os.environ["TEST_DATABASE_URL"]
    parsed_url = make_url(database_url)
    if not parsed_url.drivername.startswith("postgresql+asyncpg"):
        raise RuntimeError("E2E tests require a PostgreSQL TEST_DATABASE_URL.")
    if not (parsed_url.database or "").casefold().endswith(("_test", "_testing")):
        raise RuntimeError(
            "TEST_DATABASE_URL must point to an isolated database ending in "
            "'_test' or '_testing'."
        )

    asyncio.run(_create_test_schema())
    with tempfile.TemporaryDirectory(prefix="careerpilot-e2e-") as storage_path:
        app.dependency_overrides[get_llm_client] = _fake_llm_dependency
        app.dependency_overrides[get_llm_client_factory] = FakeLLMFactory
        app.dependency_overrides[get_resume_storage] = lambda: LocalResumeStorage(
            Path(storage_path)
        )
        uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
