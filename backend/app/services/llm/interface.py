from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.services.llm.client import LLMResult

T = TypeVar("T", bound=BaseModel)


class StructuredLLM(Protocol):
    async def generate_structured(
        self,
        *,
        response_model: type[T],
        prompt_version: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult[T]: ...
