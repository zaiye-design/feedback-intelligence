"""Automatic evaluation: deterministic rules + independent LLM judge (Stage 3.10)."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from statistics import mean
from typing import Any, Callable, Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.errors import ApiError
from app.llm.base import LLMError, LLMProvider
from app.llm.judge import (
    DIMENSIONS,
    JUDGE_PROMPT_VERSION,
    SYSTEM_PROMPT,
    JudgeOutputError,
    build_judge_prompt,
    parse_judge_output,
)
from app.models import AutoEvaluationResult, AutoEvaluationRun, FeedbackAnalysis, FeedbackItem
from app.services.auto_rules import apply_rule_caps, evaluate_rules

ACTIVE_STATUSES = ("queued", "running")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _analysis_payload(analysis: FeedbackAnalysis) -> dict[str, Any]:
    result = analysis.structured_result or {}
    return {
        "feedback_type": analysis.feedback_type,
        "feedback_nature": analysis.feedback_nature,
        "feedback_subtype": analysis.feedback_subtype,
        "summary": analysis.summary,
        "core_problem": analysis.core_problem,
        "problem_units": result.get("problem_units") or [],
        "evidence_quotes": result.get("evidence_quotes") or [],
        "root_causes": result.get("root_causes") or [],
        "information_completeness": result.get("information_completeness"),
        "missing_information": result.get("missing_information") or [],
        "environment": result.get("environment") or {},
        "evidence_status": result.get("evidence_status"),
    }


def serialise_result(result: AutoEvaluationResult) -> dict[str, Any]:
    return {
        "id": result.id,
        "run_id": result.run_id,
        "analysis_id": result.analysis_id,
        "feedback_id": result.feedback_id,
        "status": result.status,
        "skip_reason": result.skip_reason,
        "dimensions": result.dimensions or {},
        "rule_findings": result.rule_findings or {},
        "overall_verdict": result.overall_verdict,
        "overall_basis": result.overall_basis,
        "confidence": result.confidence,
        "needs_human_review": result.needs_human_review,
        "is_badcase": result.is_badcase,
        "error_message": result.error_message,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "total_tokens": result.total_tokens,
        "latency_ms": result.latency_ms,
        "created_at": result.created_at,
        "updated_at": result.updated_at,
    }


def serialise_run(run: AutoEvaluationRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "status": run.status,
        "mode": run.mode,
        "judge_provider": run.judge_provider,
        "judge_model": run.judge_model,
        "prompt_version": run.prompt_version,
        "total_count": run.total_count,
        "completed_count": run.completed_count,
        "failed_count": run.failed_count,
        "skipped_count": run.skipped_count,
        "prompt_tokens": run.prompt_tokens,
        "completion_tokens": run.completion_tokens,
        "total_tokens": run.total_tokens,
        "duration_ms": run.duration_ms,
        "idempotency_key": run.idempotency_key,
        "parameters": run.parameters or {},
        "error_message": run.error_message,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "progress": round(
            (run.completed_count + run.failed_count + run.skipped_count) / run.total_count, 3
        )
        if run.total_count
        else 0.0,
    }


def active_run(db: Session) -> AutoEvaluationRun | None:
    return db.scalars(
        select(AutoEvaluationRun)
        .where(AutoEvaluationRun.status.in_(ACTIVE_STATUSES))
        .order_by(AutoEvaluationRun.id.desc())
    ).first()


def select_targets(db: Session, analysis_ids: Iterable[int] | None) -> list[FeedbackAnalysis]:
    statement = select(FeedbackAnalysis).order_by(FeedbackAnalysis.id)
    if analysis_ids is not None:
        ids = list(dict.fromkeys(int(value) for value in analysis_ids))
        statement = statement.where(FeedbackAnalysis.id.in_(ids))
    return list(db.scalars(statement))


def create_run(
    db: Session,
    *,
    analysis_ids: list[int] | None,
    mode: str = "manual",
    idempotency_key: str | None = None,
    provider_name: str = "",
    model: str = "",
) -> tuple[AutoEvaluationRun, bool]:
    if idempotency_key:
        existing = db.scalars(
            select(AutoEvaluationRun).where(AutoEvaluationRun.idempotency_key == idempotency_key)
        ).first()
        if existing is not None:
            return existing, True

    running = active_run(db)
    if running is not None:
        raise ApiError(
            "auto_eval_in_progress",
            "已有自动评测任务正在执行，请等待完成",
            409,
            {"run_id": running.id},
        )

    analyses = select_targets(db, analysis_ids)
    if analysis_ids is not None:
        found = {analysis.id for analysis in analyses}
        missing = [value for value in analysis_ids if value not in found]
        if missing:
            raise ApiError(
                "analysis_not_found",
                "部分分析记录不存在",
                404,
                {"missing_analysis_ids": missing},
            )
    if not analyses:
        raise ApiError("no_analyses", "没有可评测的分析记录", 422)

    run = AutoEvaluationRun(
        status="queued",
        mode=mode,
        judge_provider=provider_name or "openai_compat",
        judge_model=model,
        prompt_version=JUDGE_PROMPT_VERSION,
        total_count=len(analyses),
        idempotency_key=idempotency_key,
        parameters={"analysis_ids": [analysis.id for analysis in analyses]},
    )
    db.add(run)
    db.flush()

    for analysis in analyses:
        skipped = analysis.analysis_status != "success"
        db.add(
            AutoEvaluationResult(
                run_id=run.id,
                analysis_id=analysis.id,
                feedback_id=analysis.feedback_id,
                status="skipped" if skipped else "pending",
                skip_reason=(
                    f"分析状态为 {analysis.analysis_status}，跳过自动评测" if skipped else None
                ),
            )
        )
    run.skipped_count = sum(1 for analysis in analyses if analysis.analysis_status != "success")
    db.commit()
    db.refresh(run)
    return run, False


def _empty_dimensions() -> dict[str, dict[str, Any]]:
    return {
        key: {
            "verdict": "uncertain",
            "basis": "",
            "evidence": [],
            "confidence": "low",
            "needs_human_review": True,
        }
        for key in DIMENSIONS
    }


def _fail_result(db: Session, result: AutoEvaluationResult, message: str) -> None:
    result.status = "failed"
    result.error_message = message[:1000]
    result.dimensions = result.dimensions or _empty_dimensions()
    result.needs_human_review = True
    db.commit()


def process_run(run_id: int, provider_factory: Callable[[], LLMProvider]) -> None:
    db = SessionLocal()
    try:
        run = db.get(AutoEvaluationRun, run_id)
        if run is None or run.status not in ACTIVE_STATUSES:
            return
        run.status = "running"
        run.started_at = _now()
        db.commit()

        try:
            provider = provider_factory()
        except LLMError as exc:
            run.status = "failed"
            run.error_message = f"[{exc.code}] {exc.message}"
            run.finished_at = _now()
            pending = db.scalars(
                select(AutoEvaluationResult).where(
                    AutoEvaluationResult.run_id == run_id,
                    AutoEvaluationResult.status.in_(("pending", "running")),
                )
            )
            for result in pending:
                _fail_result(db, result, run.error_message)
            db.commit()
            return

        run.judge_provider = provider.name
        run.judge_model = provider.model
        db.commit()

        results = list(
            db.scalars(
                select(AutoEvaluationResult)
                .where(AutoEvaluationResult.run_id == run_id)
                .order_by(AutoEvaluationResult.id)
            )
        )
        started = time.monotonic()

        for result in results:
            if result.status == "skipped":
                continue
            analysis = db.get(FeedbackAnalysis, result.analysis_id)
            feedback = db.get(FeedbackItem, result.feedback_id)
            if analysis is None or feedback is None:
                _fail_result(db, result, "分析或反馈记录不存在")
                run.failed_count += 1
                db.commit()
                continue

            payload = _analysis_payload(analysis)
            rules = evaluate_rules(body=feedback.body, analysis=payload)
            result.rule_findings = rules
            result.status = "running"
            db.commit()

            started_at = time.monotonic()
            try:
                response = provider.complete(
                    SYSTEM_PROMPT,
                    build_judge_prompt(
                        issue_number=feedback.issue_number,
                        title=feedback.title,
                        body=feedback.body,
                        labels=feedback.labels or [],
                        analysis=payload,
                    ),
                )
                parsed = parse_judge_output(response.raw_text)
                dimensions = apply_rule_caps(parsed["dimensions"], rules)
                result.dimensions = dimensions
                result.overall_verdict = dimensions["overall"]["verdict"]
                result.overall_basis = (
                    dimensions["overall"]["basis"] or parsed.get("summary") or ""
                )[:2000]
                result.confidence = dimensions["overall"]["confidence"]
                result.needs_human_review = bool(
                    parsed.get("needs_human_review")
                    or any(item.get("needs_human_review") for item in dimensions.values())
                )
                result.is_badcase = bool(parsed.get("is_badcase"))
                result.judge_raw_output = response.raw_text[:200000]
                result.prompt_tokens = response.input_tokens or 0
                result.completion_tokens = response.output_tokens or 0
                result.total_tokens = response.total_tokens or (
                    result.prompt_tokens + result.completion_tokens
                )
                result.latency_ms = int((time.monotonic() - started_at) * 1000)
                result.status = "success"
                result.error_message = None
            except (LLMError, JudgeOutputError) as exc:
                code = getattr(exc, "code", "judge_invalid_output")
                _fail_result(db, result, f"[{code}] {exc}")
                run.failed_count += 1
            else:
                run.completed_count += 1
            run.prompt_tokens += result.prompt_tokens or 0
            run.completion_tokens += result.completion_tokens or 0
            run.total_tokens += result.total_tokens or 0
            db.commit()

        db.refresh(run)
        run.status = (
            "completed"
            if run.failed_count == 0
            else ("partial" if run.completed_count else "failed")
        )
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.finished_at = _now()
        if run.status == "failed" and not run.error_message:
            run.error_message = "全部样本评测失败"
        db.commit()
    finally:
        db.close()


def retry_failed(db: Session, run_id: int) -> AutoEvaluationRun:
    run = db.get(AutoEvaluationRun, run_id)
    if run is None:
        raise ApiError("auto_eval_run_not_found", "自动评测批次不存在", 404)
    if run.status in ACTIVE_STATUSES:
        raise ApiError("auto_eval_run_active", "任务仍在执行，不能重试", 409)
    failed_ids = list(
        db.scalars(
            select(AutoEvaluationResult.analysis_id).where(
                AutoEvaluationResult.run_id == run_id,
                AutoEvaluationResult.status == "failed",
            )
        )
    )
    if not failed_ids:
        raise ApiError("nothing_to_retry", "该批次没有失败样本", 409)
    new_run, _ = create_run(
        db,
        analysis_ids=failed_ids,
        mode="retry",
        provider_name=run.judge_provider,
        model=run.judge_model,
    )
    new_run.parameters = {**(new_run.parameters or {}), "retry_of": run.id}
    db.commit()
    db.refresh(new_run)
    return new_run


def latest_result(db: Session, analysis_id: int) -> AutoEvaluationResult | None:
    return db.scalars(
        select(AutoEvaluationResult)
        .where(
            AutoEvaluationResult.analysis_id == analysis_id,
            AutoEvaluationResult.status == "success",
        )
        .order_by(AutoEvaluationResult.created_at.desc(), AutoEvaluationResult.id.desc())
    ).first()


def results_for_analysis(db: Session, analysis_id: int) -> list[AutoEvaluationResult]:
    return list(
        db.scalars(
            select(AutoEvaluationResult)
            .where(AutoEvaluationResult.analysis_id == analysis_id)
            .order_by(AutoEvaluationResult.created_at.desc(), AutoEvaluationResult.id.desc())
        )
    )


def _distribution(values: Iterable[str | None]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        if not value:
            continue
        counts[value] = counts.get(value, 0) + 1
    return counts


def stats(db: Session) -> dict[str, Any]:
    results = list(
        db.scalars(
            select(AutoEvaluationResult)
            .where(AutoEvaluationResult.status.in_(("success", "failed")))
            .order_by(AutoEvaluationResult.created_at.desc())
        )
    )
    latest_any: dict[int, AutoEvaluationResult] = {}
    for item in sorted(results, key=lambda value: (value.created_at, value.id)):
        latest_any[item.analysis_id] = item
    success = [item for item in latest_any.values() if item.status == "success"]
    failed = [item for item in latest_any.values() if item.status == "failed"]
    latest_per_analysis: dict[int, AutoEvaluationResult] = {
        item.analysis_id: item for item in success
    }
    dims = {key: _distribution(item.dimensions.get(key, {}).get("verdict") for item in latest_per_analysis.values()) for key in DIMENSIONS}

    version_rows: dict[str, dict[str, Any]] = {}
    for item in latest_per_analysis.values():
        analysis = db.get(FeedbackAnalysis, item.analysis_id)
        if analysis is None:
            continue
        bucket = version_rows.setdefault(
            analysis.prompt_version or "unknown",
            {"prompt_version": analysis.prompt_version or "unknown", "total": 0, "pass": 0, "issues": 0, "fail": 0, "review": 0},
        )
        bucket["total"] += 1
        verdict = item.overall_verdict
        if verdict == "pass":
            bucket["pass"] += 1
        elif verdict == "pass_with_issues":
            bucket["issues"] += 1
        elif verdict == "fail":
            bucket["fail"] += 1
        else:
            bucket["review"] += 1

    runs = list(
        db.scalars(select(AutoEvaluationRun).order_by(AutoEvaluationRun.id.desc()).limit(20))
    )
    latencies = [item.latency_ms for item in success if item.latency_ms]
    return {
        "totals": {
            "results": len(latest_any),
            "success": len(success),
            "failed": len(failed),
            "skipped": db.scalar(
                select(func.count()).select_from(AutoEvaluationResult).where(
                    AutoEvaluationResult.status == "skipped"
                )
            )
            or 0,
            "needs_human_review": sum(1 for item in latest_per_analysis.values() if item.needs_human_review),
            "badcase": sum(1 for item in latest_per_analysis.values() if item.is_badcase),
            "analyses_covered": len(latest_per_analysis),
            "analyses_total": db.scalar(
                select(func.count()).select_from(FeedbackAnalysis).where(
                    FeedbackAnalysis.analysis_status == "success"
                )
            )
            or 0,
            "runs": len(runs),
            "total_tokens": sum(item.total_tokens or 0 for item in success),
            "avg_latency_ms": round(mean(latencies)) if latencies else 0,
            "batch_tokens": sum(run.total_tokens or 0 for run in runs),
            "batch_wall_ms": sum(run.duration_ms or 0 for run in runs),
            "failed_calls_without_usage": sum(
                1 for item in results if item.status == "failed" and not item.total_tokens
            ),
            "skipped_distinct": db.scalar(
                select(func.count(func.distinct(AutoEvaluationResult.analysis_id))).where(
                    AutoEvaluationResult.status == "skipped"
                )
            )
            or 0,
        },
        "dimensions": dims,
        "prompt_versions": sorted(version_rows.values(), key=lambda row: row["prompt_version"]),
        "runs": [serialise_run(run) for run in runs],
        "judge": {
            "provider": runs[0].judge_provider if runs else None,
            "model": runs[0].judge_model if runs else None,
            "prompt_version": JUDGE_PROMPT_VERSION,
            "note": "自动评测是 LLM-as-a-Judge 与确定性规则的组合，不是 Ground Truth，也不是模型准确率。",
        },
    }
