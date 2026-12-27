import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Analysis, GeneratedResume, JobDescription, Resume
from app.repositories.resources import ResourceRepository


class ResourceService:
    def __init__(self, session: AsyncSession) -> None:
        self._repository = ResourceRepository(session)

    async def get_resume(
        self,
        resume_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> Resume | None:
        return await self._repository.get_resume(resume_id, owner_id)

    async def list_resumes(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
    ) -> list[Resume]:
        return await self._repository.list_resumes(
            owner_id,
            offset=offset,
            limit=limit,
        )

    async def get_job_description(
        self,
        job_description_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> JobDescription | None:
        return await self._repository.get_job_description(job_description_id, owner_id)

    async def create_job_description(
        self,
        *,
        owner_id: uuid.UUID,
        title: str,
        company: str | None,
        raw_text: str,
    ) -> JobDescription:
        job_description = JobDescription(
            user_id=owner_id,
            title=title,
            company=company,
            raw_text=raw_text,
        )
        await self._repository.create_job_description(job_description)
        return job_description

    async def get_analysis(
        self,
        analysis_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> Analysis | None:
        return await self._repository.get_analysis(analysis_id, owner_id)

    async def get_generated_resume(
        self,
        generated_resume_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> GeneratedResume | None:
        return await self._repository.get_generated_resume(
            generated_resume_id, owner_id
        )
