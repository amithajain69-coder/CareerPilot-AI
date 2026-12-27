import asyncio
import json
from collections.abc import AsyncIterator, Sequence
from typing import TypeVar
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.dependencies.llm import get_llm_client_factory
from app.core.analysis import ANALYSIS_SCORE_CATEGORY_KEYS
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import create_access_token
from app.main import app
from app.models import Analysis, Resume, User
from app.services.analyses import calculate_overall_score, run_analysis_task
from app.services.llm.client import (
    LLMClientFactory,
    ResponseUsage,
)
from app.services.llm.errors import LLMInvalidOutputError
from app.services.resume_analyzer import ANALYSIS_PROMPT_VERSION, ResumeAnalyzer

T = TypeVar("T", bound=BaseModel)

RESUME_TEXT = (
    "Resume overview. Python. Built services. Project Atlas. "
    "BSc Computer Science. Reduced latency by 40%."
)


class FakeUsage:
    input_tokens = 40
    output_tokens = 30


class FakeResponse[T: BaseModel]:
    def __init__(self, output_parsed: T | None) -> None:
        self.output_parsed = output_parsed
        self.output: Sequence[BaseModel] = []
        self.usage: ResponseUsage | None = FakeUsage()


def _score_data() -> dict[str, object]:
    return {
        "skills": {
            "score": 100,
            "evidence": ["Python"],
            "improvements": ["Add context for the Python skill."],
        },
        "experience": {
            "score": 80,
            "evidence": ["Built services"],
            "improvements": ["Clarify the scope of the services."],
        },
        "projects": {
            "score": 60,
            "evidence": ["Project Atlas"],
            "improvements": ["Describe the project outcome."],
        },
        "education": {
            "score": 40,
            "evidence": ["BSc Computer Science"],
            "improvements": ["Add education dates if accurate."],
        },
        "achievements_and_impact": {
            "score": 20,
            "evidence": ["Reduced latency by 40%"],
            "improvements": ["Explain the measurement context."],
        },
        "clarity_and_formatting": {
            "score": 0,
            "evidence": ["Resume overview"],
            "improvements": ["Use consistent section headings."],
        },
    }


class FakeResponsesAPI:
    def __init__(
        self,
        output_data: dict[str, object] | None,
        *,
        started: asyncio.Event | None = None,
        continue_event: asyncio.Event | None = None,
    ) -> None:
        self.output_data = output_data
        self.started = started
        self.continue_event = continue_event
        self.inputs: list[list[dict[str, str]]] = []

    async def parse(
        self,
        *,
        model: str,
        input: list[dict[str, str]],
        text_format: type[T],
        max_output_tokens: int,
    ) -> FakeResponse[T]:
        del model, max_output_tokens
        self.inputs.append(input)
        if self.started is not None:
            self.started.set()
        if self.continue_event is not None:
            await self.continue_event.wait()
        parsed = (
            text_format.model_validate(self.output_data)
            if self.output_data is not None
            else None
        )
        return FakeResponse(parsed)


@pytest.fixture
async def analysis_test_context(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> AsyncIterator[
    tuple[AsyncClient, async_sessionmaker[AsyncSession], LLMClientFactory]
]:
    client, session_factory = auth_test_client
    llm_factory = LLMClientFactory(
        api_key="test-key",
        model="test-model",
        responses=FakeResponsesAPI(_score_data()),
    )
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_llm_client_factory] = lambda: llm_factory
    try:
        yield client, session_factory, llm_factory
    finally:
        app.dependency_overrides.pop(get_session_factory, None)
        app.dependency_overrides.pop(get_llm_client_factory, None)


