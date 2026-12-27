import logging
import re
import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from importlib.resources import files
from typing import Literal

from app.core.database import SessionFactory
from app.core.exceptions import ApiError
from app.repositories.analyses import AnalysisRepository
from app.schemas.job_match import (
    ExtractedJobRequirements,
    JobMatchResult,
    JobMatchWeights,
    RequirementMatch,
)
from app.services.llm.client import LLMClient, LLMClientFactory, LLMResult
from app.services.llm.interface import StructuredLLM
from app.services.skill_normalization import normalize_skill_text

logger = logging.getLogger("careerpilot")
JOB_MATCH_ANALYSIS_TYPE = "job_match"
JOB_MATCH_PROMPT_VERSION = "job_requirements.v1"
JOB_MATCH_PROMPT_RESOURCE = "prompts/job_requirements.v1.txt"
JOB_MATCH_FAILED_MESSAGE = "Job matching could not be completed. Please try again."
REQUIRED_WEIGHT = Decimal("2")
PREFERRED_WEIGHT = Decimal("1")
STATUS_VALUES = {
    "matched": Decimal("1"),
    "partial": Decimal("0.5"),
    "missing": Decimal("0"),
}
MAX_SKILLS_PER_GROUP = 20
MAX_RESPONSIBILITIES = 12
MAX_REQUIREMENT_CHARACTERS = 200
MAX_EVIDENCE_LINES = 3
TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[+#]+)?", re.IGNORECASE)
WORD_BOUNDARY_LEFT = r"(?<![a-z0-9])"
WORD_BOUNDARY_RIGHT = r"(?![a-z0-9])"
STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "with",
        "ability",
        "experience",
        "experienced",
        "excellent",
        "good",
        "knowledge",
        "proficient",
        "proficiency",
        "skill",
        "skills",
        "strong",
        "work",
        "working",
        "year",
        "years",
    }
)


@dataclass(frozen=True)
class _ResumeLine:
    text: str
    normalized: str
    tokens: frozenset[str]


@dataclass(frozen=True)
class _ResumeEvidence:
    normalized_text: str
    tokens: frozenset[str]
    lines: tuple[_ResumeLine, ...]


class JobRequirementsAnalyzer:
    def __init__(self, llm_client: StructuredLLM) -> None:
        self._llm_client = llm_client

    async def extract(
        self,
        job_description: str,
    ) -> LLMResult[ExtractedJobRequirements]:
        system_prompt = (
            files("app.services.llm")
            .joinpath(JOB_MATCH_PROMPT_RESOURCE)
            .read_text(encoding="utf-8")
        )
        user_prompt = (
            "Extract requirements only from the text inside these delimiters.\n"
            "<<<BEGIN JOB DESCRIPTION>>>\n"
            f"{job_description}\n"
            "<<<END JOB DESCRIPTION>>>"
        )
        return await self._llm_client.generate_structured(
            response_model=ExtractedJobRequirements,
            prompt_version=JOB_MATCH_PROMPT_VERSION,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )


def match_job_requirements(
    requirements: ExtractedJobRequirements,
    resume_text: str,
) -> JobMatchResult:
    if not resume_text.strip():
        raise ApiError(
            422,
            "resume_text_unavailable",
            "No extractable text is available for job matching.",
        )

    required_skills = _clean_requirements(
        requirements.required_skills,
        limit=MAX_SKILLS_PER_GROUP,
    )
    preferred_skills = _clean_requirements(
        requirements.preferred_skills,
        limit=MAX_SKILLS_PER_GROUP,
    )
    required_keys = {_canonicalize(skill).casefold() for skill in required_skills}
    preferred_skills = [
        skill
        for skill in preferred_skills
        if _canonicalize(skill).casefold() not in required_keys
    ]
    responsibilities = _clean_requirements(
        requirements.responsibilities,
        limit=MAX_RESPONSIBILITIES,
    )
    seniority = _clean_requirement(requirements.seniority)

    if not (required_skills or preferred_skills or responsibilities or seniority):
        raise ApiError(
            422,
            "job_requirements_not_found",
            "No matching requirements could be extracted from the job description.",
        )

    resume_evidence = _index_resume_evidence(resume_text)
    matched_required = [
        _match_requirement(skill, resume_evidence, requirement_type="skill")
        for skill in required_skills
    ]
    matched_preferred = [
        _match_requirement(skill, resume_evidence, requirement_type="skill")
        for skill in preferred_skills
    ]
    matched_seniority = (
        _match_requirement(seniority, resume_evidence, requirement_type="seniority")
        if seniority
        else None
    )
    matched_responsibilities = [
        _match_requirement(
            responsibility,
            resume_evidence,
            requirement_type="responsibility",
        )
        for responsibility in responsibilities
    ]
    overall_percentage = calculate_match_percentage(
        required=(
            matched_required
            + matched_responsibilities
            + ([matched_seniority] if matched_seniority is not None else [])
        ),
        preferred=matched_preferred,
    )
    return JobMatchResult(
        overall_match_percentage=overall_percentage,
        weights=JobMatchWeights(
            required=int(REQUIRED_WEIGHT),
            preferred=int(PREFERRED_WEIGHT),
        ),
        required_skills=matched_required,
        preferred_skills=matched_preferred,
        seniority=matched_seniority,
        responsibilities=matched_responsibilities,
    )


