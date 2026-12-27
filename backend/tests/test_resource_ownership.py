import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Analysis, GeneratedResume, JobDescription, Resume, User


async def _csrf_header(client: AsyncClient) -> dict[str, str]:
    response = await client.get("/api/v1/auth/csrf")
    assert response.status_code == 204
    csrf_token = client.cookies.get("__Host-csrf_token")
    assert csrf_token is not None
    return {"X-CSRF-Token": csrf_token}


@pytest.mark.anyio
async def test_users_cannot_read_resources_owned_by_another_user(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, session_factory = auth_test_client
    owner_credentials = {
        "email": "owner@example.com",
        "password": "owner-password-123",
    }
    other_credentials = {
        "email": "other@example.com",
        "password": "other-password-123",
    }
    owner_response = await client.post(
        "/api/v1/auth/register",
        json=owner_credentials,
        headers=await _csrf_header(client),
    )
    other_response = await client.post(
        "/api/v1/auth/register",
        json=other_credentials,
        headers=await _csrf_header(client),
    )
    assert owner_response.status_code == 201
    assert other_response.status_code == 201

    owner_id = uuid.UUID(owner_response.json()["user"]["id"])
    other_id = uuid.UUID(other_response.json()["user"]["id"])
    async with session_factory() as session:
        owner = await session.get(User, owner_id)
        other = await session.get(User, other_id)
        assert owner is not None
        assert other is not None
        resume = Resume(
            owner=owner,
            filename="resume.pdf",
            storage_key="owner/resume.pdf",
            extracted_text="private resume text",
            parsed_json={"skills": ["Python"]},
        )
        job_description = JobDescription(
            owner=owner,
            title="Engineer",
            company="Private Co",
            raw_text="private job description",
        )
        analysis = Analysis(
            resume=resume,
            job_description=job_description,
            analysis_type="match",
            result_json={"score": 90},
        )
        generated_resume = GeneratedResume(
            source_resume=resume,
            job_description=job_description,
            content_json={"summary": "private generated content"},
        )
        foreign_job_description = JobDescription(
            owner=other,
            title="Another user's role",
            raw_text="another user's job description",
        )
        cross_owner_analysis = Analysis(
            resume=resume,
            job_description=foreign_job_description,
            analysis_type="match",
            result_json={"score": 1},
        )
        cross_owner_generated_resume = GeneratedResume(
            source_resume=resume,
            job_description=foreign_job_description,
            content_json={"summary": "mixed-owner data"},
        )
        session.add_all(
            [
                resume,
                job_description,
                analysis,
                generated_resume,
                cross_owner_analysis,
                cross_owner_generated_resume,
            ]
        )
        await session.commit()

        resource_paths = [
            f"/api/v1/resumes/{resume.id}",
            f"/api/v1/job-descriptions/{job_description.id}",
            f"/api/v1/analyses/{analysis.id}",
            f"/api/v1/generated-resumes/{generated_resume.id}",
        ]
        cross_owner_paths = [
            f"/api/v1/analyses/{cross_owner_analysis.id}",
            f"/api/v1/generated-resumes/{cross_owner_generated_resume.id}",
        ]

    owner_token = owner_response.json()["access_token"]
    other_token = other_response.json()["access_token"]
    for path in resource_paths:
        owner_read = await client.get(
            path,
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        other_read = await client.get(
            path,
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert owner_read.status_code == 200
        assert owner_read.headers["cache-control"] == "no-store"
        assert other_read.status_code == 404
    for path in cross_owner_paths:
        owner_read = await client.get(
            path,
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        other_read = await client.get(
            path,
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert owner_read.status_code == 404
        assert other_read.status_code == 404


@pytest.mark.anyio
async def test_resource_read_requires_an_access_token(
    auth_test_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _ = auth_test_client

    response = await client.get(f"/api/v1/resumes/{uuid.uuid4()}")

    assert response.status_code == 401
