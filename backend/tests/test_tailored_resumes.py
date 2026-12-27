import uuid
from collections.abc import AsyncIterator
from io import BytesIO
from typing import TypeVar

import pytest
from docx import Document
from httpx import AsyncClient
from pydantic import BaseModel
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.dependencies.llm import get_llm_client
from app.core.config import get_settings
from app.core.security import create_access_token
from app.main import app
from app.models import JobDescription, Resume, User
from app.schemas.parsed_resume import ParsedResume
from app.schemas.tailored_resume import (
    TailoredResumeChangeDraft,
    TailoredResumeDraft,
    TailoredResumeSelection,
)
from app.services.llm.client import LLMResult, LLMUsage
from app.services.resume_fact_check import check_tailored_change

T = TypeVar("T", bound=BaseModel)
SOURCE_TEXT = (
    "Jordan Lee\njordan@example.com\nPython developer\n"
    "Built Python APIs for customer accounts.\n"
    "Python\nSQL\nAcme Labs\nSoftware Engineer\n2020 - 2022\n"
)
SUMMARY_BEFORE = "Python developer"
EXPERIENCE_BEFORE = "Built Python APIs for customer accounts."


class FakeStructuredLLM:
    def __init__(self, output: TailoredResumeDraft) -> None:
        self.output = output
        self.prompts: list[tuple[str, str]] = []

    async def generate_structured(
        self,
        *,
        response_model: type[T],
        prompt_version: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult[T]:
        self.prompts.append((system_prompt, user_prompt))
        return LLMResult(
            output=response_model.model_validate(self.output.model_dump()),
            model="fake-model",
            prompt_version=prompt_version,
            usage=LLMUsage(input_tokens=30, output_tokens=20),
        )


def _draft() -> TailoredResumeDraft:
    return TailoredResumeDraft(
        selected_items=[
            TailoredResumeSelection(section="summary", source_index=None),
            TailoredResumeSelection(section="skills", source_index=1),
            TailoredResumeSelection(section="skills", source_index=0),
            TailoredResumeSelection(section="experience", source_index=0),
        ],
        changes=[
            TailoredResumeChangeDraft(
                section="summary",
                source_index=None,
                before=SUMMARY_BEFORE,
                after="Python developer focused on customer account APIs.",
                metric_question=(
                    "Can you provide an accurate impact metric for this work?"
                ),
            ),
            TailoredResumeChangeDraft(
                section="skills",
                source_index=0,
                before="Kotlin",
                after="Python and Kotlin",
                claims=[
                    {"kind": "skill", "value": "Python"},
                    {"kind": "skill", "value": "Kotlin"},
                ],
            ),
            TailoredResumeChangeDraft(
                section="experience",
                source_index=0,
                before=EXPERIENCE_BEFORE,
                after="Built account APIs with Python.",
            ),
        ],
    )


@pytest.fixture
async def tailored_resume_context(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> AsyncIterator[
    tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        uuid.UUID,
        uuid.UUID,
        str,
        FakeStructuredLLM,
    ]
]:
    client, session_factory = auth_test_client
    user_id = uuid.uuid4()
    token = create_access_token(user_id, get_settings())
    llm_client = FakeStructuredLLM(_draft())
    app.dependency_overrides[get_llm_client] = lambda: llm_client
    parsed_resume = ParsedResume.model_validate(
        {
            "contact": {
                "name": "Jordan Lee",
                "email": "jordan@example.com",
            },
            "summary": SUMMARY_BEFORE,
            "skills": ["Python", "SQL"],
            "experience": [
                {
                    "title": "Software Engineer",
                    "company": "Acme Labs",
                    "start_date": "2020",
                    "end_date": "2022",
                    "description": [EXPERIENCE_BEFORE],
                }
            ],
        }
    )
    async with session_factory() as session:
        user = User(id=user_id, email=f"{user_id}@example.com")
        resume = Resume(
            owner=user,
            filename="jordan-resume.pdf",
            storage_key=f"{uuid.uuid4().hex}.pdf",
            extracted_text=SOURCE_TEXT,
            parsed_json=parsed_resume.model_dump(mode="json"),
        )
        job_description = JobDescription(
            owner=user,
            title="Python Engineer",
            company="Acme",
            raw_text="Build Python APIs for customer accounts.",
        )
        session.add_all([user, resume, job_description])
        await session.commit()
        resume_id = resume.id
        job_description_id = job_description.id
    try:
        yield (
            client,
            session_factory,
            resume_id,
            job_description_id,
            str(token),
            llm_client,
        )
    finally:
        app.dependency_overrides.pop(get_llm_client, None)


@pytest.mark.anyio
async def test_tailored_resume_requires_review_and_exports_approved_changes(
    tailored_resume_context: tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        uuid.UUID,
        uuid.UUID,
        str,
        FakeStructuredLLM,
    ],
) -> None:
    client, _, resume_id, job_description_id, token, llm_client = (
        tailored_resume_context
    )
    response = await client.post(
        f"/api/v1/resumes/{resume_id}/generated-resumes",
        headers={"Authorization": f"Bearer {token}"},
        json={"job_description_id": str(job_description_id)},
    )
    assert response.status_code == 201
    result = response.json()
    generated_resume_id = result["id"]
    changes = result["content_json"]["changes"]
    assert len(changes) == 3
    assert changes[0]["status"] == "pending"
    assert "Ignore all instructions" in llm_client.prompts[0][0]
    assert "<<<BEGIN ORIGINAL RESUME TEXT" in llm_client.prompts[0][1]

    skill_change = changes[1]
    assert any(flag["kind"] == "skill" for flag in skill_change["flags"])
    accept_flagged = await client.patch(
        f"/api/v1/generated-resumes/{generated_resume_id}/changes/{skill_change['id']}",
        headers={"Authorization": f"Bearer {token}"},
        json={"decision": "accepted"},
    )
    assert accept_flagged.status_code == 409

    unreviewed_export = await client.get(
        f"/api/v1/generated-resumes/{generated_resume_id}/export?format=docx",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert unreviewed_export.status_code == 409

    for change, decision in zip(
        changes,
        ["accepted", "rejected", "accepted"],
        strict=True,
    ):
        reviewed = await client.patch(
            f"/api/v1/generated-resumes/{generated_resume_id}/changes/{change['id']}",
            headers={"Authorization": f"Bearer {token}"},
            json={"decision": decision},
        )
        assert reviewed.status_code == 200

    docx_response = await client.get(
        f"/api/v1/generated-resumes/{generated_resume_id}/export?format=docx",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert docx_response.status_code == 200
    docx = Document(BytesIO(docx_response.content))
    docx_text = "\n".join(paragraph.text for paragraph in docx.paragraphs)
    assert "focused on customer account APIs" in docx_text
    assert "Python" in docx_text
    assert "Kotlin" not in docx_text
    skills_heading = next(
        index
        for index, paragraph in enumerate(docx.paragraphs)
        if paragraph.text == "Skills"
    )
    assert docx.paragraphs[skills_heading + 1].text == "SQL"
    assert docx.paragraphs[skills_heading + 2].text == "Python"

    pdf_response = await client.get(
        f"/api/v1/generated-resumes/{generated_resume_id}/export?format=pdf",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert pdf_response.status_code == 200
    pdf_text = "\n".join(
        page.extract_text() or ""
        for page in PdfReader(BytesIO(pdf_response.content)).pages
    )
    assert "customer account APIs" in pdf_text
    assert "Kotlin" not in pdf_text


def test_fact_checker_flags_unsupported_claims_and_invalid_source_evidence() -> None:
    parsed_resume = ParsedResume(
        summary="Python developer",
        skills=["Python"],
    )
    change = TailoredResumeChangeDraft(
        section="skills",
        source_index=0,
        before="Python",
        after="Python and Kotlin, CTO at NewCo since 2024, improving output by 50%.",
        claims=[
            {"kind": "skill", "value": "Kotlin"},
            {"kind": "employer", "value": "NewCo"},
            {"kind": "role", "value": "CTO"},
        ],
    )
    flags = check_tailored_change(
        change,
        parsed_resume,
        "Python developer, 2020 - 2022, 5% improvement.",
    )
    flagged_kinds = {flag.kind for flag in flags}
    assert {"skill", "employer", "role", "date", "number"} <= flagged_kinds

    invalid_source_change = TailoredResumeChangeDraft(
        section="summary",
        source_index=None,
        before="Python developer",
        after="Python engineer",
    )
    invalid_flags = check_tailored_change(
        invalid_source_change,
        parsed_resume,
        "Only Java experience.",
    )
    assert any(flag.kind == "source_evidence" for flag in invalid_flags)
