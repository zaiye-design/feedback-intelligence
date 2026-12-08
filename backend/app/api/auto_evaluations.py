"""Stage 3.10 automatic evaluation API (rules + LLM-as-a-judge)."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.errors import ApiError
from app.models import (
    AutoCalibrationBatch,
    AutoEvaluationCalibration,
    AutoEvaluationResult,
    AutoEvaluationRun,
    FeedbackAnalysis,
    FeedbackItem,
)
from app.services import auto_evaluation as service
from app.config import get_settings
from app.llm.mock_judge import MockJudgeProvider
from app.services.ai_config import build_provider_from_session

router = APIRouter(prefix="/auto-evaluations", tags=["自动评测"])


class AutoRunCreateRequest(BaseModel):
    analysis_ids: list[int] | None = Field(default=None, description="为空表示全部成功分析")
    idempotency_key: str | None = Field(default=None, max_length=120)


def _provider_factory(request: Request):
    override = getattr(request.app.state, "auto_eval_provider_factory", None)
    if override is not None:
        return override
    if get_settings().auto_eval_mock_judge:
        return lambda: MockJudgeProvider()

    def factory():
        db = SessionLocal()
        try:
            return build_provider_from_session(db)
        finally:
            db.close()

    return factory


@router.get("/stats", summary="自动评测统计")
def auto_stats(db: Session = Depends(get_db)) -> dict:
    return service.stats(db)


@router.post("/runs", status_code=202, summary="创建自动评测批次")
def create_run(
    payload: AutoRunCreateRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    if payload.analysis_ids is not None and not payload.analysis_ids:
        raise ApiError("validation_error", "analysis_ids 不能为空数组", 422)
    factory = _provider_factory(request)
    try:
        provider = factory()
    except Exception as exc:  # noqa: BLE001 - surface a stable error code
        code = getattr(exc, "code", "llm_not_configured")
        message = getattr(exc, "message", "模型未配置，无法执行自动评测")
        raise ApiError(code, message, 409) from exc

    run, reused = service.create_run(
        db,
        analysis_ids=payload.analysis_ids,
        mode="manual",
        idempotency_key=payload.idempotency_key,
        provider_name=provider.name,
        model=provider.model,
    )
    if not reused:
        background_tasks.add_task(service.process_run, run.id, factory)
    db.refresh(run)
    detail = service.serialise_run(run)
    detail["reused"] = reused
    return detail


@router.get("/runs", summary="自动评测历史")
def list_runs(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)) -> dict:
    runs = db.scalars(
        select(AutoEvaluationRun).order_by(AutoEvaluationRun.id.desc()).limit(limit)
    )
    return {"items": [service.serialise_run(run) for run in runs]}


@router.get("/runs/{run_id}", summary="批次详情")
def get_run(run_id: int, db: Session = Depends(get_db)) -> dict:
    run = db.get(AutoEvaluationRun, run_id)
    if run is None:
        raise ApiError("auto_eval_run_not_found", "自动评测批次不存在", 404)
    results = db.scalars(
        select(AutoEvaluationResult)
        .where(AutoEvaluationResult.run_id == run_id)
        .order_by(AutoEvaluationResult.id)
    )
    items = []
    for result in results:
        payload = service.serialise_result(result)
        analysis = db.get(FeedbackAnalysis, result.analysis_id)
        feedback = db.get(FeedbackItem, result.feedback_id)
        payload["issue_number"] = feedback.issue_number if feedback else None
        payload["prompt_version"] = analysis.prompt_version if analysis else None
        items.append(payload)
    return {**service.serialise_run(run), "items": items}


@router.post("/runs/{run_id}/retry", status_code=202, summary="重试失败样本")
def retry_run(
    run_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    factory = _provider_factory(request)
    new_run = service.retry_failed(db, run_id)
    background_tasks.add_task(service.process_run, new_run.id, factory)
    return service.serialise_run(new_run)


@router.get("/analyses/{analysis_id}", summary="单条分析的最新自动评测")
def latest_for_analysis(analysis_id: int, db: Session = Depends(get_db)) -> dict:
    analysis = db.get(FeedbackAnalysis, analysis_id)
    if analysis is None:
        raise ApiError("analysis_not_found", "分析记录不存在", 404)
    result = service.latest_result(db, analysis_id)
    if result is None:
        raise ApiError("auto_evaluation_not_found", "该分析尚无成功的自动评测", 404)
    return service.serialise_result(result)


@router.get("/analyses/{analysis_id}/history", summary="单条分析的自动评测历史")
def history_for_analysis(analysis_id: int, db: Session = Depends(get_db)) -> dict:
    analysis = db.get(FeedbackAnalysis, analysis_id)
    if analysis is None:
        raise ApiError("analysis_not_found", "分析记录不存在", 404)
    items = [service.serialise_result(item) for item in service.results_for_analysis(db, analysis_id)]
    return {"items": items, "latest_id": items[0]["id"] if items else None}


# ---------------------------------------------------------------------------
# Stage 3.11-B: offline calibration (rules only, no model calls)
# ---------------------------------------------------------------------------

from app.services import auto_calibration as calibration_service  # noqa: E402


@router.post("/calibrations", status_code=201, summary="生成离线校准批次")
def create_calibration(
    force: bool = False,
    method_version: str = calibration_service.METHOD_VERSION,
    db: Session = Depends(get_db),
) -> dict:
    batch, reused = calibration_service.create_batch(db, force=force, method_version=method_version)
    current = calibration_service.current_batch(db)
    return {
        "batch": calibration_service.serialise_batch(
            db, batch, current_id=current.id if current else None
        ),
        "reused": reused,
    }


@router.get("/calibrations/batches", summary="校准批次历史与替代关系")
def calibration_batches(db: Session = Depends(get_db)) -> dict:
    items = calibration_service.list_batches(db)
    current = next((item for item in items if item["is_current"]), None)
    return {"items": items, "current_batch_id": current["id"] if current else None}


@router.get("/calibrations/stats", summary="校准统计")
def calibration_stats(db: Session = Depends(get_db)) -> dict:
    return calibration_service.batch_stats(db)


@router.get("/calibrations/latest", summary="最新校准批次明细")
def calibration_latest(db: Session = Depends(get_db)) -> dict:
    batch = calibration_service.latest_batch(db)
    if batch is None:
        return {"batch": None, "items": []}
    rows = list(
        db.scalars(
            select(AutoEvaluationCalibration)
            .where(AutoEvaluationCalibration.batch_id == batch.id)
            .order_by(AutoEvaluationCalibration.id)
        )
    )
    return {
        "batch": {
            "id": batch.id,
            "method_version": batch.method_version,
            "total": batch.total_count,
            "changed": batch.changed_count,
            "needs_review": batch.needs_review_count,
            "created_at": batch.created_at.isoformat() if batch.created_at else None,
        },
        "items": [calibration_service.serialise(row) for row in rows],
    }


@router.get("/results/{result_id}/calibration", summary="单条自动评测的校准结果")
def calibration_for_result(result_id: int, db: Session = Depends(get_db)) -> dict:
    row = calibration_service.latest_for_result(db, result_id)
    if row is None:
        raise ApiError("calibration_not_found", "该自动评测结果尚未校准", 404)
    return calibration_service.serialise(row)


@router.get("/analyses/{analysis_id}/calibration", summary="按分析查询校准结果")
def calibration_for_analysis(analysis_id: int, db: Session = Depends(get_db)) -> dict:
    row = calibration_service.latest_for_analysis(db, analysis_id)
    if row is None:
        raise ApiError("calibration_not_found", "该分析尚未校准", 404)
    return calibration_service.serialise(row)
