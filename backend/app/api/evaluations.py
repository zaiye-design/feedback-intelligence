"""Stage 3.9 human evaluation workbench API."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import EvaluationCase, FeedbackAnalysis, FeedbackItem
from app.schemas_eval import CaseCreateRequest, CaseSyncRequest, EvaluationSaveRequest
from app.services import evaluations as service

router = APIRouter(prefix="/evaluations", tags=["人工评测"])


@router.get("/stats", summary="人工评测统计")
def evaluation_stats(db: Session = Depends(get_db)) -> dict:
    return service.stats(db)


@router.post("/cases/sync", summary="为已有分析的反馈批量建立评测样本")
def sync_cases(payload: CaseSyncRequest | None = None, db: Session = Depends(get_db)) -> dict:
    feedback_ids = payload.feedback_ids if payload else None
    return service.ensure_cases(db, feedback_ids)


@router.post("/cases", status_code=201, summary="建立单个评测样本")
def create_case(payload: CaseCreateRequest, db: Session = Depends(get_db)) -> dict:
    feedback = db.get(FeedbackItem, payload.feedback_id)
    if feedback is None:
        raise ApiError("feedback_not_found", "反馈不存在", 404)
    analyses = service.success_analyses(db, payload.feedback_id)
    if not analyses:
        raise ApiError("analysis_not_found", "该反馈尚无成功分析，无法建立评测样本", 422)
    existing = db.scalars(
        select(EvaluationCase).where(EvaluationCase.feedback_id == payload.feedback_id)
    ).first()
    if existing is not None:
        return service.case_summary(db, existing)
    service.ensure_cases(db, [payload.feedback_id])
    case = db.scalars(
        select(EvaluationCase).where(EvaluationCase.feedback_id == payload.feedback_id)
    ).first()
    return service.case_summary(db, case)


@router.get("/cases", summary="评测样本列表")
def list_cases(
    status: Literal["pending_review", "reviewed", "needs_recheck"] | None = None,
    issue_number: int | None = Query(default=None, ge=1),
    feedback_type: str | None = None,
    is_badcase: bool | None = None,
    prompt_version: str | None = None,
    sort: Literal["updated_desc", "updated_asc"] = "updated_desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    return service.list_cases(
        db,
        status=status,
        issue_number=issue_number,
        feedback_type=feedback_type,
        is_badcase=is_badcase,
        prompt_version=prompt_version,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.get("/cases/{case_id}", summary="评测样本详情")
def case_detail(case_id: int, db: Session = Depends(get_db)) -> dict:
    case = db.get(EvaluationCase, case_id)
    if case is None:
        raise ApiError("evaluation_case_not_found", "评测样本不存在", 404)
    return service.case_detail(db, case)


@router.put("/cases/{case_id}/evaluation", summary="保存或修订人工评测")
def save_evaluation(case_id: int, payload: EvaluationSaveRequest, db: Session = Depends(get_db)) -> dict:
    case = db.get(EvaluationCase, case_id)
    if case is None:
        raise ApiError("evaluation_case_not_found", "评测样本不存在", 404)
    service.save_evaluation(db, case, payload.model_dump())
    db.refresh(case)
    return service.case_detail(db, case)


@router.get("/cases/{case_id}/events", summary="评测审核历史")
def case_events(case_id: int, db: Session = Depends(get_db)) -> dict:
    case = db.get(EvaluationCase, case_id)
    if case is None:
        raise ApiError("evaluation_case_not_found", "评测样本不存在", 404)
    return {"items": service.events_for_case(db, case.id)}


@router.get("/prompt-versions", summary="可筛选的 Prompt 版本")
def prompt_versions(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(FeedbackAnalysis.prompt_version)
        .where(FeedbackAnalysis.analysis_status == "success")
        .distinct()
        .order_by(FeedbackAnalysis.prompt_version.desc())
    )
    return {"items": list(rows)}
