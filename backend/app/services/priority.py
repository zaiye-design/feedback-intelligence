"""Stage 4 P4.2: impact, historical baseline, explainable priority.

All numbers come from the local database.  No model is called.  Missing
inputs (reach, effort, business impact, exact user counts) are disclosed and
never imputed.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    FeedbackAnalysis,
    FeedbackItem,
    ImpactObservation,
    InsightProblem,
    InsightProblemMember,
    InsightRun,
    PriorityAssessment,
)
from app.services.evidence_quality import assess_quotes
from app.services.insights import (
    EXCLUDED_ISSUES,
    SAMPLE_ISSUES,
    InsightError,
    SampleItem,
    _load_sample,
    _module_for,
)

METHOD_VERSION = "p4.2-v2"
ARTIFACT_DIR = Path(__file__).resolve().parents[3] / "artifacts" / "stage-4" / "p4.2"

MISSING_DIMENSIONS = [
    "reach（缺少可靠用户规模数据）",
    "effort（缺少开发工时数据）",
    "business_impact（缺少商业影响数据）",
    "exact_affected_users（评论数不等于用户人数）",
]

SCOPE_LABELS = {
    "workflow_blocked": ("流程阻断", 3.0),
    "core_flow_blocked": ("核心流程受阻", 2.8),
    "degraded": ("体验退化", 2.0),
    "capability_gap": ("能力缺口", 1.5),
    "local_issue": ("单点问题", 1.0),
}

LEVELS = (("P0", 85.0), ("P1", 72.0), ("P2", 60.0))


def _level(score: float) -> str:
    for name, threshold in LEVELS:
        if score >= threshold:
            return name
    return "P3"


def _severity_p42(item: SampleItem) -> float:
    """Severity from explicit signals only; '失败' alone is high, not critical."""

    text = f"{item.title}\n{item.body}".lower()
    if any(
        token in text
        for token in (
            "data loss",
            "丢失数据",
            "数据丢失",
            "数据损坏",
            "corrupt",
            "安全漏洞",
            "security",
            "无法启动",
            "cannot start",
            "destroy",
        )
    ):
        return 3.0
    if any(
        token in text
        for token in (
            "无法",
            "失败",
            "崩溃",
            "crash",
            "freeze",
            "卡死",
            "error",
            "blocked",
            "abort",
            "prevents",
        )
    ):
        return 2.5
    if item.feedback_type in {"性能问题", "Bug"}:
        return 2.0
    if item.feedback_type == "功能需求":
        return 1.5
    return 1.0


def _severity_signal(severity: float) -> str:
    if severity >= 3.0:
        return "critical"
    if severity >= 2.5:
        return "high"
    if severity >= 1.5:
        return "moderate"
    return "low"


def _scope(item: SampleItem, severity: float) -> str:
    if severity >= 3.0:
        return "workflow_blocked"
    if item.feedback_type == "性能问题":
        return "degraded"
    if item.feedback_type == "Bug":
        return "core_flow_blocked" if severity >= 2.5 else "local_issue"
    if item.feedback_type == "功能需求":
        return "capability_gap"
    if item.feedback_type == "交互体验":
        return "degraded"
    return "local_issue"


def _workaround(body: str) -> tuple[str, bool]:
    """Return (state, known).

    ``known=False`` means the report never says whether a workaround exists;
    that dimension is *not* scored (previously it silently earned 10/10).
    """

    text = (body or "").lower()
    no_workaround = (
        "no workaround",
        "没有临时",
        "无法规避",
        "无法绕过",
        "cannot work around",
        "只能等待",
        "只能等修复",
    )
    patterns = (
        "workaround",
        "临时",
        "手动",
        "回退",
        "降级",
        "绕",
        "restart",
        "reinstall",
        "downgrade",
        "手动删除",
    )
    if any(token in text for token in no_workaround):
        return "unavailable", True
    if any(token in text for token in patterns):
        return "mentioned", True
    return "unstated", False


def _month(value: datetime | None) -> str:
    return value.strftime("%Y-%m") if value else "unknown"


def _group_counts(db: Session) -> dict[int, int]:
    run = (
        db.query(InsightRun)
        .filter(InsightRun.status == "completed", InsightRun.superseded_by_run_id.is_(None))
        .order_by(InsightRun.id.desc())
        .first()
    )
    if run is None:
        return {}
    counts: dict[int, int] = {}
    for problem in (
        db.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    ):
        for number in problem.issue_numbers or []:
            try:
                counts[int(number)] = int(problem.issue_count)
            except (TypeError, ValueError):
                continue
    return counts


def _group_representatives(db: Session) -> set[int]:
    """One representative per problem receives the group-level frequency credit."""

    run = (
        db.query(InsightRun)
        .filter(InsightRun.status == "completed", InsightRun.superseded_by_run_id.is_(None))
        .order_by(InsightRun.id.desc())
        .first()
    )
    if run is None:
        return set()
    reps: set[int] = set()
    for problem in db.query(InsightProblem).filter(InsightProblem.run_id == run.id).all():
        numbers: list[int] = []
        for number in problem.issue_numbers or []:
            try:
                numbers.append(int(number))
            except (TypeError, ValueError):
                continue
        if numbers:
            reps.add(min(numbers))
    return reps


def _evidence_for(item: SampleItem) -> str | None:
    for quote in item.quotes:
        if quote.get("informative"):
            return quote["quote"]
    return item.quotes[0]["quote"] if item.quotes else None



def _confidence_parts(item: SampleItem) -> tuple[float, dict[str, float]]:
    """Evidence confidence from three explicit local signals.

    exact_match 40% + informativeness 30% + relevance/support 30%.
    ``relevance_auto`` is a lexical heuristic, never a semantic/human verdict.
    """

    exact = max(0.0, min(1.0, item.evidence_ratio))
    if not item.quotes:
        return 0.0, {
            "exact": round(exact, 3),
            "informative": 0.0,
            "acceptable": 0.0,
            "coverage": 0.0,
        }
    assessment = assess_quotes(
        [
            {
                "index": quote.get("index", 0),
                "quote": quote.get("quote", ""),
                "supports": quote.get("supports", ""),
                "valid": True,
                "related_unit": quote.get("related_unit"),
            }
            for quote in item.quotes
        ],
        core_problem=item.core_problem,
        units=item.units,
    )
    total = assessment["total"] or 1
    informative = assessment["informative_count"] / total
    acceptable = assessment["acceptable_count"] / total
    unit_count = assessment["unit_count"]
    coverage = (
        assessment["covered_units"] / unit_count if unit_count else 1.0
    )
    # Coverage is a hard support signal: quotes that never cover a problem unit
    # cannot earn a perfect confidence score even when they are verbatim.
    base = 0.4 * exact + 0.3 * informative + 0.3 * acceptable
    value = base * (0.5 + 0.5 * coverage)
    return value, {
        "exact": round(exact, 3),
        "informative": round(informative, 3),
        "acceptable": round(acceptable, 3),
        "coverage": round(coverage, 3),
    }


def _score_issue(
    item: SampleItem, group_size: int, credit_size: int
) -> tuple[float, dict[str, Any], list[str], dict[str, Any]]:
    severity = _severity_p42(item)
    scope = _scope(item, severity)
    scope_value = SCOPE_LABELS[scope][1]
    workaround, workaround_known = _workaround(item.body)
    confidence, confidence_parts = _confidence_parts(item)
    frequency = 1.0 if credit_size >= 2 else 0.6
    workaround_factor = {"mentioned": 0.3, "unavailable": 1.0}.get(workaround, 0.0)
    dimensions = {
        "severity": {
            "label": "严重程度",
            "weight": 30,
            "raw": severity,
            "max_raw": 3.0,
            "value": round(30.0 * severity / 3.0, 2),
        },
        "scope": {
            "label": "影响范围",
            "weight": 25,
            "raw": SCOPE_LABELS[scope][0],
            "max_raw": 3.0,
            "value": round(25.0 * scope_value / 3.0, 2),
        },
        "frequency": {
            "label": "样本内频次",
            "weight": 20,
            "raw": credit_size,
            "max_raw": 2,
            "value": round(20.0 * frequency, 2),
        },
        "confidence": {
            "label": "证据置信度",
            "weight": 15,
            "raw": round(confidence, 3),
            "max_raw": 1.0,
            "value": round(15.0 * confidence, 2),
        },
        "workaround": {
            "label": "规避手段",
            "weight": 10,
            "raw": {
                "mentioned": "已提及",
                "unavailable": "明确无规避",
                "unstated": "未说明",
            }[workaround],
            "max_raw": 1.0,
            "known": workaround_known,
            "value": round(10.0 * workaround_factor, 2) if workaround_known else None,
        },
    }
    known_sum = round(
        sum(part["value"] for part in dimensions.values() if part.get("value") is not None),
        2,
    )
    # Unknown dimensions are NOT imputed: score is the known lower bound and
    # the upper bound adds the full weight once the gap is closed.
    total = known_sum
    score_high = round(known_sum + (0.0 if workaround_known else 10.0), 2)
    level = _level(total)
    level_high = _level(score_high)
    tentative = level != level_high

    missing = list(MISSING_DIMENSIONS)
    if not workaround_known:
        missing.append("workaround（正文未说明规避成本，按 0 计入已知分，区间上限 +10）")
    if not item.priority_label:
        missing.append("priority_label（无 P1/P2/P3 标签）")

    rationale = [
        f"严重程度 {severity:.1f}/3（{'标题/正文含严重信号' if severity >= 2.5 else '按问题类型估计'}）。",
        f"影响范围 {SCOPE_LABELS[scope][0]}；依据问题类型与严重度，不推断真实用户规模。",
        f"样本内频次：该问题覆盖 {group_size} 个 Issue；本条按唯一 Issue 计 {credit_size} 次，同组不重复计分。",
        (
            f"证据置信度 {confidence:.0%} = 逐字匹配 {confidence_parts['exact']:.0%}×40% + "
            f"信息量 {confidence_parts['informative']:.0%}×30% + 支撑度 {confidence_parts['acceptable']:.0%}×30%；"
            f"问题单元覆盖 {confidence_parts['coverage']:.0%}（覆盖系数 0.5–1.0）"
            f"（{item.quote_valid}/{item.quote_total} 条通过逐字校验）。"
        ),
        (
            "规避手段：正文提及临时方案。"
            if workaround == "mentioned"
            else "规避手段：正文明确说明无可用规避。"
            if workaround == "unavailable"
            else "规避手段：正文未说明，未计分（区间上限 +10）。"
        ),
        f"已知分 {known_sum:.2f}，可能区间 {known_sum:.2f}–{score_high:.2f}，等级 {level}"
        + (f"（暂定，上限可能达到 {level_high}）" if tentative else "。"),
        "未使用评论数作为用户人数；Reach/Effort/商业影响缺失，未纳入评分。",
    ]
    return total, dimensions, missing, {
        "workaround": workaround,
        "scope": scope,
        "rationale": rationale,
        "score_high": score_high,
        "level_high": level_high,
        "tentative": tentative,
        "credit_size": credit_size,
    }


def compute(db: Session, force: bool = False) -> dict[str, Any]:
    existing = db.query(func.count(PriorityAssessment.id)).scalar() or 0
    if existing and not force:
        return summary(db)

    sample, missing = _load_sample(db, SAMPLE_ISSUES)
    if not sample:
        raise InsightError("没有可用的 stage3.7-v1 分析，无法计算优先级。", "insight_no_sample")
    groups = _group_counts(db)
    representatives = _group_representatives(db)
    created = {
        item.issue_number: item.issue_created_at
        for item in db.query(FeedbackItem)
        .filter(FeedbackItem.issue_number.in_([s.issue_number for s in sample]))
        .all()
    }

    db.query(PriorityAssessment).delete()
    db.query(ImpactObservation).delete()
    db.flush()

    for item in sample:
        group_size = groups.get(item.issue_number, 1)
        credit_size = group_size if item.issue_number in representatives else 1
        total, dimensions, missing_dims, extra = _score_issue(item, group_size, credit_size)
        level = _level(total)
        db.add(
            ImpactObservation(
                feedback_id=item.feedback_id,
                analysis_id=item.analysis_id,
                issue_number=item.issue_number,
                feedback_type=item.feedback_type,
                module=_module_for(item),
                severity_signal=_severity_signal(_severity_p42(item)),
                scope_signal=extra["scope"],
                workaround=extra["workaround"],
                recurrence="recurring" if group_size >= 2 else "single_issue",
                evidence_quote=_evidence_for(item),
                signals={
                    "title": item.title,
                    "priority_label": item.priority_label,
                    "evidence_ratio": round(item.evidence_ratio, 3),
                    "group_size": group_size,
                    "frequency_credit": credit_size,
                    "milestone": _month(created.get(item.issue_number)),
                    "labels": item.labels,
                },
                missing_dimensions=missing_dims,
            )
        )
        db.add(
            PriorityAssessment(
                issue_number=item.issue_number,
                feedback_id=item.feedback_id,
                analysis_id=item.analysis_id,
                priority_level=level,
                priority_level_high=extra["level_high"],
                priority_tentative=extra["tentative"],
                score=total,
                score_low=total,
                score_high=extra["score_high"],
                dimensions=dimensions,
                rationale=extra["rationale"],
                missing_dimensions=missing_dims,
                method_version=METHOD_VERSION,
            )
        )
    db.commit()
    result = summary(db)
    result["missing_issues"] = missing
    return result


def _module_of_row(item: FeedbackItem | None, analysis: FeedbackAnalysis | None) -> str:
    if item is None:
        return "其他"
    return _module_for(
        SampleItem(
            issue_number=item.issue_number,
            feedback_id=item.id,
            analysis_id=analysis.id if analysis else 0,
            title=item.title or "",
            body=item.body or "",
            state=item.state or "",
            labels=list(item.labels or []),
            feedback_type=analysis.feedback_type if analysis else "",
            subtype=analysis.feedback_subtype if analysis else "",
            nature=analysis.feedback_nature if analysis else None,
            core_problem="",
            units=[],
            quotes=[],
            quote_total=0,
            quote_valid=0,
            priority_label="",
            severity=0.0,
        )
    )


def _rank_key(row: PriorityAssessment) -> tuple:
    """Deterministic ordering: score, confidence, severity, frequency, issue."""

    dims = row.dimensions or {}
    return (
        -float(row.score),
        -float((dims.get("confidence") or {}).get("value") or 0),
        -float((dims.get("severity") or {}).get("value") or 0),
        -float((dims.get("frequency") or {}).get("value") or 0),
        row.issue_number,
    )


def _quotes_for(analysis: FeedbackAnalysis | None) -> list[str]:
    if analysis is None:
        return []
    structured = analysis.structured_result or {}
    checks = {c.get("index"): c for c in (analysis.evidence_validation or {}).get("checks") or []}
    quotes: list[str] = []
    for index, quote in enumerate(structured.get("evidence_quotes") or []):
        text = str((quote or {}).get("quote") or "").strip()
        if not text:
            continue
        check = checks.get(index)
        if check is not None and not check.get("valid"):
            continue
        quotes.append(text)
    return quotes[:3]


def _row_out(row: PriorityAssessment, item: FeedbackItem | None, analysis: FeedbackAnalysis | None) -> dict[str, Any]:
    return {
        "issue_number": row.issue_number,
        "feedback_id": row.feedback_id,
        "analysis_id": row.analysis_id,
        "title": item.title if item else "",
        "state": item.state if item else "",
        "module": _module_of_row(item, analysis),
        "feedback_type": analysis.feedback_type if analysis else "",
        "priority_level": row.priority_level,
        "priority_level_high": row.priority_level_high,
        "priority_tentative": row.priority_tentative,
        "score": row.score,
        "score_low": row.score_low,
        "score_high": row.score_high,
        "dimensions": row.dimensions,
        "review_status": analysis.review_status if analysis else "",
        "evidence_quotes": _quotes_for(analysis),
        "rationale": row.rationale,
        "missing_dimensions": row.missing_dimensions,
        "method_version": row.method_version,
        "computed_at": row.computed_at.isoformat() if row.computed_at else None,
    }


def list_assessments(
    db: Session, level: str | None, module: str | None, page: int, page_size: int
) -> dict[str, Any]:
    query = db.query(PriorityAssessment)
    if level:
        query = query.filter(PriorityAssessment.priority_level == level.upper())
    rows = sorted(query.all(), key=_rank_key)
    enriched = []
    for row in rows:
        item = db.get(FeedbackItem, row.feedback_id)
        analysis = db.get(FeedbackAnalysis, row.analysis_id)
        payload = _row_out(row, item, analysis)
        if module and _module_of_row(item, analysis) != module:
            continue
        enriched.append(payload)
    total = len(enriched)
    start = (page - 1) * page_size
    return {
        "items": enriched[start : start + page_size],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        },
    }


def summary(db: Session) -> dict[str, Any]:
    rows = db.query(PriorityAssessment).all()
    if not rows:
        raise InsightError("优先级尚未计算。", "priority_not_computed")
    levels = Counter(row.priority_level for row in rows)
    dims: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        for key, value in (row.dimensions or {}).items():
            if value.get("value") is not None:
                dims[key].append(float(value.get("value") or 0))
    top = sorted(rows, key=_rank_key)[:10]
    items = []
    for row in top:
        item = db.get(FeedbackItem, row.feedback_id)
        items.append(
            {
                "issue_number": row.issue_number,
                "title": item.title if item else "",
                "priority_level": row.priority_level,
                "priority_tentative": row.priority_tentative,
                "priority_level_high": row.priority_level_high,
                "score": row.score,
                "score_low": row.score_low,
                "score_high": row.score_high,
            }
        )
    return {
        "method_version": METHOD_VERSION,
        "total": len(rows),
        "levels": {name: levels.get(name, 0) for name in ("P0", "P1", "P2", "P3")},
        "dimension_averages": {key: round(sum(values) / len(values), 2) for key, values in dims.items()},
        "top": items,
        "tentative_count": sum(1 for row in rows if row.priority_tentative),
        "missing_dimensions": MISSING_DIMENSIONS,
        "notes": [
            "样本内评分，不是 RICE，也不含用户规模、开发工时和商业价值。",
            "评论数未被视为受影响用户数。",
            "P1/P2/P3 标签只作为输入之一，未被当作已验证的严重度。",
        ],
    }


def baseline(db: Session) -> dict[str, Any]:
    total = db.query(func.count(FeedbackItem.id)).scalar() or 0
    states = dict(
        db.query(FeedbackItem.state, func.count()).group_by(FeedbackItem.state).all()
    )
    months = dict(
        db.query(
            func.to_char(FeedbackItem.issue_created_at, "YYYY-MM"), func.count()
        )
        .group_by(func.to_char(FeedbackItem.issue_created_at, "YYYY-MM"))
        .order_by(func.to_char(FeedbackItem.issue_created_at, "YYYY-MM"))
        .all()
    )
    labels = Counter()
    for (raw,) in db.query(FeedbackItem.labels).all():
        for label in raw or []:
            labels[str(label)] += 1
    analyzed = (
        db.query(func.count(func.distinct(FeedbackAnalysis.feedback_id)))
        .filter(
            FeedbackAnalysis.analysis_status == "success",
            FeedbackAnalysis.prompt_version == "stage3.7-v1",
        )
        .scalar()
        or 0
    )
    return {
        "total_issues": total,
        "states": states,
        "months": [{"month": key, "issues": value} for key, value in months.items()],
        "labels": [
            {"label": key, "issues": value}
            for key, value in labels.most_common(12)
        ],
        "analyzed_issues": analyzed,
        "sample_issues": len(SAMPLE_ISSUES) - len(EXCLUDED_ISSUES),
        "coverage": round((len(SAMPLE_ISSUES) - len(EXCLUDED_ISSUES)) / total, 4) if total else 0,
        "notes": [
            "基线直接统计 300 条真实 Issue，与 49 条分层样本分开呈现。",
            "样本覆盖率仅代表分析覆盖，不代表统计代表性。",
            "标签为 GitHub 原始标签，未经过语义验证。",
        ],
    }


def trends(db: Session) -> dict[str, Any]:
    sample, _missing = _load_sample(db, SAMPLE_ISSUES)
    created = {
        item.issue_number: item.issue_created_at
        for item in db.query(FeedbackItem)
        .filter(FeedbackItem.issue_number.in_([s.issue_number for s in sample]))
        .all()
    }
    monthly: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"sample_issues": 0, "types": Counter(), "modules": Counter()}
    )
    for item in sample:
        month = _month(created.get(item.issue_number))
        bucket = monthly[month]
        bucket["sample_issues"] += 1
        bucket["types"][item.feedback_type] += 1
        bucket["modules"][_module_for(item)] += 1
    points = []
    for month in sorted(monthly):
        bucket = monthly[month]
        points.append(
            {
                "month": month,
                "sample_issues": bucket["sample_issues"],
                "types": dict(bucket["types"]),
                "modules": dict(bucket["modules"]),
            }
        )
    baseline_months = dict(
        db.query(
            func.to_char(FeedbackItem.issue_created_at, "YYYY-MM"), func.count()
        )
        .group_by(func.to_char(FeedbackItem.issue_created_at, "YYYY-MM"))
        .all()
    )
    return {
        "points": points,
        "baseline_months": [
            {"month": key, "issues": baseline_months[key]} for key in sorted(baseline_months)
        ],
        "notes": [
            "时间窗口使用 Issue 创建月份作为代理，缺少发布版本映射。",
            "样本每月数量小，月度差异不应当作趋势结论。",
        ],
    }


def narrative(db: Session) -> dict[str, Any]:
    try:
        pri = summary(db)
    except InsightError:
        pri = None
    base = baseline(db)
    rows = sorted(db.query(PriorityAssessment).all(), key=_rank_key)
    items = []
    for row in rows:
        item = db.get(FeedbackItem, row.feedback_id)
        analysis = db.get(FeedbackAnalysis, row.analysis_id)
        dims = row.dimensions or {}
        items.append(
            {
                "issue_number": row.issue_number,
                "analysis_id": row.analysis_id,
                "title": item.title if item else "",
                "module": _module_of_row(item, analysis),
                "type": analysis.feedback_type if analysis else "",
                "level": row.priority_level,
                "level_high": row.priority_level_high,
                "tentative": row.priority_tentative,
                "score": row.score,
                "score_low": row.score_low,
                "score_high": row.score_high,
                "dimensions": dims,
                "rationale": row.rationale,
                "missing_dimensions": row.missing_dimensions,
                "review_status": analysis.review_status if analysis else "",
                "evidence_quotes": _quotes_for(analysis),
                "issue_count": (dims.get("frequency") or {}).get("raw", 1),
            }
        )
    p0 = [entry for entry in items if entry["level"] == "P0"]
    p1 = [entry for entry in items if entry["level"] == "P1"]
    p2 = [entry for entry in items if entry["level"] == "P2"]
    p3 = [entry for entry in items if entry["level"] == "P3"]
    sections = [
        {
            "key": "baseline",
            "title": "历史基线",
            "body": (
                f"库内共 {base['total_issues']} 条真实 Issue，其中 {base['analyzed_issues']} 条有成功的 "
                f"stage3.7-v1 分析；49 条分层样本覆盖 {base['coverage']:.1%}，不代表全量。"
            ),
            "issues": [],
        },
        {
            "key": "priority",
            "title": "优先级结论",
            "body": (
                f"当前样本内共 {pri['total'] if pri else 0} 个独立议题：P0 {len(p0)}、P1 {len(p1)}、"
                f"P2 {len(p2)}、P3 {len(p3)}；其中 {pri['tentative_count'] if pri else 0} 条因缺失规避成本为暂定等级。"
                if pri
                else "优先级尚未计算。"
            ),
            "issues": [entry["issue_number"] for entry in items[:12]],
        },
    ]
    modules = Counter(entry["module"] for entry in items)
    sections.append(
        {
            "key": "modules",
            "title": "模块分布",
            "body": "按模块统计样本内议题：" + "、".join(f"{key} {value}" for key, value in modules.most_common()),
            "issues": [],
        }
    )
    return {
        "method_version": METHOD_VERSION,
        "baseline": base,
        "priority": pri,
        "items": items,
        "sections": sections,
        "missing_dimensions": MISSING_DIMENSIONS,
    }


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    import csv

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})


CSV_FIELDS = [
    "issue_number",
    "analysis_id",
    "title",
    "module",
    "type",
    "priority_level",
    "priority_level_high",
    "priority_tentative",
    "score",
    "score_low",
    "score_high",
    "severity",
    "scope",
    "frequency",
    "confidence",
    "workaround",
    "issue_count",
    "missing_dimensions",
    "rationale",
    "review_status",
    "evidence_quotes",
]


def _flat_row(entry: dict[str, Any]) -> dict[str, Any]:
    dims = entry["dimensions"]
    return {
        "issue_number": entry["issue_number"],
        "analysis_id": entry["analysis_id"],
        "title": entry["title"],
        "module": entry["module"],
        "type": entry["type"],
        "priority_level": entry["level"],
        "priority_level_high": entry["level_high"],
        "priority_tentative": entry["tentative"],
        "score": entry["score"],
        "score_low": entry["score_low"],
        "score_high": entry["score_high"],
        "severity": (dims.get("severity") or {}).get("value"),
        "scope": (dims.get("scope") or {}).get("value"),
        "frequency": (dims.get("frequency") or {}).get("value"),
        "confidence": (dims.get("confidence") or {}).get("value"),
        "workaround": (dims.get("workaround") or {}).get("value"),
        "issue_count": entry["issue_count"],
        "missing_dimensions": "；".join(entry["missing_dimensions"]),
        "rationale": "；".join(entry["rationale"]),
        "review_status": entry["review_status"],
        "evidence_quotes": " || ".join(entry["evidence_quotes"]),
    }


def write_artifacts(db: Session) -> dict[str, str]:
    data = narrative(db)
    if not data["items"]:
        raise InsightError("优先级尚未计算。", "priority_not_computed")
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACT_DIR / "priorities.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rows = [_flat_row(entry) for entry in data["items"]]
    _write_csv(ARTIFACT_DIR / "priorities.csv", rows, CSV_FIELDS)

    lines = ["# 产品需求优先级与历史基线", ""]
    lines.append(f"生成方法：{METHOD_VERSION}；未调用大模型。")
    lines.append("")
    lines.append("## 历史基线")
    lines.append(data["sections"][0]["body"])
    lines.append("")
    lines.append("## 优先级")
    lines.append(data["sections"][1]["body"])
    lines.append("")
    lines.append(
        "说明：缺失维度不计分；`score_low` 是已知分，`score_high` 是补齐缺失维度后的上限；"
        "若两者跨阈值则 `priority_tentative=true`。"
    )
    lines.append("")
    lines.append(
        "| # | Issue | 分析 ID | 等级 | 分数（已知–上限） | 严重 | 范围 | 频次 | 置信 | 规避 | 暂定 | 标题 |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for index, entry in enumerate(data["items"], start=1):
        dims = entry["dimensions"]
        cell = lambda key: (
            "—"
            if (dims.get(key) or {}).get("value") is None
            else f"{(dims.get(key) or {}).get('value'):.1f}"
        )
        lines.append(
            f"| {index} | #{entry['issue_number']} | {entry['analysis_id']} | {entry['level']} | "
            f"{entry['score']:.2f}–{entry['score_high']:.2f} | {cell('severity')} | {cell('scope')} | "
            f"{cell('frequency')} | {cell('confidence')} | {cell('workaround')} | "
            f"{'是' if entry['tentative'] else '否'} | {entry['title'][:50]} |"
        )
    lines.append("")
    lines.append("## 缺失数据")
    for item in MISSING_DIMENSIONS:
        lines.append(f"- {item}")
    lines.append("- workaround：正文未说明时不伪造分数；已知分即为下限，上限 = 已知分 + 10。")
    (ARTIFACT_DIR / "priority-report.md").write_text("\n".join(lines), encoding="utf-8")
    return {
        "json": str(ARTIFACT_DIR / "priorities.json"),
        "csv": str(ARTIFACT_DIR / "priorities.csv"),
        "markdown": str(ARTIFACT_DIR / "priority-report.md"),
    }
