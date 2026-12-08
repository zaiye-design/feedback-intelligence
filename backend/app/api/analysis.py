"""Stage 2 analysis endpoints: runs, progress, history and human review."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.errors import ApiError
from app.llm.base import LLMError, LLMProvider
from app.llm.schema import AnalysisResult
from app.analysis_taxonomy import nature_label, subtype_label
from app.services.evidence_quality import assess_quotes
from app.models import AnalysisRun, AnalysisRunItem, FeedbackAnalysis, FeedbackItem
from app.schemas import (
    AnalysisCreateRequest,
    AnalysisDetail,
    AnalysisHistoryResponse,
    AnalysisOut,
    AnalysisRunDetail,
    AnalysisRunItemOut,
    AnalysisRunListResponse,
    AnalysisRunOut,
    ReviewRequest,
)
from app.services.analysis import (
    append_review_history,
    busy_feedback_ids,
    create_run,
    effective_result,
    process_run,
    validate_evidence,
)

router = APIRouter(tags=["analysis"])


def _resolve_provider(request: Request) -> LLMProvider:
    """Resolve the effective provider without restarting the backend.

    ``app.state.provider_factory`` is only used by tests (scripted/mock
    providers); production always reads the saved web configuration first and
    falls back to environment variables.
    """
    override = getattr(request.app.state, "provider_factory", None)
    try:
        if override is not None:
            return override()
        from app.services.ai_config import build_provider_from_session

        db = SessionLocal()
        try:
            return build_provider_from_session(db)
        finally:
            db.close()
    except LLMError as exc:
        raise ApiError(exc.code, exc.message, 409) from None


def _background_factory(request: Request):
    """Background runs re-resolve the config at execution time.

    Returns ``None`` for production so ``process_run`` reads the database then,
    which is what makes "save in the browser → next analysis uses it" work.
    """
    return getattr(request.app.state, "provider_factory", None)


def _require_feedback(db: Session, feedback_id: int) -> FeedbackItem:
    feedback = db.get(FeedbackItem, feedback_id)
    if feedback is None:
        raise ApiError("feedback_not_found", "反馈不存在", 404)
    return feedback


def _run_detail(db: Session, run: AnalysisRun) -> AnalysisRunDetail:
    rows = db.execute(
        select(AnalysisRunItem, FeedbackItem)
        .join(FeedbackItem, FeedbackItem.id == AnalysisRunItem.feedback_id)
        .where(AnalysisRunItem.run_id == run.id)
        .order_by(AnalysisRunItem.id)
    ).all()
    items = [
        AnalysisRunItemOut(
            id=item.id,
            feedback_id=item.feedback_id,
            issue_number=feedback.issue_number,
            title=feedback.title,
            status=item.status,
            analysis_id=item.analysis_id,
            error_message=item.error_message,
            attempts=item.attempts,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item, feedback in rows
    ]
    done = run.completed_count + run.failed_count
    progress = round(done / run.total_count, 4) if run.total_count else 0.0
    return AnalysisRunDetail(
        **AnalysisRunOut.model_validate(run).model_dump(),
        items=items,
        progress=progress,
    )


def _evidence_with_quality(analysis: FeedbackAnalysis) -> dict | None:
    """Return stored validation, deriving quality for pre-3.7 rows on read.

    Legacy analyses did not compute the quality block.  We derive it from the
    already stored checks and structured result; the database row is untouched.
    """
    validation = analysis.evidence_validation
    if not validation:
        return validation
    if validation.get("quality"):
        enriched = _quality_out(validation["quality"])
        return {**validation, "quality": enriched}
    structured = analysis.structured_result or {}
    quotes = [dict(check) for check in validation.get("checks", [])]
    quality = assess_quotes(
        quotes,
        core_problem=structured.get("core_problem") or analysis.core_problem or "",
        units=structured.get("problem_units") or [],
    )
    return {**validation, "quality": _quality_out(quality)}


def _quality_out(quality: dict) -> dict:
    """补齐前端消费的质量字段：可用引用比例与总引用数。"""
    enriched = dict(quality)
    total = int(enriched.get("total") or 0)
    acceptable = int(enriched.get("acceptable_count") or 0)
    enriched.setdefault("total_quotes", total)
    enriched.setdefault("usable_quotes", round(acceptable / total, 2) if total else 0.0)
    enriched.setdefault("requires_manual_review", enriched.get("verdict") in ("weak", "insufficient"))
    return enriched


def _analysis_out(
    analysis: FeedbackAnalysis,
    feedback: FeedbackItem | None = None,
    *,
    include_raw: bool = False,
) -> AnalysisOut | AnalysisDetail:
    payload = {
        "id": analysis.id,
        "feedback_id": analysis.feedback_id,
        "analysis_run_id": analysis.analysis_run_id,
        "prompt_version": analysis.prompt_version,
        "provider": analysis.provider,
        "model": analysis.model,
        "analysis_status": analysis.analysis_status,
        "feedback_type": analysis.feedback_type,
        "feedback_nature": analysis.feedback_nature,
        "feedback_nature_label": nature_label(analysis.feedback_nature),
        "feedback_type_label": analysis.feedback_type,
        "feedback_subtype": analysis.feedback_subtype,
        "feedback_subtype_label": subtype_label(analysis.feedback_subtype),
        "summary": analysis.summary,
        "core_problem": analysis.core_problem,
        "structured_result": analysis.structured_result,
        "evidence_validation_status": analysis.evidence_validation_status,
        "evidence_validation": _evidence_with_quality(analysis),
        "review_status": analysis.review_status,
        "reviewed_result": analysis.reviewed_result,
        "review_note": analysis.review_note,
        "review_history": analysis.review_history or [],
        "reviewed_at": analysis.reviewed_at,
        "error_message": analysis.error_message,
        "latency_ms": analysis.latency_ms,
        "prompt_tokens": analysis.prompt_tokens,
        "completion_tokens": analysis.completion_tokens,
        "total_tokens": analysis.total_tokens,
        "finish_reason": analysis.finish_reason,
        "created_at": analysis.created_at,
        "updated_at": analysis.updated_at,
        "effective_result": effective_result(analysis),
        "feedback_issue_number": feedback.issue_number if feedback else None,
        "feedback_title": feedback.title if feedback else None,
    }
    if include_raw:
        return AnalysisDetail(**payload, raw_model_output=analysis.raw_model_output)
    return AnalysisOut(**payload)


# ---------------------------------------------------------------------------
# Single / batch analysis
# ---------------------------------------------------------------------------
@router.post(
    "/feedback/{feedback_id}/analyze",
    response_model=AnalysisRunDetail,
    status_code=202,
    summary="对单条反馈发起 AI 分析",
)
def analyze_feedback(
    feedback_id: int = Path(..., ge=1),
    request: Request = None,  # type: ignore[assignment]
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    db: Session = Depends(get_db),
) -> AnalysisRunDetail:
    assert request is not None and background_tasks is not None
    _require_feedback(db, feedback_id)
    provider = _resolve_provider(request)

    busy = busy_feedback_ids(db, [feedback_id])
    if busy:
        raise ApiError(
            "analysis_in_progress",
            "该反馈正在分析中，请等待当前任务完成",
            409,
            {"feedback_ids": busy},
        )

    settings = get_settings()
    run = create_run(
        db,
        [feedback_id],
        mode="single",
        provider_name=provider.name,
        model=provider.model,
        prompt_version=settings.prompt_version,
    )
    background_tasks.add_task(process_run, run.id, _background_factory(request))
    return _run_detail(db, run)


@router.post(
    "/analysis/runs",
    response_model=AnalysisRunDetail,
    status_code=202,
    summary="批量发起 AI 分析（最多 20 条）",
)
def create_analysis_run(
    payload: AnalysisCreateRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> AnalysisRunDetail:
    settings = get_settings()
    feedback_ids = list(dict.fromkeys(payload.feedback_ids))
    if len(feedback_ids) > settings.analysis_batch_limit:
        raise ApiError(
            "batch_too_large",
            f"一次最多分析 {settings.analysis_batch_limit} 条反馈",
            422,
            {"limit": settings.analysis_batch_limit, "requested": len(feedback_ids)},
        )

    existing = set(
        db.scalars(select(FeedbackItem.id).where(FeedbackItem.id.in_(feedback_ids))).all()
    )
    missing = [fid for fid in feedback_ids if fid not in existing]
    if missing:
        raise ApiError(
            "feedback_not_found",
            "部分反馈不存在",
            404,
            {"missing_feedback_ids": missing},
        )

    busy = busy_feedback_ids(db, feedback_ids)
    if busy:
        raise ApiError(
            "analysis_in_progress",
            "部分反馈正在分析中，请等待当前任务完成",
            409,
            {"feedback_ids": busy},
        )

    provider = _resolve_provider(request)
    run = create_run(
        db,
        feedback_ids,
        mode="batch" if len(feedback_ids) > 1 else "single",
        provider_name=provider.name,
        model=provider.model,
        prompt_version=settings.prompt_version,
    )
    background_tasks.add_task(process_run, run.id, _background_factory(request))
    return _run_detail(db, run)


@router.get("/analysis/runs", response_model=AnalysisRunListResponse, summary="最近分析任务")
def list_runs(
    db: Session = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
) -> AnalysisRunListResponse:
    runs = db.scalars(
        select(AnalysisRun).order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc()).limit(limit)
    ).all()
    return AnalysisRunListResponse(items=[AnalysisRunOut.model_validate(r) for r in runs])


@router.get("/analysis/runs/{run_id}", response_model=AnalysisRunDetail, summary="分析任务进度")
def get_run(run_id: int = Path(..., ge=1), db: Session = Depends(get_db)) -> AnalysisRunDetail:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise ApiError("analysis_run_not_found", "分析任务不存在", 404)
    return _run_detail(db, run)


@router.post(
    "/analysis/runs/{run_id}/retry",
    response_model=AnalysisRunDetail,
    status_code=202,
    summary="重试任务中失败的反馈",
)
def retry_run(
    run_id: int = Path(..., ge=1),
    request: Request = None,  # type: ignore[assignment]
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    db: Session = Depends(get_db),
) -> AnalysisRunDetail:
    assert request is not None and background_tasks is not None
    run = db.get(AnalysisRun, run_id)
    if run is None:
        raise ApiError("analysis_run_not_found", "分析任务不存在", 404)
    if run.status in ("queued", "running"):
        raise ApiError("analysis_in_progress", "任务仍在进行中，无法重试", 409)

    failed_ids = list(
        db.scalars(
            select(AnalysisRunItem.feedback_id).where(
                AnalysisRunItem.run_id == run_id, AnalysisRunItem.status == "failed"
            )
        ).all()
    )
    if not failed_ids:
        raise ApiError("nothing_to_retry", "该任务没有失败的反馈", 409)

    busy = busy_feedback_ids(db, failed_ids)
    if busy:
        raise ApiError(
            "analysis_in_progress",
            "部分反馈正在分析中，请稍后重试",
            409,
            {"feedback_ids": busy},
        )

    provider = _resolve_provider(request)
    settings = get_settings()
    new_run = create_run(
        db,
        failed_ids,
        mode="retry",
        provider_name=provider.name,
        model=provider.model,
        prompt_version=settings.prompt_version,
    )
    background_tasks.add_task(process_run, new_run.id, _background_factory(request))
    return _run_detail(db, new_run)


# ---------------------------------------------------------------------------
# Analysis results, history and review
# ---------------------------------------------------------------------------
@router.get(
    "/feedback/{feedback_id}/analysis",
    response_model=AnalysisDetail,
    summary="反馈的最新分析结果",
)
def latest_analysis(
    feedback_id: int = Path(..., ge=1), db: Session = Depends(get_db)
) -> AnalysisDetail:
    feedback = _require_feedback(db, feedback_id)
    analysis = db.scalars(
        select(FeedbackAnalysis)
        .where(FeedbackAnalysis.feedback_id == feedback_id)
        .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
        .limit(1)
    ).first()
    if analysis is None:
        raise ApiError("analysis_not_found", "该反馈还没有分析结果", 404)
    return _analysis_out(analysis, feedback, include_raw=True)  # type: ignore[return-value]


@router.get(
    "/feedback/{feedback_id}/analyses",
    response_model=AnalysisHistoryResponse,
    summary="反馈的历史分析记录",
)
def analysis_history(
    feedback_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
    limit: int = Query(20, ge=1, le=100),
) -> AnalysisHistoryResponse:
    _require_feedback(db, feedback_id)
    rows = db.scalars(
        select(FeedbackAnalysis)
        .where(FeedbackAnalysis.feedback_id == feedback_id)
        .order_by(FeedbackAnalysis.created_at.desc(), FeedbackAnalysis.id.desc())
        .limit(limit)
    ).all()
    return AnalysisHistoryResponse(
        items=[_analysis_out(row) for row in rows],  # type: ignore[list-item]
        latest_id=rows[0].id if rows else None,
    )


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetail, summary="分析结果详情")
def get_analysis(
    analysis_id: int = Path(..., ge=1), db: Session = Depends(get_db)
) -> AnalysisDetail:
    analysis = db.get(FeedbackAnalysis, analysis_id)
    if analysis is None:
        raise ApiError("analysis_not_found", "分析结果不存在", 404)
    feedback = db.get(FeedbackItem, analysis.feedback_id)
    return _analysis_out(analysis, feedback, include_raw=True)  # type: ignore[return-value]


@router.post(
    "/analyses/{analysis_id}/review",
    response_model=AnalysisDetail,
    summary="人工审核 / 修改 / 拒绝分析结果",
)
def review_analysis(
    payload: ReviewRequest,
    analysis_id: int = Path(..., ge=1),
    db: Session = Depends(get_db),
) -> AnalysisDetail:
    analysis = db.get(FeedbackAnalysis, analysis_id)
    if analysis is None:
        raise ApiError("analysis_not_found", "分析结果不存在", 404)
    feedback = db.get(FeedbackItem, analysis.feedback_id)
    if feedback is None:
        raise ApiError("feedback_not_found", "反馈不存在", 404)

    if payload.action in ("confirm", "modify") and analysis.analysis_status != "success":
        raise ApiError("analysis_not_successful", "失败的分析结果不能确认，请先重新分析", 409)

    now = datetime.now(timezone.utc)
    previous_status = analysis.review_status

    if payload.action == "modify":
        if not payload.reviewed_result:
            raise ApiError("invalid_reviewed_result", "修改结果不能为空", 422)
        try:
            result = AnalysisResult.model_validate(payload.reviewed_result)
        except Exception as exc:
            first_line = str(exc).splitlines()[0] if str(exc) else "结构不合法"
            raise ApiError(
                "invalid_reviewed_result",
                f"修改后的分析结果结构不合法：{first_line}",
                422,
            ) from None
        validation = validate_evidence(result, feedback.body)
        reviewed = result.model_dump(mode="json")
        reviewed["evidence_validation"] = validation
        analysis.reviewed_result = reviewed
        analysis.review_status = "modified"
    elif payload.action == "confirm":
        analysis.review_status = "confirmed"
    elif payload.action == "reject":
        if not payload.note or not payload.note.strip():
            raise ApiError("review_note_required", "拒绝分析结果时必须填写原因", 422)
        analysis.review_status = "rejected"
    else:  # needs_recheck
        analysis.review_status = "needs_recheck"

    if payload.note is not None:
        analysis.review_note = payload.note.strip() or None
    analysis.reviewed_at = now
    analysis.review_history = append_review_history(
        analysis,
        {
            "action": payload.action,
            "previous_status": previous_status,
            "next_status": analysis.review_status,
            "note": payload.note,
            "at": now.isoformat(),
        },
    )
    db.commit()
    db.refresh(analysis)
    return _analysis_out(analysis, feedback, include_raw=True)  # type: ignore[return-value]
