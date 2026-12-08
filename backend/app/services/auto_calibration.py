"""Stage 3.11-B offline calibration.

Re-derives the eight automatic-evaluation dimensions from stored Stage 3.10
results using deterministic rules only:

* prompt-version capability gates (no string comparison),
* explicit legacy subtype aliases,
* separate evidence metrics (exact match / support / coverage),
* deterministic overall verdict and review triggers.

No model is called.  Stage 3.10 rows are never modified.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis_taxonomy import resolve_subtype
from app.analysis_versions import capabilities
from app.models import (
    AutoCalibrationBatch,
    AutoEvaluationCalibration,
    AutoEvaluationResult,
    FeedbackAnalysis,
    FeedbackItem,
)
from app.services.evidence_quality import assess_quotes, is_informative

METHOD_VERSION = "stage3.11-v1"
DIMENSIONS = (
    "classification",
    "nature",
    "subtype",
    "segmentation",
    "evidence",
    "root_cause",
    "completeness",
    "overall",
)
CORE_DIMENSIONS = ("classification", "nature", "subtype", "evidence", "root_cause")
_POSITIVE_BASIS = re.compile(r"一致|准确|合理|正确|相符|恰当|贴切|符合|概括|成立|对应|吻合|匹配|无误|没问题")


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _positive_basis(basis: str) -> bool:
    return bool(_POSITIVE_BASIS.search(basis or ""))


def evidence_metrics(body: str | None, structured: dict[str, Any]) -> dict[str, Any]:
    """Compute exact_match / support / coverage independently.

    ``support`` and ``coverage`` are lexical heuristics, explicitly labelled —
    they never replace the judge's semantic verdict, they expose where it is
    weakly grounded.
    """

    quotes = structured.get("evidence_quotes") or []
    units = structured.get("problem_units") or []
    source = _normalise(body or "")
    checks: list[dict[str, Any]] = []
    for index, item in enumerate(quotes):
        quote = str(item.get("quote") or "")
        valid = bool(quote) and _normalise(quote) in source
        checks.append(
            {
                "index": index,
                "quote": quote,
                "supports": item.get("supports") or "",
                "valid": valid,
                "related_unit": item.get("related_unit"),
            }
        )

    quality = assess_quotes(
        checks,
        core_problem=str(structured.get("core_problem") or ""),
        units=[{"name": u.get("name") or "", "description": u.get("description") or ""} for u in units],
    )
    total = quality["total"]
    has_unit_mapping = any(isinstance(item.get("related_unit"), int) for item in checks)
    coverage_ratio = None
    if units and has_unit_mapping:
        coverage_ratio = round(quality["covered_units"] / len(units), 3)

    exact_ratio = round(quality["exact_match_count"] / total, 3) if total else 0.0
    support_ratio = round(quality["acceptable_count"] / total, 3) if total else 0.0
    low_info = sum(1 for item in checks if item["quote"] and not is_informative(item["quote"])[0])

    return {
        "total": total,
        "exact_match": {
            "count": quality["exact_match_count"],
            "ratio": exact_ratio,
        },
        "support": {
            "count": quality["acceptable_count"],
            "ratio": support_ratio,
        },
        "coverage": {
            "covered_units": quality["covered_units"] if units else 0,
            "unit_count": len(units),
            "ratio": coverage_ratio,
            "note": "旧版未标注 related_unit，覆盖率不可计算"
            if units and not has_unit_mapping
            else "按问题单元的引用映射统计",
        },
        "low_information_quotes": low_info,
        "heuristic_note": "support/coverage 为词面启发式，不是语义判断，也不替代 Judge 结论。",
    }


def _dimension(
    verdict: str,
    *,
    basis: str,
    confidence: str = "medium",
    needs_review: bool = False,
    evaluable: bool = True,
    reason_code: str | None = None,
) -> dict[str, Any]:
    payload = {
        "verdict": verdict,
        "basis": basis,
        "confidence": confidence,
        "needs_human_review": needs_review,
        "evaluable": evaluable,
    }
    if reason_code:
        payload["reason_code"] = reason_code
    return payload


def calibrate_result(
    *,
    dimensions: dict[str, Any],
    rule_findings: dict[str, Any],
    analysis: FeedbackAnalysis,
    body: str | None,
) -> dict[str, Any]:
    """Return calibrated dimensions, evaluability and review metadata."""

    caps = capabilities(analysis.prompt_version)
    raw = {key: dict(dimensions.get(key) or {}) for key in DIMENSIONS}
    calibrated: dict[str, Any] = {}
    reasons: list[str] = []
    review = False
    subtype_info = resolve_subtype(analysis.feedback_subtype, prompt_version=analysis.prompt_version)
    metrics = evidence_metrics(body, analysis.structured_result or {})

    for key in DIMENSIONS:
        item = raw.get(key) or {}
        verdict = str(item.get("verdict") or "uncertain")
        basis = str(item.get("basis") or "")
        confidence = str(item.get("confidence") or "medium")
        evaluable = True
        reason_code = None

        if key == "nature" and not caps["fields"]["feedback_nature"]:
            if not (analysis.feedback_nature or "").strip():
                verdict = "not_evaluable"
                evaluable = False
                reason_code = "legacy_missing_field"
                basis = (
                    f"{basis}【3.11校准】{caps['label']}没有 feedback_nature 字段，"
                    "属于版本能力限制，不计为模型错误。"
                ).strip()

        if key == "subtype":
            if subtype_info["confidence"] == "exact":
                pass
            elif subtype_info["confidence"] == "alias":
                if verdict == "incorrect" and rule_findings.get("invalid_subtype"):
                    verdict = "correct" if _positive_basis(basis) else "partially_correct"
                    reason_code = "legacy_subtype_normalized"
                    basis = (
                        f"{basis}【3.11校准】历史子类型“{subtype_info['original']}”"
                        f"归一化为 {subtype_info['canonical']}（{subtype_info['label']}），"
                        "不再因命名差异判错。"
                    )
                elif verdict == "incorrect":
                    reason_code = "legacy_subtype_normalized"
            elif subtype_info["confidence"] == "ambiguous":
                verdict = "uncertain"
                evaluable = True
                reason_code = "legacy_subtype_ambiguous"
                review = True
                basis = (
                    f"{basis}【3.11校准】历史子类型“{subtype_info['original']}”存在歧义："
                    f"{subtype_info['note']} 不强行映射为 {subtype_info['canonical']}，"
                    "保留 uncertain 并转人工。"
                )
            else:
                reason_code = "legacy_subtype_unknown"
                review = True
                basis = f"{basis}【3.11校准】未登记子类型，无法归一化。"

        if key == "evidence":
            if verdict == "strong" and metrics["exact_match"]["ratio"] < 1:
                verdict = "weak"
                reason_code = "evidence_exact_mismatch"
                basis = f"{basis}【3.11校准】存在无法逐字匹配的引用，不能判 strong。"
            if metrics["total"] == 0:
                verdict = "insufficient"
                reason_code = "evidence_missing"
            if verdict == "insufficient":
                review = True

        if key == "root_cause" and not caps["fields"]["root_cause_categories"]:
            verdict = "not_evaluable"
            evaluable = False
            reason_code = "legacy_missing_capability"

        calibrated[key] = _dimension(
            verdict,
            basis=basis,
            confidence=confidence,
            needs_review=bool(item.get("needs_human_review")) or (reason_code is not None and reason_code == "legacy_subtype_ambiguous"),
            evaluable=evaluable,
            reason_code=reason_code,
        )
        if key == "evidence":
            calibrated[key]["metrics"] = metrics
        if not evaluable:
            reasons.append(reason_code or "not_evaluable")
        elif reason_code:
            reasons.append(reason_code)

    core_errors = [
        key
        for key in CORE_DIMENSIONS
        if calibrated[key]["evaluable"]
        and calibrated[key]["verdict"] in {"incorrect", "insufficient"}
    ]
    uncertain_count = sum(
        1 for key in DIMENSIONS if calibrated[key]["verdict"] in {"uncertain", "not_evaluable"}
    )
    support_low = metrics["total"] > 0 and metrics["support"]["ratio"] < 0.5

    core_partials = [
        key
        for key in CORE_DIMENSIONS
        if calibrated[key]["evaluable"]
        and calibrated[key]["verdict"] in {"partially_correct", "weak"}
    ]

    if len(core_errors) >= 2:
        overall = "fail"
    elif len(core_errors) == 1:
        overall = "pass_with_issues"
    elif support_low:
        overall = "pass_with_issues"
    elif len(core_partials) >= 2:
        overall = "pass_with_issues"
    elif uncertain_count >= 4:
        overall = "needs_review"
    else:
        overall = "pass"

    if subtype_info["confidence"] == "ambiguous":
        review = True
    if core_errors or overall in {"fail", "needs_review"}:
        review = True
    if support_low or metrics["total"] == 0:
        review = True
        reasons.append("evidence_support_low")
    if len(core_partials) >= 2:
        # Multiple core dimensions only partially correct is a calibration
        # signal worth a human look, even though the overall verdict stays
        # pass_with_issues and no dimension result is rewritten.
        review = True
        reasons.append("multiple_core_partials")
    if any(calibrated[key]["confidence"] == "low" for key in DIMENSIONS):
        review = True

    raw_overall = str(dimensions.get("overall", {}).get("verdict") or "")
    if core_errors and raw_overall == "pass":
        review = True
        reasons.append("overall_dimension_conflict")

    evaluable_dims = sum(1 for key in DIMENSIONS if calibrated[key]["evaluable"])
    if evaluable_dims == 0:
        evaluability = "not_evaluable"
    elif evaluable_dims < len(DIMENSIONS):
        evaluability = "partial"
    else:
        evaluability = "evaluable"

    calibrated["overall"] = _dimension(
        overall,
        basis=(
            f"【3.11校准】确定性聚合：核心维度错误 {len(core_errors)} 个"
            f"（{'、'.join(core_errors) or '无'}）；uncertain {uncertain_count} 个；"
            f"证据支持率 {metrics['support']['ratio']:.0%}。"
        ),
        confidence="medium",
        needs_review=review,
    )

    return {
        "dimensions": calibrated,
        "overall_verdict": overall,
        "needs_human_review": review,
        "evaluability": evaluability,
        "reason_codes": sorted(set(reasons)),
        "evidence_metrics": metrics,
        "subtype_original": subtype_info["original"],
        "subtype_normalized": subtype_info["canonical"],
        "subtype_label": subtype_info["label"],
        "subtype_mapping_confidence": subtype_info["confidence"],
        "capabilities": caps,
    }


def _serialise(calibration: AutoEvaluationCalibration) -> dict[str, Any]:
    return {
        "id": calibration.id,
        "batch_id": calibration.batch_id,
        "result_id": calibration.result_id,
        "analysis_id": calibration.analysis_id,
        "method_version": calibration.method_version,
        "dimensions": calibration.dimensions or {},
        "overall_verdict": calibration.overall_verdict,
        "needs_human_review": calibration.needs_human_review,
        "evaluability": calibration.evaluability,
        "reason_codes": calibration.reason_codes or [],
        "evidence_metrics": calibration.evidence_metrics or {},
        "subtype_original": calibration.subtype_original,
        "subtype_normalized": calibration.subtype_normalized,
        "subtype_label": calibration.subtype_label,
        "subtype_mapping_confidence": calibration.subtype_mapping_confidence,
        "created_at": calibration.created_at.isoformat() if calibration.created_at else None,
    }


def serialise(calibration: AutoEvaluationCalibration) -> dict[str, Any]:
    return _serialise(calibration)


def row_count(db: Session, batch_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(AutoEvaluationCalibration)
            .where(AutoEvaluationCalibration.batch_id == batch_id)
        )
        or 0
    )


def current_batch(db: Session) -> AutoCalibrationBatch | None:
    """Latest non-superseded batch that actually owns result rows."""

    return db.scalars(
        select(AutoCalibrationBatch)
        .where(AutoCalibrationBatch.superseded_by_batch_id.is_(None))
        .where(
            AutoCalibrationBatch.id.in_(
                select(AutoEvaluationCalibration.batch_id).distinct()
            )
        )
        .order_by(AutoCalibrationBatch.id.desc())
        .limit(1)
    ).first()


def latest_batch(db: Session) -> AutoCalibrationBatch | None:
    current = current_batch(db)
    if current is not None:
        return current
    return db.scalars(
        select(AutoCalibrationBatch).order_by(AutoCalibrationBatch.id.desc()).limit(1)
    ).first()


def batch_status_label(batch: AutoCalibrationBatch, *, is_current: bool) -> str:
    if batch.superseded_by_batch_id is not None:
        return "已完成，结果已被后续批次替代"
    if batch.status == "running":
        return "执行中"
    if batch.status == "failed":
        return "执行失败"
    if is_current:
        return "当前有效校准批次"
    if batch.status == "completed":
        return "已完成"
    return batch.status


def serialise_batch(db: Session, batch: AutoCalibrationBatch, *, current_id: int | None) -> dict[str, Any]:
    is_current = batch.id == current_id
    return {
        "id": batch.id,
        "method_version": batch.method_version,
        "status": batch.status,
        "status_label": batch_status_label(batch, is_current=is_current),
        "is_current": is_current,
        "superseded_by_batch_id": batch.superseded_by_batch_id,
        "result_count": row_count(db, batch.id),
        "total": batch.total_count,
        "evaluable": batch.evaluable_count,
        "partial": batch.partial_count,
        "not_evaluable": batch.not_evaluable_count,
        "needs_review": batch.needs_review_count,
        "changed": batch.changed_count,
        "error_message": batch.error_message,
        "notes": batch.notes,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
    }


def list_batches(db: Session) -> list[dict[str, Any]]:
    current = current_batch(db)
    current_id = current.id if current else None
    batches = list(
        db.scalars(select(AutoCalibrationBatch).order_by(AutoCalibrationBatch.id))
    )
    return [serialise_batch(db, batch, current_id=current_id) for batch in batches]


def latest_for_result(db: Session, result_id: int) -> AutoEvaluationCalibration | None:
    return db.scalars(
        select(AutoEvaluationCalibration)
        .where(AutoEvaluationCalibration.result_id == result_id)
        .order_by(AutoEvaluationCalibration.id.desc())
        .limit(1)
    ).first()


def latest_for_analysis(db: Session, analysis_id: int) -> AutoEvaluationCalibration | None:
    return db.scalars(
        select(AutoEvaluationCalibration)
        .where(AutoEvaluationCalibration.analysis_id == analysis_id)
        .order_by(AutoEvaluationCalibration.id.desc())
        .limit(1)
    ).first()


def create_batch(
    db: Session,
    *,
    force: bool = False,
    method_version: str = METHOD_VERSION,
) -> tuple[AutoCalibrationBatch, bool]:
    """Build the offline calibration batch.

    Idempotent per method version: an existing batch that owns result rows is
    returned as-is.  ``force`` is accepted for backwards compatibility but no
    longer moves rows into a new batch — only a new ``method_version`` creates
    an independent batch.
    """

    existing = db.scalars(
        select(AutoCalibrationBatch)
        .where(AutoCalibrationBatch.method_version == method_version)
        .order_by(AutoCalibrationBatch.id.desc())
        .limit(1)
    ).first()

    previous: AutoCalibrationBatch | None = None
    if existing is not None and row_count(db, existing.id) > 0:
        # Same version + same inputs: never transfer or duplicate results.
        return existing, True

    if existing is not None:
        # Orphan metadata from an older failed attempt: rebuild in place.
        batch = existing
        batch.status = "running"
        batch.error_message = None
        batch.total_count = 0
        batch.evaluable_count = 0
        batch.partial_count = 0
        batch.not_evaluable_count = 0
        batch.needs_review_count = 0
        batch.changed_count = 0
    else:
        previous = current_batch(db)
        batch = AutoCalibrationBatch(
            method_version=method_version,
            status="running",
            total_count=0,
            notes="离线规则校准，不调用模型；Stage 3.10 结果保持不变。",
        )
        db.add(batch)
    db.commit()
    db.refresh(batch)

    results = list(
        db.scalars(
            select(AutoEvaluationResult)
            .where(AutoEvaluationResult.status == "success")
            .order_by(AutoEvaluationResult.id)
        )
    )

    try:
        changed = 0
        review = 0
        evaluable = 0
        partial = 0
        not_evaluable = 0
        for result in results:
            analysis = db.get(FeedbackAnalysis, result.analysis_id)
            feedback = db.get(FeedbackItem, result.feedback_id)
            if analysis is None or feedback is None:
                continue
            calibration = calibrate_result(
                dimensions=result.dimensions or {},
                rule_findings=result.rule_findings or {},
                analysis=analysis,
                body=feedback.body,
            )
            row = db.scalars(
                select(AutoEvaluationCalibration).where(
                    AutoEvaluationCalibration.result_id == result.id,
                    AutoEvaluationCalibration.method_version == method_version,
                )
            ).first()
            if row is None:
                row = AutoEvaluationCalibration(
                    batch_id=batch.id,
                    result_id=result.id,
                    analysis_id=result.analysis_id,
                    method_version=method_version,
                    dimensions={},
                    overall_verdict="pass",
                )
                db.add(row)
            row.batch_id = batch.id
            row.dimensions = calibration["dimensions"]
            row.overall_verdict = calibration["overall_verdict"]
            row.needs_human_review = calibration["needs_human_review"]
            row.evaluability = calibration["evaluability"]
            row.reason_codes = calibration["reason_codes"]
            row.evidence_metrics = calibration["evidence_metrics"]
            row.subtype_original = calibration["subtype_original"]
            row.subtype_normalized = calibration["subtype_normalized"]
            row.subtype_label = calibration["subtype_label"]
            row.subtype_mapping_confidence = calibration["subtype_mapping_confidence"]
            db.flush()

            if calibration["overall_verdict"] != result.overall_verdict:
                changed += 1
            if calibration["evaluability"] == "evaluable":
                evaluable += 1
            elif calibration["evaluability"] == "partial":
                partial += 1
            else:
                not_evaluable += 1
            if calibration["needs_human_review"]:
                review += 1

        batch.status = "completed"
        batch.total_count = len(results)
        batch.evaluable_count = evaluable
        batch.partial_count = partial
        batch.not_evaluable_count = not_evaluable
        batch.needs_review_count = review
        batch.changed_count = changed
        batch.error_message = None
        if previous is not None and previous.id != batch.id:
            previous.superseded_by_batch_id = batch.id
        db.commit()
        db.refresh(batch)
        return batch, False
    except Exception as exc:  # noqa: BLE001 - persist an honest failure state
        db.rollback()
        failed = db.get(AutoCalibrationBatch, batch.id)
        if failed is not None:
            failed.status = "failed"
            failed.error_message = f"{type(exc).__name__}: {exc}"[:800]
            failed.total_count = 0
            failed.evaluable_count = 0
            failed.partial_count = 0
            failed.not_evaluable_count = 0
            failed.needs_review_count = 0
            failed.changed_count = 0
            db.commit()
        raise


def batch_stats(db: Session) -> dict[str, Any]:
    batch = latest_batch(db)
    if batch is None:
        return {
            "batch": None,
            "latest": {
                "total": 0, "evaluable": 0, "partial": 0,
                "not_evaluable": 0, "needs_review": 0, "changed": 0,
            },
            "raw": {"needs_review": 0, "overall": {}},
            "calibrated": {"needs_review": 0, "overall": {}},
            "dimensions": {},
            "reason_codes": {},
            "evidence_metrics": {
                "exact_match_ratio": None, "support_ratio": None,
                "coverage_ratio": None, "low_information_quotes": 0,
            },
        }
    rows = list(
        db.scalars(
            select(AutoEvaluationCalibration).where(AutoEvaluationCalibration.batch_id == batch.id)
        )
    )
    evaluability = {"evaluable": 0, "partial": 0, "not_evaluable": 0}
    reasons: dict[str, int] = {}
    dims: dict[str, dict[str, int]] = {}
    for row in rows:
        evaluability[row.evaluability] = evaluability.get(row.evaluability, 0) + 1
        for code in row.reason_codes or []:
            reasons[code] = reasons.get(code, 0) + 1
        for key, value in (row.dimensions or {}).items():
            verdict = (value or {}).get("verdict") or "unknown"
            dims.setdefault(key, {})
            dims[key][verdict] = dims[key].get(verdict, 0) + 1

    raw_rows = list(
        db.scalars(
            select(AutoEvaluationResult).where(
                AutoEvaluationResult.id.in_([row.result_id for row in rows])
            )
        )
    ) if rows else []
    raw_overall: dict[str, int] = {}
    for result in raw_rows:
        key = result.overall_verdict or "unknown"
        raw_overall[key] = raw_overall.get(key, 0) + 1

    exact = [row.evidence_metrics.get("exact_match", {}).get("ratio") for row in rows]
    support = [row.evidence_metrics.get("support", {}).get("ratio") for row in rows]
    coverage = [row.evidence_metrics.get("coverage", {}).get("ratio") for row in rows]
    low_info = sum(int(row.evidence_metrics.get("low_information_quotes") or 0) for row in rows)

    def _avg(values):
        clean = [float(v) for v in values if v is not None]
        return round(sum(clean) / len(clean), 4) if clean else None

    calibrated_overall: dict[str, int] = {}
    for row in rows:
        key = row.overall_verdict or "unknown"
        calibrated_overall[key] = calibrated_overall.get(key, 0) + 1

    active = current_batch(db)
    is_current = bool(active and active.id == batch.id)

    return {
        "batch": {
            "id": batch.id,
            "method_version": batch.method_version,
            "status": batch.status,
            "status_label": batch_status_label(batch, is_current=is_current),
            "is_current": is_current,
            "superseded_by_batch_id": batch.superseded_by_batch_id,
            "result_count": len(rows),
            "total": batch.total_count,
            "evaluable": batch.evaluable_count,
            "partial": batch.partial_count,
            "not_evaluable": batch.not_evaluable_count,
            "changed": batch.changed_count,
            "needs_review": batch.needs_review_count,
            "created_at": batch.created_at.isoformat() if batch.created_at else None,
        },
        "latest": {
            "total": batch.total_count,
            "evaluable": batch.evaluable_count,
            "partial": batch.partial_count,
            "not_evaluable": batch.not_evaluable_count,
            "needs_review": batch.needs_review_count,
            "changed": batch.changed_count,
        },
        "raw": {
            "needs_review": sum(1 for r in raw_rows if r.needs_human_review),
            "overall": raw_overall,
        },
        "calibrated": {
            "needs_review": sum(1 for r in rows if r.needs_human_review),
            "overall": calibrated_overall,
        },
        "dimensions": dims,
        "reason_codes": reasons,
        "evidence_metrics": {
            "exact_match_ratio": _avg(exact),
            "support_ratio": _avg(support),
            "coverage_ratio": _avg(coverage),
            "low_information_quotes": low_info,
        },
    }
