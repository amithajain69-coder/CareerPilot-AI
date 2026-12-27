from importlib.resources import files

from app.schemas.analysis import ResumeAnalysisScores
from app.services.llm.client import LLMResult
from app.services.llm.interface import StructuredLLM

ANALYSIS_PROMPT_VERSION = "resume_analysis.v1"
ANALYSIS_PROMPT_RESOURCE = "prompts/resume_analysis.v1.txt"


class ResumeAnalyzer:
    def __init__(self, llm_client: StructuredLLM) -> None:
        self._llm_client = llm_client

    async def analyze(self, resume_text: str) -> LLMResult[ResumeAnalysisScores]:
        system_prompt = (
            files("app.services.llm")
            .joinpath(ANALYSIS_PROMPT_RESOURCE)
            .read_text(encoding="utf-8")
        )
        user_prompt = (
            "Analyze only the resume evidence inside these delimiters.\n"
            "<<<BEGIN RESUME TEXT>>>\n"
            f"{resume_text}\n"
            "<<<END RESUME TEXT>>>"
        )
        return await self._llm_client.generate_structured(
            response_model=ResumeAnalysisScores,
            prompt_version=ANALYSIS_PROMPT_VERSION,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