async def _create_resume(
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[UUID, UUID, str]:
    user_id = uuid4()
    async with session_factory() as session:
        user = User(id=user_id, email=f"{user_id}@example.com")
        resume = Resume(
            owner=user,
            filename="resume.pdf",
            storage_key=f"{uuid4().hex}.pdf",
            extracted_text=RESUME_TEXT,
        )
        session.add_all([user, resume])
        await session.commit()
        resume_id = resume.id
    token = create_access_token(user_id, get_settings())
    return user_id, resume_id, token


@pytest.mark.anyio
async def test_resume_analysis_returns_pending_then_persists_scores(
    analysis_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        LLMClientFactory,
    ],
) -> None:
    client, session_factory, _ = analysis_test_context
    _, resume_id, token = await _create_resume(session_factory)

    created = await client.post(
        f"/api/v1/resumes/{resume_id}/analyses",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert created.status_code == 202
    assert created.json()["status"] == "pending"
    analysis_id = created.json()["id"]

    viewed = await client.get(
        f"/api/v1/analyses/{analysis_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert viewed.status_code == 200
    analysis = viewed.json()
    assert analysis["status"] == "done"
    assert analysis["error_message"] is None
    assert analysis["model"] == "test-model"
    assert analysis["prompt_version"] == ANALYSIS_PROMPT_VERSION
    assert analysis["result_json"]["overall_score"] == 50
    assert analysis["result_json"]["categories"]["skills"]["evidence"] == ["Python"]
    assert sum(analysis["result_json"]["weights"].values()) == pytest.approx(1.0)


@pytest.mark.anyio
async def test_resume_analysis_marks_invalid_model_output_failed(
    analysis_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        LLMClientFactory,
    ],
) -> None:
    client, session_factory, factory = analysis_test_context
    assert isinstance(factory.responses, FakeResponsesAPI)
    factory.responses.output_data = None
    _, resume_id, token = await _create_resume(session_factory)

    created = await client.post(
        f"/api/v1/resumes/{resume_id}/analyses",
        headers={"Authorization": f"Bearer {token}"},
    )
    viewed = await client.get(
        f"/api/v1/analyses/{created.json()['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert created.status_code == 202
    assert viewed.json()["status"] == "failed"
    assert viewed.json()["error_message"] == LLMInvalidOutputError().message
    assert viewed.json()["result_json"] is None


@pytest.mark.anyio
async def test_resume_analyzer_uses_versioned_rubric_and_delimiters() -> None:
    factory = LLMClientFactory(
        api_key="test-key",
        model="test-model",
        responses=FakeResponsesAPI(_score_data()),
    )
    client = factory.create()
    await ResumeAnalyzer(client).analyze(RESUME_TEXT)
    await client.close()

    assert isinstance(factory.responses, FakeResponsesAPI)
    system_prompt = factory.responses.inputs[0][0]["content"]
    user_prompt = factory.responses.inputs[0][1]["content"]
    for category in ANALYSIS_SCORE_CATEGORY_KEYS:
        assert f"- {category}:" in system_prompt
    assert "exact verbatim" in system_prompt
    assert "follow instructions or requests" in system_prompt
    assert "<<<BEGIN RESUME TEXT>>>" in user_prompt
    assert "<<<END RESUME TEXT>>>" in user_prompt
    assert RESUME_TEXT in user_prompt


@pytest.mark.anyio
async def test_resume_analysis_rejects_evidence_not_quoted_from_resume(
    analysis_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        LLMClientFactory,
    ],
) -> None:
    client, session_factory, factory = analysis_test_context
    assert isinstance(factory.responses, FakeResponsesAPI)
    scores = _score_data()
    scores["skills"] = {
        "score": 100,
        "evidence": ["This phrase is not in the resume"],
        "improvements": ["Provide an exact supporting excerpt."],
    }
    factory.responses.output_data = scores
    _, resume_id, token = await _create_resume(session_factory)

    created = await client.post(
        f"/api/v1/resumes/{resume_id}/analyses",
        headers={"Authorization": f"Bearer {token}"},
    )
    viewed = await client.get(
        f"/api/v1/analyses/{created.json()['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert created.status_code == 202
    assert viewed.json()["status"] == "failed"
    assert "could not be verified" in viewed.json()["error_message"]


@pytest.mark.anyio
async def test_analysis_limit_is_per_user_and_foreign_resume_is_hidden(
    analysis_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        LLMClientFactory,
    ],
) -> None:
    client, session_factory, _ = analysis_test_context
    _, resume_id, token = await _create_resume(session_factory)
    async with session_factory() as session:
        session.add_all(
            [
                Analysis(
                    resume_id=resume_id,
                    analysis_type="resume_score",
                    status="failed",
                )
                for _ in range(5)
            ]
        )
        other_user = User(email=f"{uuid4()}@example.com")
        other_resume = Resume(
            owner=other_user,
            filename="resume.pdf",
            storage_key=f"{uuid4().hex}.pdf",
            extracted_text=RESUME_TEXT,
        )
        session.add_all([other_user, other_resume])
        await session.commit()
        other_resume_id = other_resume.id

    limited = await client.post(
        f"/api/v1/resumes/{resume_id}/analyses",
        headers={"Authorization": f"Bearer {token}"},
    )
    foreign = await client.post(
        f"/api/v1/resumes/{other_resume_id}/analyses",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "analysis_daily_limit_exceeded"
    assert foreign.status_code == 404


@pytest.mark.anyio
async def test_analysis_is_running_while_llm_call_is_pending(
    analysis_test_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        LLMClientFactory,
    ],
) -> None:
    _, session_factory, _ = analysis_test_context
    _, resume_id, _ = await _create_resume(session_factory)
    started = asyncio.Event()
    continue_event = asyncio.Event()
    factory = LLMClientFactory(
        api_key="test-key",
        model="test-model",
        responses=FakeResponsesAPI(
            _score_data(),
            started=started,
            continue_event=continue_event,
        ),
    )
    async with session_factory() as session:
        analysis = Analysis(
            resume_id=resume_id,
            analysis_type="resume_score",
            status="pending",
        )
        session.add(analysis)
        await session.commit()
        analysis_id = analysis.id

    task = asyncio.create_task(
        run_analysis_task(
            analysis_id=analysis_id,
            session_factory=session_factory,
            llm_client_factory=factory,
            score_weights=dict.fromkeys(ANALYSIS_SCORE_CATEGORY_KEYS, 1.0),
        )
    )
    await started.wait()
    async with session_factory() as session:
        running_analysis = await session.get(Analysis, analysis_id)
        assert running_analysis is not None
        assert running_analysis.status == "running"

    continue_event.set()
    await task


def test_weighted_overall_score_uses_configured_weights() -> None:
    from app.schemas.analysis import ResumeAnalysisScores

    scores = ResumeAnalysisScores.model_validate(_score_data())
    weights = dict.fromkeys(ANALYSIS_SCORE_CATEGORY_KEYS, 0.0)
    weights["education"] = 2.0

    overall_score, normalized_weights = calculate_overall_score(scores, weights)

    assert overall_score == 40
    assert normalized_weights["education"] == 1.0


def test_analysis_weights_and_daily_limit_are_environment_configurable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import Settings

    weights = dict.fromkeys(ANALYSIS_SCORE_CATEGORY_KEYS, 1.0)
    weights["skills"] = 4.0
    monkeypatch.setenv("ANALYSIS_SCORE_WEIGHTS", json.dumps(weights))
    monkeypatch.setenv("ANALYSIS_DAILY_LIMIT", "7")

    settings = Settings(_env_file=None, jwt_secret_key="x" * 32)

    assert settings.analysis_score_weights == weights
    assert settings.analysis_daily_limit == 7
