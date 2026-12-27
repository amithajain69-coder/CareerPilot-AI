import logging
import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.analysis import ANALYSIS_SCORE_CATEGORY_KEYS
from app.core.database import SessionFactory
from app.core.exceptions import ApiError
from app.models import Analysis
from app.repositories.analyses import AnalysisRepository
from app.schemas.analysis import CategoryAssessment, ResumeAnalysisScores
from app.services.llm.client import LLMClient, LLMClientFactory, LLMResult
from app.services.resume_analyzer import ANALYSIS_PROMPT_VERSION, ResumeAnalyzer

logger = logging.getLogger("careerpilot")
ANALYSIS_TYPE = "resume_score"
ANALYSIS_FAILED_MESSAGE = "Analysis could not be completed. Please try again."


class AnalysisService:
    def __init__(self, session: AsyncSession) -> None:
        self._repository = AnalysisRepository(session)

    async def create(
        self,
        *,
        owner_id: uuid.UUID,
        resume_id: uuid.UUID,
        daily_limit: int,
        analysis_type: str = ANALYSIS_TYPE,
        job_description_id: uuid.UUID | None = None,
    ) -> Analysis | None:
        if not await self._repository.lock_user(owner_id):
            return None
        resume = await self._repository.get_owned_resume(resume_id, owner_id)
        if resume is None:
            return None
        if job_description_id is not None:
            job_description = await self._repository.get_owned_job_description(
                job_description_id,
                owner_id,
            )
            if job_description is None:
                return None

        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        day_end = day_start + timedelta(days=1)
        count = await self._repository.count_user_analyses(
            owner_id,
            since=day_start,
            before=day_end,
        )
        if count >= daily_limit:
            raise ApiError(
                429,
                "analysis_daily_limit_exceeded",
                "The daily analysis limit has been reached. Try again tomorrow.",
            )

        analysis = Analysis(
            resume_id=resume.id,
            job_description_id=job_description_id,
            analysis_type=analysis_type,
            status="pending",
        )
        await self._repository.create(analysis)
        return analysis


async def run_analysis_task(
    *,
    analysis_id: uuid.UUID,
    session_factory: SessionFactory,
    llm_client_factory: LLMClientFactory,
    score_weights: dict[str, float],
) -> None:
    async with session_factory() as session:
        repository = AnalysisRepository(session)
        analysis = await repository.get_for_background_task(analysis_id)
        if analysis is None or analysis.status != "pending":
            return
        resume_text = analysis.resume.extracted_text
        analysis.status = "running"
        analysis.prompt_version = ANALYSIS_PROMPT_VERSION
        await session.commit()

    client: LLMClient | None = None
    result: LLMResult[ResumeAnalysisScores] | None = None
    error_message: str | None = None
    overall_score: int | None = None
    normalized_weights: dict[str, float] | None = None
    try:
        if not resume_text or not resume_text.strip():
            raise ApiError(
                422,
                "resume_text_unavailable",
                "No extractable text is available for analysis.",
            )
        client = llm_client_factory.create()
        result = await ResumeAnalyzer(client).analyze(resume_text)
        _validate_evidence(result.output, resume_text)
        overall_score, normalized_weights = calculate_overall_score(
            result.output,
            score_weights,
        )
    except ApiError as error:
        error_message = error.message
    except Exception:
        error_message = ANALYSIS_FAILED_MESSAGE
        logger.error(
            "resume analysis task failed",
            extra={
                "analysis_id": str(analysis_id),
                "error_code": "analysis_task_failed",
            },
        )
    finally:
        if client is not None:
            try:
                await client.close()
            except Exception:
                result = None
                overall_score = None
                normalized_weights = None
                error_message = error_message or ANALYSIS_FAILED_MESSAGE
                logger.error(
                    "resume analysis client cleanup failed",
                    extra={
                        "analysis_id": str(analysis_id),
                        "error_code": "analysis_client_cleanup_failed",
                    },
                )

    async with session_factory() as session:
        repository = AnalysisRepository(session)
        if error_message is not None:
            await repository.fail(
                analysis_id,
                error_message=error_message,
                prompt_version=ANALYSIS_PROMPT_VERSION,
            )
        elif (
            result is not None
            and overall_score is not None
            and normalized_weights is not None
        ):
            await repository.complete(
                analysis_id,
                result_json={
                    "overall_score": overall_score,
                    "weights": normalized_weights,
                    "categories": result.output.model_dump(mode="json"),
                },
                model=result.model,
                prompt_version=result.prompt_version,
            )
        else:
            raise RuntimeError("Analysis task completed without a result or error")


def calculate_overall_score(
    scores: ResumeAnalysisScores,
    weights: dict[str, float],
) -> tuple[int, dict[str, float]]:
    if set(weights) != set(ANALYSIS_SCORE_CATEGORY_KEYS):
        raise ValueError("Every score category must have a configured weight")
    if any(not math.isfinite(weight) or weight < 0 for weight in weights.values()):
        raise ValueError("Analysis score weights must be finite and non-negative")
    try:
        total_weight = math.fsum(weights.values())
    except OverflowError as error:
        raise ValueError("Analysis score weights have an invalid total") from error
    if not math.isfinite(total_weight) or total_weight <= 0:
        raise ValueError("At least one score category weight must be positive")

    decimal_weights = {
        category: Decimal(str(weights[category]))
        for category in ANALYSIS_SCORE_CATEGORY_KEYS
    }
    decimal_total = sum(decimal_weights.values(), Decimal("0"))
    normalized_weights = {
        category: float(weight / decimal_total)
        for category, weight in decimal_weights.items()
    }
    category_scores = {
        "skills": scores.skills.score,
        "experience": scores.experience.score,
        "projects": scores.projects.score,
        "education": scores.education.score,
        "achievements_and_impact": scores.achievements_and_impact.score,
        "clarity_and_formatting": scores.clarity_and_formatting.score,
    }
    weighted_score = (
        sum(
            decimal_weights[category] * Decimal(category_scores[category])
            for category in ANALYSIS_SCORE_CATEGORY_KEYS
        )
        / decimal_total
    )
    overall_score = int(weighted_score.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return overall_score, normalized_weights


def _validate_evidence(scores: ResumeAnalysisScores, resume_text: str) -> None:
    assessments: tuple[CategoryAssessment, ...] = (
        scores.skills,
        scores.experience,
        scores.projects,
        scores.education,
        scores.achievements_and_impact,
        scores.clarity_and_formatting,
    )
    if any(
        not quote or quote not in resume_text
        for assessment in assessments
        for quote in assessment.evidence
    ):
        raise ApiError(
            502,
            "analysis_invalid_evidence",
            "The AI returned evidence that could not be verified in the resume.",
        )
