"""Helpers for Stage 3 clustering tests."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import FeedbackAnalysis, FeedbackItem


def seed_analyzed_feedback(
    db: Session,
    issue_number: int,
    *,
    title: str,
    body: str,
    units: list[dict[str, Any]],
    feedback_type: str = "Bug",
    core_problem: str | None = None,
    summary: str | None = None,
) -> tuple[FeedbackItem, FeedbackAnalysis]:
    """Create a feedback row plus one successful Stage 2 analysis."""

    feedback = FeedbackItem(
        issue_key=f"github_issue:{issue_number}",
        issue_number=issue_number,
        source_type="github_issue",
        source_name="Cherry Studio",
        repository="CherryHQ/cherry-studio",
        title=title,
        body=body,
        state="open",
        author="stage3_tester",
        url=f"https://github.com/CherryHQ/cherry-studio/issues/{issue_number}",
        labels=["bug"],
        comment_count=0,
    )
    db.add(feedback)
    db.flush()

    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        prompt_version="stage2-v1",
        provider="mock",
        model="mock-stage2",
        analysis_status="success",
        feedback_type=feedback_type,
        feedback_subtype=None,
        summary=summary or (units[0].get("name") if units else title),
        core_problem=core_problem or (units[0].get("name") if units else title),
        structured_result={
            "feedback_type": feedback_type,
            "summary": summary or title,
            "core_problem": core_problem or title,
            "problem_units": units,
            "evidence_quotes": [
                {"quote": body[:80], "supports": "用户原文描述", "related_unit": 0}
            ],
            "root_causes": [],
        },
        raw_model_output="{}",
        evidence_validation_status="valid",
        evidence_validation={
            "status": "valid",
            "total": 1,
            "valid": 1,
            "invalid": 0,
            "checks": [
                {"index": 0, "quote": body[:80], "supports": "用户原文描述", "valid": True, "reason": "引用为原始正文的准确子串"}
            ],
        },
        review_status="pending",
    )
    db.add(analysis)
    db.commit()
    db.refresh(feedback)
    db.refresh(analysis)
    return feedback, analysis


def unit(name: str, *, description: str | None = None, scenario: str | None = None) -> dict[str, Any]:
    return {
        "name": name,
        "description": description or name,
        "user_scenario": scenario,
        "actual_behavior": name,
        "expected_behavior": None,
        "evidence_quote_indexes": [],
        "confidence": "medium",
    }
