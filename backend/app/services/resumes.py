import asyncio
import uuid
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApiError
from app.models import Resume
from app.repositories.resources import ResourceRepository
from app.services.llm.interface import StructuredLLM
from app.services.resume_documents import (
    MAX_RESUME_SIZE_BYTES,
    parse_resume_document,
)
from app.services.resume_parser import ResumeParser
from app.storage.interface import ResumeStorage


class ResumeService:
    def __init__(
        self,
        session: AsyncSession,
        storage: ResumeStorage,
    ) -> None:
        self._repository = ResourceRepository(session)
        self._storage = storage

    async def upload(
        self,
        owner_id: uuid.UUID,
        filename: str | None,
        content: bytes,
        llm_client: StructuredLLM,
    ) -> Resume:
        if len(content) > MAX_RESUME_SIZE_BYTES:
            raise ApiError(413, "file_too_large", "File exceeds the 5 MiB size limit.")
        safe_filename, extension, extracted_text = await asyncio.to_thread(
            parse_resume_document,
            filename,
            content,
        )
        parsed_resume = await ResumeParser(llm_client).parse(extracted_text)
        storage_key = f"{uuid4().hex}.{extension}"
        await self._storage.save(storage_key, content)
        resume = Resume(
            user_id=owner_id,
            filename=safe_filename,
            storage_key=storage_key,
            extracted_text=extracted_text,
            parsed_json=parsed_resume.output.model_dump(mode="json"),
        )
        try:
            await self._repository.create_resume(resume)
        except SQLAlchemyError as database_error:
            await self._repository.rollback()
            try:
                await self._storage.delete(storage_key)
            except OSError as cleanup_error:
                raise ExceptionGroup(
                    "Resume persistence and stored-file cleanup both failed.",
                    [database_error, cleanup_error],
                ) from database_error
            raise
        return resume

    async def delete(self, resume_id: uuid.UUID, owner_id: uuid.UUID) -> bool:
        resume = await self._repository.get_resume(resume_id, owner_id)
        if resume is None:
            return False

        content = await self._storage.read(resume.storage_key)
        await self._storage.delete(resume.storage_key)
        try:
            await self._repository.delete_resume(resume)
        except SQLAlchemyError as database_error:
            await self._repository.rollback()
            try:
                await self._storage.save(resume.storage_key, content)
            except OSError as restore_error:
                raise ExceptionGroup(
                    "Resume deletion and stored-file restoration both failed.",
                    [database_error, restore_error],
                ) from database_error
            raise
        return True
