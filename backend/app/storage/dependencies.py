from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.storage.interface import ResumeStorage
from app.storage.local import LocalResumeStorage


def get_resume_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ResumeStorage:
    return LocalResumeStorage(settings.resume_storage_path)
