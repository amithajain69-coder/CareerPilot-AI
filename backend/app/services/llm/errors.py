from app.core.exceptions import ApiError


class LLMInputTooLargeError(ApiError):
    def __init__(self) -> None:
        super().__init__(
            413,
            "llm_input_too_large",
            "The document text exceeds the supported AI input limit.",
        )


class LLMRefusalError(ApiError):
    def __init__(self) -> None:
        super().__init__(
            422,
            "llm_refusal",
            "The AI service refused to process this document.",
        )


class LLMInvalidOutputError(ApiError):
    def __init__(self) -> None:
        super().__init__(
            502,
            "llm_invalid_output",
            "The AI service returned output that did not match the required schema.",
        )


class LLMProviderError(ApiError):
    def __init__(self, *, unavailable: bool = False) -> None:
        if unavailable:
            super().__init__(
                503,
                "llm_unavailable",
                "The AI service is temporarily unavailable. Please try again.",
            )
        else:
            super().__init__(
                502,
                "llm_provider_error",
                "The AI service could not process this request.",
            )
