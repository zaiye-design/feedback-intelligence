"""P4.2 API: baseline, trends, priority assessments, narrative and exports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import FeedbackAnalysis, FeedbackItem, PriorityAssessment
from app.services import priority as service

router = APIRouter(prefix="/insights", tags=["insights"])


def _handle(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.InsightError as exc:
        name = "priority_not_computed" if exc.code == "priority_not_computed" else exc.code
        raise ApiError(exc.code, exc.message, status_code=404 if exc.code == "priority_not_computed" else 422) from exc


@router.get("/baseline")
def get_baseline(db: Annotated[Session, Depends(get_db)]):
    return service.baseline(db)


@router.get("/trends")
def get_trends(db: Annotated[Session, Depends(get_db)]):
    return service.trends(db)


@router.post("/priorities/compute")
def compute_priorities(db: Annotated[Session, Depends(get_db)], force: bool = False):
    return _handle(service.compute, db, force)


@router.get("/priorities/summary")
def priority_summary(db: Annotated[Session, Depends(get_db)]):
    return _handle(service.summary, db)


@router.get("/priorities")
def list_priorities(
    db: Annotated[Session, Depends(get_db)],
    level: str | None = None,
    module: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    data = _handle(service.list_assessments, db, level, module, page, page_size)
    try:
        data["summary"] = service.summary(db)
        data["summary"].pop("top", None)
    except service.InsightError:
        data["summary"] = None
    return data


@router.get("/priorities/{issue_number}")
def priority_detail(issue_number: int, db: Annotated[Session, Depends(get_db)]):
    row = (
        db.query(PriorityAssessment)
        .filter(PriorityAssessment.issue_number == issue_number)
        .first()
    )
    if row is None:
        raise ApiError("priority_not_found", "该 Issue 没有优先级评估", status_code=404)
    item = db.get(FeedbackItem, row.feedback_id)
    analysis = db.get(FeedbackAnalysis, row.analysis_id)
    return service._row_out(row, item, analysis)


@router.get("/narrative")
def get_narrative(db: Annotated[Session, Depends(get_db)]):
    return service.narrative(db)
