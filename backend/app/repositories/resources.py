import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Analysis, GeneratedResume, JobDescription, Resume


class ResourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_resume(
        self,
        resume_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> Resume | None:
        result = await self._session.execute(
            select(Resume).where(
                Resume.id == resume_id,
                Resume.user_id == owner_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_resumes(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
    ) -> list[Resume]:
        result = await self._session.execute(
            select(Resume)
            .where(Resume.user_id == owner_id)
            .order_by(Resume.created_at.desc(), Resume.id)
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def create_resume(self, resume: Resume) -> None:
        self._session.add(resume)
        await self._session.commit()

    async def delete_resume(self, resume: Resume) -> None:
        await self._session.delete(resume)
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()

    async def get_job_description(
        self,
        job_description_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> JobDescription | None:
        result = await self._session.execute(
            select(JobDescription).where(
                JobDescription.id == job_description_id,
                JobDescription.user_id == owner_id,
            )
        )
        return result.scalar_one_or_none()

    async def create_job_description(self, job_description: JobDescription) -> None:
        self._session.add(job_description)
        await self._session.commit()
        await self._session.refresh(job_description)

    async def get_analysis(
        self,
        analysis_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> Analysis | None:
        result = await self._session.execute(
            select(Analysis)
            .join(Resume, Analysis.resume_id == Resume.id)
            .outerjoin(
                JobDescription,
                Analysis.job_description_id == JobDescription.id,
            )
            .where(
                Analysis.id == analysis_id,
                Resume.user_id == owner_id,
                or_(
                    Analysis.job_description_id.is_(None),
                    JobDescription.user_id == owner_id,
                ),
            )
        )
        return result.scalar_one_or_none()

    async def get_generated_resume(
        self,
        generated_resume_id: uuid.UUID,
        owner_id: uuid.UUID,
    ) -> GeneratedResume | None:
        result = await self._session.execute(
            select(GeneratedResume)
            .options(selectinload(GeneratedResume.source_resume))
            .join(Resume, GeneratedResume.source_resume_id == Resume.id)
            .join(
                JobDescription,
                GeneratedResume.job_description_id == JobDescription.id,
            )
            .where(
                GeneratedResume.id == generated_resume_id,
                Resume.user_id == owner_id,
                JobDescription.user_id == owner_id,
            )
        )
        return result.scalar_one_or_none()

    async def create_generated_resume(
        self,
        generated_resume: GeneratedResume,
    ) -> None:
        self._session.add(generated_resume)
        await self._session.commit()
        await self._session.refresh(generated_resume)

    async def update_generated_resume(
        self,
        generated_resume: GeneratedResume,
    ) -> None:
        self._session.add(generated_resume)
        await self._session.commit()
        await self._session.refresh(generated_resume)
