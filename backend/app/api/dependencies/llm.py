from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.exceptions import ApiError
from app.services.llm.client import LLMClient, LLMClientFactory


def get_llm_client_factory(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLMClientFactory:
    api_key = settings.openai_api_key.get_secret_value()
    if not api_key or not settings.openai_model:
        raise ApiError(
            503,
            "llm_not_configured",
            "OPENAI_API_KEY and OPENAI_MODEL must be configured for AI analysis.",
        )
    return LLMClientFactory(api_key=api_key, model=settings.openai_model)


async def get_llm_client(
    factory: Annotated[LLMClientFactory, Depends(get_llm_client_factory)],
) -> AsyncIterator[LLMClient]:
    llm_client = factory.create()
    try:
        yield llm_client
    finally:
        await llm_client.close()
