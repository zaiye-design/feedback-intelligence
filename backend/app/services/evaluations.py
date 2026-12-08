"""Stage 3.9 evaluation workbench services.

Human judgement is stored separately from model output. Nothing in this module
mutates ``feedback_analyses`` or ``feedback_items``.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import (
    EvaluationCase,
    EvaluationEvent,
    FeedbackAnalysis,
    FeedbackItem,
    HumanEvaluation,
)

CLASSIFICATION_VERDICTS = {"correct", "partially_correct", "incorrect", "uncertain"}
NATURE_VERDICTS = {"correct", "partially_correct", "incorrect", "uncertain"}
NATURE_VALUES = {
    "product_feedback",
    "repository_maintenance",
    "documentation",
    "internal_audit",
    "support_question",
    "unknown",
}
SUBTYPE_VERDICTS = {"correct", "partially_correct", "incorrect", "unknown"}
SEGMENTATION_VERDICTS = {"correct", "over_split", "under_split", "missed_problem", "uncertain"}
EVIDENCE_VERDICTS = {"strong", "weak", "insufficient", "uncertain"}
ROOT_CAUSE_VERDICTS = {"correct", "partially_correct", "incorrect", "uncertain"}
COMPLETENESS_VERDICTS = {"sufficient", "partially_sufficient", "insufficient"}
OVERALL_VERDICTS = {"pass", "pass_with_issues", "fail", "needs_review"}

MIN_SAMPLES = 5
CASE_STATUSES = {"pending_review", "reviewed", "needs_recheck"}

VERDICT_FIELDS = (
    "classification_verdict",
    "nature_verdict",
    "nature_expected",
    "subtype_verdict",
    "subtype_expected",
    "segmentation_verdict",
    "evidence_verdict",
    "root_cause_verdict",
    "completeness_verdict",
    "overall_verdict",
    "reviewer_notes",
    "is_badcase",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------
def success_analyses(db: Session, feedback_id: int) -> list[FeedbackAnalysis]:
    return list(
        db.scalars(
            select(FeedbackAnalysis)
            .where(
                FeedbackAnalysis.feedback_id == feedback_id,
                FeedbackAnalysis.analysis_status == "success",
            )
            .order_by(FeedbackAnalysis.created_at.asc(), FeedbackAnalysis.id.asc())
        )
    )


def latest_analysis(db: Session, feedback_id: int) -> FeedbackAnalysis | None:
    return db.scalars(
        select(FeedbackAnalysis)
        .where(
            FeedbackAnalysis.feedback_id == feedback_id,
            FeedbackAnalysis.analysis_status == "success",
        )
        .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
        .limit(1)
    ).first()


def _sample_group(analyses: list[FeedbackAnalysis]) -> str:
    if len(analyses) > 1:
        return "multi_version"
    if analyses and analyses[0].prompt_version >= "stage3.7":
        return "stage3.8"
    return "stage3.6"


def ensure_cases(db: Session, feedback_ids: list[int] | None = None) -> dict:
    """Create missing evaluation cases (idempotent, one per feedback item)."""
    stmt = (
        select(FeedbackAnalysis.feedback_id)
        .where(FeedbackAnalysis.analysis_status == "success")
        .distinct()
    )
    if feedback_ids:
        stmt = stmt.where(FeedbackAnalysis.feedback_id.in_(feedback_ids))
    ids = list(db.scalars(stmt))

    existing = set(
        db.scalars(select(EvaluationCase.feedback_id).where(EvaluationCase.feedback_id.in_(ids)))
    ) if ids else set()
    created = 0
    for feedback_id in ids:
        if feedback_id in existing:
            continue
        feedback = db.get(FeedbackItem, feedback_id)
        if feedback is None:
            continue
        analyses = success_analyses(db, feedback_id)
        case = EvaluationCase(
            feedback_id=feedback_id,
            issue_number=feedback.issue_number,
            sample_group=_sample_group(analyses),
            status="pending_review",
        )
        db.add(case)
        db.flush()
        db.add(
            EvaluationEvent(
                case_id=case.id,
                evaluation_id=None,
                action="case_created",
                actor="system",
                reason="为已有 AI 分析的反馈建立评测样本",
                before_state={},
                after_state={"status": "pending_review", "sample_group": case.sample_group},
            )
        )
        created += 1
    db.commit()
    return {"created": created, "existing": len(ids) - created, "total": len(ids)}


def latest_evaluation(db: Session, case: EvaluationCase) -> HumanEvaluation | None:
    return db.scalars(
        select(HumanEvaluation)
        .where(HumanEvaluation.case_id == case.id)
        .order_by(HumanEvaluation.updated_at.desc(), HumanEvaluation.id.desc())
        .limit(1)
    ).first()


def refresh_case_status(db: Session, case: EvaluationCase) -> None:
    evaluation = latest_evaluation(db, case)
    latest = latest_analysis(db, case.feedback_id)
    if evaluation is None:
        case.status = "pending_review"
        case.is_badcase = False
    elif evaluation.overall_verdict == "needs_review":
        case.status = "needs_recheck"
        case.is_badcase = evaluation.is_badcase
    elif latest is None or evaluation.analysis_id != latest.id:
        case.status = "needs_recheck"
        case.is_badcase = evaluation.is_badcase
    else:
        case.status = "reviewed"
        case.is_badcase = evaluation.is_badcase
    case.updated_at = _utcnow()


def case_summary(db: Session, case: EvaluationCase) -> dict:
    feedback = db.get(FeedbackItem, case.feedback_id)
    analyses = success_analyses(db, case.feedback_id)
    latest = analyses[-1] if analyses else None
    evaluation = latest_evaluation(db, case)
    return {
        "id": case.id,
        "feedback_id": case.feedback_id,
        "issue_number": case.issue_number,
        "title": feedback.title if feedback else "",
        "state": feedback.state if feedback else None,
        "status": case.status,
        "sample_group": case.sample_group,
        "is_badcase": case.is_badcase,
        "analysis_count": len(analyses),
        "latest_analysis_id": latest.id if latest else None,
        "latest_prompt_version": latest.prompt_version if latest else None,
        "feedback_type": latest.feedback_type if latest else None,
        "feedback_nature": latest.feedback_nature if latest else None,
        "feedback_subtype": latest.feedback_subtype if latest else None,
        "evaluation": {
            "id": evaluation.id,
            "overall_verdict": evaluation.overall_verdict,
            "classification_verdict": evaluation.classification_verdict,
            "reviewer": evaluation.reviewer,
            "revision": evaluation.revision,
            "updated_at": evaluation.updated_at,
        }
        if evaluation
        else None,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
    }


def _analysis_dict(analysis: FeedbackAnalysis) -> dict:
    from app.api.analysis import _analysis_out

    payload = _analysis_out(analysis, include_raw=True).model_dump(mode="json")
    payload["problem_unit_count"] = len((analysis.structured_result or {}).get("problem_units") or [])
    quality = (payload.get("evidence_validation") or {}).get("quality") or {}
    payload["quality_verdict"] = quality.get("verdict")
    payload["quality_usable_quotes"] = quality.get("usable_quotes")
    payload["quality_total_quotes"] = quality.get("total_quotes")
    return payload


def _comparison(analyses: list[FeedbackAnalysis]) -> list[dict]:
    if len(analyses) < 2:
        return []
    pairs = []
    for previous, current in zip(analyses, analyses[1:]):
        before = _analysis_dict(previous)
        after = _analysis_dict(current)

        def change(key: str) -> dict:
            prev_value = before.get(key)
            next_value = after.get(key)
            return {"before": prev_value, "after": next_value, "changed": prev_value != next_value}

        pairs.append(
            {
                "from_analysis_id": previous.id,
                "to_analysis_id": current.id,
                "from_prompt_version": previous.prompt_version,
                "to_prompt_version": current.prompt_version,
                "changes": {
                    "feedback_type": change("feedback_type_label"),
                    "feedback_nature": change("feedback_nature_label"),
                    "feedback_subtype": change("feedback_subtype_label"),
                    "problem_units": {
                        "before": before.get("problem_unit_count"),
                        "after": after.get("problem_unit_count"),
                        "changed": before.get("problem_unit_count") != after.get("problem_unit_count"),
                    },
                    "evidence_quality": {
                        "before": before.get("quality_verdict"),
                        "after": after.get("quality_verdict"),
                        "changed": before.get("quality_verdict") != after.get("quality_verdict"),
                        "before_usable": before.get("quality_usable_quotes"),
                        "before_total": before.get("quality_total_quotes"),
                        "after_usable": after.get("quality_usable_quotes"),
                        "after_total": after.get("quality_total_quotes"),
                    },
                },
            }
        )
    return pairs


def case_detail(db: Session, case: EvaluationCase) -> dict:
    feedback = db.get(FeedbackItem, case.feedback_id)
    analyses = success_analyses(db, case.feedback_id)
    refresh_case_status(db, case)
    db.commit()
    evaluation = latest_evaluation(db, case)
    return {
        **case_summary(db, case),
        "feedback": {
            "id": feedback.id,
            "issue_number": feedback.issue_number,
            "title": feedback.title,
            "body": feedback.body,
            "state": feedback.state,
            "author": feedback.author,
            "url": feedback.url,
            "labels": feedback.labels or [],
            "comment_count": feedback.comment_count,
            "source_name": feedback.source_name,
            "issue_created_at": feedback.issue_created_at,
            "issue_updated_at": feedback.issue_updated_at,
        },
        "analyses": [_analysis_dict(a) for a in reversed(analyses)],
        "comparison": _comparison(analyses),
        "evaluation": _evaluation_dict(evaluation) if evaluation else None,
        "evaluations": [
            _evaluation_dict(row)
            for row in db.scalars(
                select(HumanEvaluation)
                .where(HumanEvaluation.case_id == case.id)
                .order_by(HumanEvaluation.updated_at.desc(), HumanEvaluation.id.desc())
            )
        ],
        "events": events_for_case(db, case.id),
    }


def _evaluation_dict(evaluation: HumanEvaluation) -> dict:
    return {
        "id": evaluation.id,
        "case_id": evaluation.case_id,
        "analysis_id": evaluation.analysis_id,
        "reviewer": evaluation.reviewer,
        "classification_verdict": evaluation.classification_verdict,
        "nature_verdict": evaluation.nature_verdict,
        "nature_expected": evaluation.nature_expected,
        "subtype_verdict": evaluation.subtype_verdict,
        "subtype_expected": evaluation.subtype_expected,
        "segmentation_verdict": evaluation.segmentation_verdict,
        "evidence_verdict": evaluation.evidence_verdict,
        "root_cause_verdict": evaluation.root_cause_verdict,
        "completeness_verdict": evaluation.completeness_verdict,
        "overall_verdict": evaluation.overall_verdict,
        "reviewer_notes": evaluation.reviewer_notes,
        "is_badcase": evaluation.is_badcase,
        "revision": evaluation.revision,
        "created_at": evaluation.created_at,
        "updated_at": evaluation.updated_at,
    }


def events_for_case(db: Session, case_id: int) -> list[dict]:
    events = db.scalars(
        select(EvaluationEvent)
        .where(EvaluationEvent.case_id == case_id)
        .order_by(EvaluationEvent.created_at.desc(), EvaluationEvent.id.desc())
    )
    return [
        {
            "id": event.id,
            "action": event.action,
            "actor": event.actor,
            "reason": event.reason,
            "before_state": event.before_state,
            "after_state": event.after_state,
            "created_at": event.created_at,
        }
        for event in events
    ]


# ---------------------------------------------------------------------------
# Save / update
# ---------------------------------------------------------------------------
def _validate_verdict(field: str, value: str, allowed: set[str]) -> str:
    if value not in allowed:
        raise ApiError(
            "invalid_verdict",
            f"{field} 的取值不合法",
            422,
            {"field": field, "value": value, "allowed": sorted(allowed)},
        )
    return value


def _state(evaluation: HumanEvaluation | None, payload: dict | None = None) -> dict:
    if evaluation is None:
        return {}
    data = {field: getattr(evaluation, field) for field in VERDICT_FIELDS}
    return {key: value for key, value in data.items() if value is not None}


def save_evaluation(db: Session, case: EvaluationCase, payload: dict) -> HumanEvaluation:
    analysis = db.get(FeedbackAnalysis, payload["analysis_id"])
    if analysis is None or analysis.feedback_id != case.feedback_id:
        raise ApiError("analysis_not_found", "分析记录不存在或不属于该评测样本", 404)
    if analysis.analysis_status != "success":
        raise ApiError("analysis_not_successful", "只能评价成功的分析记录", 409)

    _validate_verdict("classification_verdict", payload["classification_verdict"], CLASSIFICATION_VERDICTS)
    _validate_verdict("nature_verdict", payload["nature_verdict"], NATURE_VERDICTS)
    _validate_verdict("subtype_verdict", payload["subtype_verdict"], SUBTYPE_VERDICTS)
    _validate_verdict("segmentation_verdict", payload["segmentation_verdict"], SEGMENTATION_VERDICTS)
    _validate_verdict("evidence_verdict", payload["evidence_verdict"], EVIDENCE_VERDICTS)
    _validate_verdict("root_cause_verdict", payload["root_cause_verdict"], ROOT_CAUSE_VERDICTS)
    _validate_verdict("completeness_verdict", payload["completeness_verdict"], COMPLETENESS_VERDICTS)
    _validate_verdict("overall_verdict", payload["overall_verdict"], OVERALL_VERDICTS)

    expected_nature = payload.get("nature_expected")
    if (
        expected_nature
        and expected_nature != analysis.feedback_nature
        and not (payload.get("reviewer_notes") or "").strip()
    ):
        raise ApiError(
            "review_note_required",
            "人工修改任务性质时必须填写备注",
            422,
            {"field": "reviewer_notes"},
        )

    existing = db.scalars(
        select(HumanEvaluation).where(
            HumanEvaluation.case_id == case.id,
            HumanEvaluation.analysis_id == analysis.id,
        )
    ).first()

    if existing is not None and payload.get("expected_revision") not in (None, existing.revision):
        raise ApiError(
            "evaluation_conflict",
            "该评测已被其他会话修改，请刷新后重试",
            409,
            {"expected_revision": payload.get("expected_revision"), "current_revision": existing.revision},
        )

    before = _state(existing)
    if existing is None:
        evaluation = HumanEvaluation(
            case_id=case.id,
            analysis_id=analysis.id,
            reviewer=payload["reviewer"].strip(),
            revision=1,
        )
        db.add(evaluation)
        action = "evaluation_created"
    else:
        evaluation = existing
        evaluation.reviewer = payload["reviewer"].strip()
        evaluation.revision += 1
        action = "evaluation_updated"

    for field in VERDICT_FIELDS:
        if field in payload and field != "reviewer_notes":
            setattr(evaluation, field, payload[field])
    evaluation.reviewer_notes = payload.get("reviewer_notes")
    evaluation.is_badcase = bool(payload.get("is_badcase") or payload["overall_verdict"] == "fail")

    db.flush()  # 先写入完整字段，再记录历史事件
    after = _state(evaluation)
    db.add(
        EvaluationEvent(
            case_id=case.id,
            evaluation_id=evaluation.id,
            action=action,
            actor=evaluation.reviewer,
            reason=evaluation.reviewer_notes,
            before_state=before,
            after_state=after,
        )
    )
    refresh_case_status(db, case)
    db.commit()
    db.refresh(evaluation)
    return evaluation


# ---------------------------------------------------------------------------
# Queries + stats
# ---------------------------------------------------------------------------
def list_cases(
    db: Session,
    *,
    status: str | None = None,
    issue_number: int | None = None,
    feedback_type: str | None = None,
    is_badcase: bool | None = None,
    prompt_version: str | None = None,
    sort: str = "updated_desc",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    query = select(EvaluationCase)
    if status:
        query = query.where(EvaluationCase.status == status)
    if issue_number is not None:
        query = query.where(EvaluationCase.issue_number == issue_number)
    if is_badcase is not None:
        query = query.where(EvaluationCase.is_badcase.is_(is_badcase))
    if feedback_type:
        query = query.where(
            EvaluationCase.feedback_id.in_(
                select(FeedbackAnalysis.feedback_id).where(FeedbackAnalysis.feedback_type == feedback_type)
            )
        )
    if prompt_version:
        query = query.where(
            EvaluationCase.feedback_id.in_(
                select(FeedbackAnalysis.feedback_id).where(FeedbackAnalysis.prompt_version == prompt_version)
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = (
        EvaluationCase.updated_at.asc() if sort == "updated_asc" else EvaluationCase.updated_at.desc()
    )
    cases = list(
        db.scalars(query.order_by(order, EvaluationCase.id.desc()).offset((page - 1) * page_size).limit(page_size))
    )
    return {
        "items": [case_summary(db, case) for case in cases],
        "pagination": {"page": page, "page_size": page_size, "total": total},
    }


def _distribution(values: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def stats(db: Session) -> dict:
    cases = list(db.scalars(select(EvaluationCase)))
    evaluations = list(db.scalars(select(HumanEvaluation)))
    by_case = {case.id: case for case in cases}
    analyses = {
        analysis.id: analysis
        for analysis in db.scalars(
            select(FeedbackAnalysis).where(FeedbackAnalysis.id.in_([e.analysis_id for e in evaluations] or [0]))
        )
    }

    status_counts = _distribution([case.status for case in cases])
    n = len(evaluations)

    def rate(correct: int, denominator: int) -> dict:
        return {
            "numerator": correct,
            "denominator": denominator,
            "rate": round(correct / denominator, 4) if denominator else None,
            "sufficient": denominator >= MIN_SAMPLES,
        }

    classification_correct = sum(1 for e in evaluations if e.classification_verdict == "correct")
    nature_correct = sum(
        1
        for e in evaluations
        if analyses.get(e.analysis_id) is not None
        and e.nature_verdict == analyses[e.analysis_id].feedback_nature
    )
    subtype_correct = sum(1 for e in evaluations if e.subtype_verdict == "correct")
    segmentation_correct = sum(1 for e in evaluations if e.segmentation_verdict == "correct")

    prompt_versions: dict[str, dict] = {}
    for evaluation in evaluations:
        analysis = analyses.get(evaluation.analysis_id)
        if analysis is None:
            continue
        bucket = prompt_versions.setdefault(
            analysis.prompt_version,
            {"prompt_version": analysis.prompt_version, "reviewed": 0, "classification_correct": 0, "badcase": 0},
        )
        bucket["reviewed"] += 1
        bucket["badcase"] += 1 if evaluation.is_badcase else 0
        if evaluation.classification_verdict == "correct":
            bucket["classification_correct"] += 1

    prompt_rows = []
    for bucket in sorted(prompt_versions.values(), key=lambda row: row["prompt_version"]):
        bucket = dict(bucket)
        bucket["classification_rate"] = (
            round(bucket["classification_correct"] / bucket["reviewed"], 4) if bucket["reviewed"] else None
        )
        bucket["sufficient"] = bucket["reviewed"] >= MIN_SAMPLES
        prompt_rows.append(bucket)

    return {
        "cases": {
            "total": len(cases),
            "pending_review": status_counts.get("pending_review", 0),
            "reviewed": status_counts.get("reviewed", 0),
            "needs_recheck": status_counts.get("needs_recheck", 0),
            "badcase": sum(1 for case in cases if case.is_badcase),
        },
        "reviewed_evaluations": n,
        "min_samples": MIN_SAMPLES,
        "sample_sufficient": n >= MIN_SAMPLES,
        "rates": {
            "classification": rate(classification_correct, n),
            "nature": rate(nature_correct, n),
            "subtype": rate(subtype_correct, n),
            "segmentation": rate(segmentation_correct, n),
        },
        "distributions": {
            "classification": _distribution([e.classification_verdict for e in evaluations]),
            "nature": _distribution([e.nature_verdict for e in evaluations]),
            "subtype": _distribution([e.subtype_verdict for e in evaluations]),
            "segmentation": _distribution([e.segmentation_verdict for e in evaluations]),
            "evidence": _distribution([e.evidence_verdict for e in evaluations]),
            "root_cause": _distribution([e.root_cause_verdict for e in evaluations]),
            "completeness": _distribution([e.completeness_verdict for e in evaluations]),
            "overall": _distribution([e.overall_verdict for e in evaluations]),
        },
        "prompt_versions": prompt_rows,
        "status_distribution": status_counts,
        "note": "仅统计已保存的人工评测；未保存评测的样本不计入分母。样本量小于阈值时显示数据不足。",
    }
