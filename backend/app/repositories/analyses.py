import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Analysis, JobDescription, Resume, User


class AnalysisRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_user(self, user_id: uuid.UUID) -> bool:
        result = await self._session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )
        return result.scalar_one_or_none() is not None

    async def get_owned_resume(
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

    async def get_owned_job_description(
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

    async def count_user_analyses(
        self,
        owner_id: uuid.UUID,
        *,
        since: datetime,
        before: datetime,
    ) -> int:
        result = await self._session.execute(
            select(func.count(Analysis.id))
            .join(Resume, Analysis.resume_id == Resume.id)
            .where(
                Resume.user_id == owner_id,
                Analysis.created_at >= since,
                Analysis.created_at < before,
            )
        )
        return result.scalar_one()

    async def create(self, analysis: Analysis) -> None:
        self._session.add(analysis)
        await self._session.commit()
        await self._session.refresh(analysis)

    async def get_for_background_task(self, analysis_id: uuid.UUID) -> Analysis | None:
        result = await self._session.execute(
            select(Analysis)
            .options(selectinload(Analysis.resume))
            .where(Analysis.id == analysis_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_for_job_match_background_task(
        self,
        analysis_id: uuid.UUID,
    ) -> Analysis | None:
        result = await self._session.execute(
            select(Analysis)
            .options(
                selectinload(Analysis.resume),
                selectinload(Analysis.job_description),
            )
            .where(Analysis.id == analysis_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def complete(
        self,
        analysis_id: uuid.UUID,
        *,
        result_json: dict[str, object],
        model: str,
        prompt_version: str,
    ) -> None:
        analysis = await self._session.get(Analysis, analysis_id)
        if analysis is None or analysis.status != "running":
            return
        analysis.status = "done"
        analysis.result_json = result_json
        analysis.error_message = None
        analysis.model = model
        analysis.prompt_version = prompt_version
        await self._session.commit()

    async def fail(
        self,
        analysis_id: uuid.UUID,
        *,
        error_message: str,
        prompt_version: str,
    ) -> None:
        analysis = await self._session.get(Analysis, analysis_id)
        if analysis is None or analysis.status != "running":
            return
        analysis.status = "failed"
        analysis.error_message = error_message
        analysis.prompt_version = prompt_version
        await self._session.commit()
