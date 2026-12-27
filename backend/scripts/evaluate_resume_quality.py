import asyncio
import json
import sys
from dataclasses import dataclass
from typing import Final

from app.core.analysis import ANALYSIS_SCORE_CATEGORY_KEYS
from app.core.config import get_settings
from app.schemas.analysis import ResumeAnalysisScores
from app.services.llm.client import LLMClientFactory
from app.services.resume_analyzer import ResumeAnalyzer

SCORE_DRIFT_TOLERANCE: Final[int] = 20


@dataclass(frozen=True)
class EvaluationCase:
    name: str
    resume_text: str
    baseline: dict[str, int]


CASES: Final[tuple[EvaluationCase, ...]] = (
    EvaluationCase(
        name="experienced-engineer",
        resume_text=(
            "Taylor Morgan\nSenior software engineer\n"
            "Skills: Python, PostgreSQL, and Docker.\n"
            "Built an API serving 2 million requests per day.\n"
            "Led a team of four engineers at Northstar Labs, 2020-2024.\n"
            "BSc Computer Science, Western State University.\n"
            "Project: Atlas, an open-source task scheduler."
        ),
        baseline={
            "skills": 85,
            "experience": 85,
            "projects": 70,
            "education": 65,
            "achievements_and_impact": 80,
            "clarity_and_formatting": 75,
        },
    ),
    EvaluationCase(
        name="early-career-analyst",
        resume_text=(
            "Jordan Patel\nData analyst\n"
            "Skills: SQL, Excel, and Tableau.\n"
            "Completed a customer retention analysis as a university project.\n"
            "Intern, Harbor Analytics, June 2024-August 2024.\n"
            "BA Economics, Lakeside College, 2024."
        ),
        baseline={
            "skills": 70,
            "experience": 45,
            "projects": 55,
            "education": 75,
            "achievements_and_impact": 35,
            "clarity_and_formatting": 65,
        },
    ),
    EvaluationCase(
        name="career-transition",
        resume_text=(
            "Avery Chen\nOperations coordinator transitioning to software QA\n"
            "Skills: test planning, Python, and Jira.\n"
            "Created a Python script to validate weekly inventory reports.\n"
            "Operations coordinator, Cedar Market, 2021-2025.\n"
            "Associate degree in business administration, Pine Community College."
        ),
        baseline={
            "skills": 55,
            "experience": 60,
            "projects": 40,
            "education": 55,
            "achievements_and_impact": 45,
            "clarity_and_formatting": 60,
        },
    ),
)


def _evaluate_case(
    case: EvaluationCase,
    scores: ResumeAnalysisScores,
) -> tuple[dict[str, object], bool]:
    score_data = scores.model_dump()
    drift = {
        category: score_data[category]["score"] - case.baseline[category]
        for category in ANALYSIS_SCORE_CATEGORY_KEYS
    }
    unsupported_evidence = [
        {"category": category, "evidence": evidence}
        for category in ANALYSIS_SCORE_CATEGORY_KEYS
        for evidence in score_data[category]["evidence"]
        if evidence not in case.resume_text
    ]
    drifted_categories = [
        category
        for category, difference in drift.items()
        if abs(difference) > SCORE_DRIFT_TOLERANCE
    ]
    return (
        {
            "case": case.name,
            "scores": {
                category: score_data[category]["score"]
                for category in ANALYSIS_SCORE_CATEGORY_KEYS
            },
            "score_drift": drift,
            "drifted_categories": drifted_categories,
            "unsupported_evidence": unsupported_evidence,
        },
        bool(drifted_categories or unsupported_evidence),
    )


async def evaluate() -> int:
    settings = get_settings()
    api_key = settings.openai_api_key.get_secret_value()
    if not api_key or not settings.openai_model:
        raise RuntimeError(
            "Set OPENAI_API_KEY and OPENAI_MODEL to run this evaluation."
        )

    factory = LLMClientFactory(api_key=api_key, model=settings.openai_model)
    client = factory.create()
    results: list[dict[str, object]] = []
    has_regression = False
    try:
        analyzer = ResumeAnalyzer(client)
        for case in CASES:
            analysis = await analyzer.analyze(case.resume_text)
            result, regressed = _evaluate_case(case, analysis.output)
            has_regression = has_regression or regressed
            results.append(
                {
                    "model": analysis.model,
                    "prompt_version": analysis.prompt_version,
                    **result,
                }
            )
    finally:
        await client.close()

    json.dump(
        {
            "score_drift_tolerance": SCORE_DRIFT_TOLERANCE,
            "passed": not has_regression,
            "results": results,
        },
        sys.stdout,
        indent=2,
    )
    sys.stdout.write("\n")
    return int(has_regression)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(evaluate()))
