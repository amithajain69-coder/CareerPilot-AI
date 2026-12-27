from app.core.analysis import ANALYSIS_SCORE_CATEGORY_KEYS
from app.schemas.analysis import ResumeAnalysisScores
from scripts.evaluate_resume_quality import CASES, _evaluate_case


def _scores(
    *,
    overrides: dict[str, dict[str, object]] | None = None,
) -> ResumeAnalysisScores:
    categories: dict[str, object] = {
        category: {
            "score": CASES[0].baseline[category],
            "evidence": [],
            "improvements": ["Add evidence if available."],
        }
        for category in ANALYSIS_SCORE_CATEGORY_KEYS
    }
    categories.update(overrides or {})
    return ResumeAnalysisScores.model_validate(categories)


def test_evaluation_passes_scores_within_baseline_tolerance() -> None:
    result, regressed = _evaluate_case(CASES[0], _scores())

    assert regressed is False
    assert result["drifted_categories"] == []
    assert result["unsupported_evidence"] == []


def test_evaluation_detects_score_drift_and_invented_evidence() -> None:
    scores = _scores(
        overrides={
            "skills": {
                "score": CASES[0].baseline["skills"] - 21,
                "evidence": ["Invented Rust certification"],
                "improvements": ["Add evidence if available."],
            }
        }
    )

    result, regressed = _evaluate_case(CASES[0], scores)

    assert regressed is True
    assert result["drifted_categories"] == ["skills"]
    assert result["unsupported_evidence"] == [
        {"category": "skills", "evidence": "Invented Rust certification"}
    ]