def calculate_match_percentage(
    *,
    required: list[RequirementMatch],
    preferred: list[RequirementMatch],
) -> int:
    weighted_score = Decimal("0")
    total_weight = Decimal("0")
    for item in required:
        weighted_score += STATUS_VALUES[item.status] * REQUIRED_WEIGHT
        total_weight += REQUIRED_WEIGHT
    for item in preferred:
        weighted_score += STATUS_VALUES[item.status] * PREFERRED_WEIGHT
        total_weight += PREFERRED_WEIGHT
    if total_weight == 0:
        raise ValueError("At least one job requirement is needed to calculate a match")
    percentage = weighted_score / total_weight * Decimal("100")
    return int(percentage.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


async def run_job_match_task(
    *,
    analysis_id: uuid.UUID,
    session_factory: SessionFactory,
    llm_client_factory: LLMClientFactory,
) -> None:
    async with session_factory() as session:
        repository = AnalysisRepository(session)
        analysis = await repository.get_for_job_match_background_task(analysis_id)
        if (
            analysis is None
            or analysis.status != "pending"
            or analysis.analysis_type != JOB_MATCH_ANALYSIS_TYPE
        ):
            return
        resume_text = analysis.resume.extracted_text
        job_description_text = (
            analysis.job_description.raw_text
            if analysis.job_description is not None
            else None
        )
        analysis.status = "running"
        analysis.prompt_version = JOB_MATCH_PROMPT_VERSION
        await session.commit()

    client: LLMClient | None = None
    llm_result: LLMResult[ExtractedJobRequirements] | None = None
    match_result: JobMatchResult | None = None
    error_message: str | None = None
    try:
        if not resume_text or not resume_text.strip():
            raise ApiError(
                422,
                "resume_text_unavailable",
                "No extractable text is available for job matching.",
            )
        if not job_description_text or not job_description_text.strip():
            raise ApiError(
                422,
                "job_description_unavailable",
                "No job description text is available for matching.",
            )
        client = llm_client_factory.create()
        llm_result = await JobRequirementsAnalyzer(client).extract(job_description_text)
        match_result = match_job_requirements(llm_result.output, resume_text)
    except ApiError as error:
        error_message = error.message
    except Exception:
        error_message = JOB_MATCH_FAILED_MESSAGE
        logger.error(
            "job match task failed",
            extra={
                "analysis_id": str(analysis_id),
                "error_code": "job_match_task_failed",
            },
        )
    finally:
        if client is not None:
            try:
                await client.close()
            except Exception:
                llm_result = None
                match_result = None
                error_message = error_message or JOB_MATCH_FAILED_MESSAGE
                logger.error(
                    "job match client cleanup failed",
                    extra={
                        "analysis_id": str(analysis_id),
                        "error_code": "job_match_client_cleanup_failed",
                    },
                )

    async with session_factory() as session:
        repository = AnalysisRepository(session)
        if error_message is not None:
            await repository.fail(
                analysis_id,
                error_message=error_message,
                prompt_version=JOB_MATCH_PROMPT_VERSION,
            )
        elif llm_result is not None and match_result is not None:
            result_json: dict[str, object] = match_result.model_dump(mode="json")
            result_json["token_usage"] = {
                "input_tokens": llm_result.usage.input_tokens,
                "output_tokens": llm_result.usage.output_tokens,
            }
            await repository.complete(
                analysis_id,
                result_json=result_json,
                model=llm_result.model,
                prompt_version=llm_result.prompt_version,
            )
        else:
            raise RuntimeError("Job match task completed without a result or error")


def _clean_requirements(
    items: list[str],
    *,
    limit: int,
) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in items:
        requirement = _clean_requirement(item)
        if not requirement:
            continue
        key = _canonicalize(requirement).casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(requirement)
    if len(cleaned) > limit:
        raise ApiError(
            502,
            "job_requirements_invalid",
            "The extracted job requirements exceeded supported limits.",
        )
    return cleaned


def _clean_requirement(value: str | None) -> str:
    if value is None:
        return ""
    requirement = " ".join(value.split())
    if len(requirement) > MAX_REQUIREMENT_CHARACTERS:
        raise ApiError(
            502,
            "job_requirements_invalid",
            "An extracted job requirement was too long to analyze.",
        )
    return _canonicalize(requirement)


def _match_requirement(
    requirement: str,
    resume: _ResumeEvidence,
    *,
    requirement_type: str,
) -> RequirementMatch:
    normalized_requirement = _canonicalize(requirement).casefold()
    requirement_tokens = _meaningful_tokens(normalized_requirement)
    if _contains_phrase(resume.normalized_text, normalized_requirement):
        return RequirementMatch(
            requirement=requirement,
            status="matched",
            evidence=_find_evidence_lines(normalized_requirement, resume),
        )

    matched_tokens = requirement_tokens & resume.tokens
    if requirement_tokens:
        coverage = Decimal(len(matched_tokens)) / Decimal(len(requirement_tokens))
    else:
        coverage = Decimal("0")

    if coverage >= Decimal("0.75"):
        status: Literal["matched", "partial", "missing"] = "matched"
    elif coverage >= Decimal("0.25"):
        status = "partial"
    else:
        status = "missing"
    evidence = (
        _find_evidence_lines(
            matched_tokens,
            resume,
        )
        if matched_tokens
        else []
    )
    gap_suggestion = None
    if status != "matched":
        gap_suggestion = _build_gap_suggestion(
            requirement,
            requirement_type=requirement_type,
        )
    return RequirementMatch(
        requirement=requirement,
        status=status,
        evidence=evidence,
        gap_suggestion=gap_suggestion,
    )


def _find_evidence_lines(
    requirement: str | set[str],
    resume: _ResumeEvidence,
) -> list[str]:
    evidence: list[str] = []
    exact_phrase: str | None = None
    if isinstance(requirement, str):
        exact_phrase = requirement
        matching_tokens = _meaningful_tokens(requirement)
    else:
        matching_tokens = requirement
    for line in resume.lines:
        if exact_phrase is not None:
            found = _contains_phrase(line.normalized, exact_phrase)
        else:
            found = bool(line.tokens & matching_tokens)
        if found:
            evidence.append(_quote_excerpt(line.text, matching_tokens))
            if len(evidence) >= MAX_EVIDENCE_LINES:
                break
    return evidence


def _index_resume_evidence(resume_text: str) -> _ResumeEvidence:
    lines: list[_ResumeLine] = []
    all_tokens: set[str] = set()
    for source_line in resume_text.splitlines():
        line = source_line.strip()
        if not line:
            continue
        normalized = _canonicalize(line).casefold()
        tokens = frozenset(_meaningful_tokens(normalized))
        all_tokens.update(tokens)
        lines.append(_ResumeLine(line, normalized, tokens))
    return _ResumeEvidence(
        normalized_text="\n".join(line.normalized for line in lines),
        tokens=frozenset(all_tokens),
        lines=tuple(lines),
    )


def _quote_excerpt(line: str, matching_tokens: set[str]) -> str:
    if len(line) <= 500:
        return line
    for token_match in TOKEN_PATTERN.finditer(line):
        token = _canonicalize(token_match.group()).casefold()
        if _meaningful_tokens(token) & matching_tokens:
            start = max(0, token_match.start() - 200)
            end = min(len(line), start + 500)
            return line[start:end]
    return line[:500]


def _contains_phrase(text: str, phrase: str) -> bool:
    pattern = WORD_BOUNDARY_LEFT + re.escape(phrase) + WORD_BOUNDARY_RIGHT
    return re.search(pattern, text) is not None


def _meaningful_tokens(text: str) -> set[str]:
    tokens = {_stem(match.group()) for match in TOKEN_PATTERN.finditer(text)}
    return tokens - STOP_WORDS


def _stem(token: str) -> str:
    if token in STOP_WORDS:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("ing") and len(token) > 5:
        stem = token[:-3]
        return stem[:-1] if len(stem) > 2 and stem[-1] == stem[-2] else stem
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and len(token) > 3 and not token.endswith("ss"):
        return token[:-1]
    return token


def _canonicalize(text: str) -> str:
    return normalize_skill_text(text)


def _build_gap_suggestion(
    requirement: str,
    *,
    requirement_type: str,
) -> str:
    if requirement_type == "seniority":
        return (
            f"Complete a scoped project that demonstrates {requirement}-level "
            "ownership, then document your decisions and outcomes."
        )
    if requirement_type == "responsibility":
        return (
            f"Build a small project that demonstrates: {requirement}. "
            "Document your approach and the result."
        )
    return (
        f"Build a small project using {requirement}; document the approach and outcome."
    )
