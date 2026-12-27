import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar, cast

from openai import (
    APIConnectionError,
    APIResponseValidationError,
    APITimeoutError,
    AsyncOpenAI,
    InternalServerError,
    OpenAIError,
    RateLimitError,
)
from pydantic import BaseModel, ValidationError

from app.services.llm.errors import (
    LLMInputTooLargeError,
    LLMInvalidOutputError,
    LLMProviderError,
    LLMRefusalError,
)

logger = logging.getLogger("careerpilot")

MAX_LLM_INPUT_CHARACTERS = 50_000
LLM_MAX_OUTPUT_TOKENS = 4_000
LLM_TIMEOUT_SECONDS = 30.0
LLM_MAX_RETRIES = 2
LLM_RETRY_BACKOFF_SECONDS = 0.25

T = TypeVar("T", bound=BaseModel)
T_co = TypeVar("T_co", bound=BaseModel, covariant=True)


class ResponseUsage(Protocol):
    @property
    def input_tokens(self) -> int: ...

    @property
    def output_tokens(self) -> int: ...


class ParsedResponse(Protocol[T_co]):
    @property
    def output_parsed(self) -> T_co | None: ...

    @property
    def output(self) -> Sequence[BaseModel]: ...

    @property
    def usage(self) -> ResponseUsage | None: ...


class ResponsesAPI(Protocol):
    async def parse(
        self,
        *,
        model: str,
        input: list[dict[str, str]],
        text_format: type[T],
        max_output_tokens: int,
    ) -> ParsedResponse[T]: ...


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    output: T
    model: str
    prompt_version: str
    usage: LLMUsage


class LLMClient:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        responses: ResponsesAPI | None = None,
    ) -> None:
        self._model = model
        self._openai_client: AsyncOpenAI | None = None
        if responses is None:
            self._openai_client = AsyncOpenAI(
                api_key=api_key,
                timeout=LLM_TIMEOUT_SECONDS,
                max_retries=0,
            )
            self._responses = cast(
                ResponsesAPI,
                self._openai_client.responses,
            )
        else:
            self._responses = responses

    async def close(self) -> None:
        if self._openai_client is not None:
            await self._openai_client.close()

    async def generate_structured(
        self,
        *,
        response_model: type[T],
        prompt_version: str,
        system_prompt: str,
        user_prompt: str,
    ) -> LLMResult[T]:
        if len(system_prompt) + len(user_prompt) > MAX_LLM_INPUT_CHARACTERS:
            raise LLMInputTooLargeError()

        response: ParsedResponse[T] | None = None
        for attempt in range(LLM_MAX_RETRIES + 1):
            try:
                response = await self._responses.parse(
                    model=self._model,
                    input=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    text_format=response_model,
                    max_output_tokens=LLM_MAX_OUTPUT_TOKENS,
                )
                break
            except (
                APIConnectionError,
                APITimeoutError,
                RateLimitError,
                InternalServerError,
            ) as error:
                if attempt == LLM_MAX_RETRIES:
                    raise LLMProviderError(unavailable=True) from error
                await asyncio.sleep(LLM_RETRY_BACKOFF_SECONDS * (2**attempt))
            except (ValidationError, APIResponseValidationError) as error:
                raise LLMInvalidOutputError() from error
            except OpenAIError as error:
                raise LLMProviderError() from error

        if response is None:
            raise LLMProviderError(unavailable=True)
        if _contains_refusal(response.output):
            raise LLMRefusalError()
        if response.output_parsed is None:
            raise LLMInvalidOutputError()
        try:
            output = response_model.model_validate(response.output_parsed)
        except ValidationError as error:
            raise LLMInvalidOutputError() from error

        usage = LLMUsage(
            input_tokens=(
                response.usage.input_tokens if response.usage is not None else None
            ),
            output_tokens=(
                response.usage.output_tokens if response.usage is not None else None
            ),
        )
        logger.info(
            "structured LLM response completed",
            extra={
                "model": self._model,
                "prompt_version": prompt_version,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
            },
        )
        return LLMResult(
            output=output,
            model=self._model,
            prompt_version=prompt_version,
            usage=usage,
        )


@dataclass(frozen=True)
class LLMClientFactory:
    api_key: str
    model: str
    responses: ResponsesAPI | None = None

    def create(self) -> LLMClient:
        return LLMClient(
            api_key=self.api_key,
            model=self.model,
            responses=self.responses,
        )


def _contains_refusal(output: Sequence[BaseModel]) -> bool:
    for item in output:
        item_data = item.model_dump()
        if item_data.get("type") != "message":
            continue
        content = item_data.get("content")
        if not isinstance(content, list):
            continue
        for content_item in content:
            if isinstance(content_item, dict) and content_item.get("type") == "refusal":
                return True
    return False
