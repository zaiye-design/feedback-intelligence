"""P4.1 product insight endpoints (offline, deterministic)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Query

from app.errors import ApiError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import FeedbackItem, InsightProblem, InsightProblemMember, InsightRelation, InsightTheme
from app.services import insights
from app.services import priority as priority_service

router = APIRouter(prefix="/insights", tags=["insights"])

EXPORT_FILES = {
    "json": ("product-insights.json", "application/json", "product-insights.json"),
    "markdown": ("product-insights-report.md", "text/markdown; charset=utf-8", "product-insights-report.md"),
    "clusters": ("problem-clusters.csv", "text/csv; charset=utf-8", "problem-clusters.csv"),
    "themes": ("theme-stats.csv", "text/csv; charset=utf-8", "theme-stats.csv"),
    "priority": ("priority.csv", "text/csv; charset=utf-8", "priority.csv"),
}


def _latest(db: Session):
    run = insights.latest_run(db)
    if run is None:
        raise ApiError(
            "insight_not_generated", "尚未生成产品洞察，请先生成", status_code=404
        )
    return run


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    run = _latest(db)
    return insights.serialise_run(db, run)


@router.post("/generate")
def generate(
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    run, reused = insights.generate(db, force=force)
    payload = insights.serialise_run(db, run)
    payload["reused"] = reused
    return payload


@router.get("/problems")
def list_problems(
    tier: str | None = Query(default=None),
    status: str | None = Query(default=None),
    module: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    run = _latest(db)
    query = db.query(InsightProblem).filter(InsightProblem.run_id == run.id)
    if tier:
        query = query.filter(InsightProblem.tier == tier)
    if status:
        query = query.filter(InsightProblem.status == status)
    if module:
        query = query.filter(InsightProblem.module == module)
    if q:
        needle = f"%{q.strip()}%"
        query = query.filter(
            or_(
                InsightProblem.name.ilike(needle),
                InsightProblem.core_problem.ilike(needle),
            )
        )
    total = query.count()
    rows = (
        query.order_by(InsightProblem.rank)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    modules = [
        row[0]
        for row in db.query(InsightProblem.module)
        .filter(InsightProblem.run_id == run.id)
        .distinct()
        .order_by(InsightProblem.module)
        .all()
    ]
    return {
        "items": [insights.problem_out(row) for row in rows],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if total else 0,
        },
        "facets": {"modules": modules, "tiers": ["high", "medium", "low"], "statuses": ["merged", "singleton"]},
    }


@router.get("/problems/{problem_id}")
def problem_detail(problem_id: int, db: Session = Depends(get_db)):
    row = db.get(InsightProblem, problem_id)
    if row is None:
        raise ApiError("insight_problem_not_found", "洞察问题不存在", status_code=404)
    payload = insights.problem_out(row)
    members = (
        db.query(InsightProblemMember, FeedbackItem)
        .join(FeedbackItem, FeedbackItem.issue_number == InsightProblemMember.issue_number)
        .filter(InsightProblemMember.problem_id == row.id)
        .order_by(InsightProblemMember.issue_number)
        .all()
    )
    payload["members"] = [
        {
            "issue_number": member.issue_number,
            "feedback_id": member.feedback_id,
            "analysis_id": member.analysis_id,
            "unit_name": member.unit_name,
            "role": member.role,
            "evidence_quote": member.evidence_quote,
            "title": item.title,
            "state": item.state,
        }
        for member, item in members
    ]
    return payload


@router.get("/themes")
def list_themes(db: Session = Depends(get_db)):
    run = _latest(db)
    rows = (
        db.query(InsightTheme)
        .filter(InsightTheme.run_id == run.id)
        .order_by(InsightTheme.issue_count.desc())
        .all()
    )
    return {"items": [insights.theme_out(row) for row in rows], "total": len(rows)}


@router.get("/relations")
def list_relations(db: Session = Depends(get_db)):
    run = _latest(db)
    rows = (
        db.query(InsightRelation)
        .filter(InsightRelation.run_id == run.id)
        .order_by(InsightRelation.id)
        .all()
    )
    return {"items": [insights.relation_out(row) for row in rows], "total": len(rows)}


@router.get("/report")
def report(db: Session = Depends(get_db)):
    run = _latest(db)
    return insights.report_payload(db, run)


PRIORITY_EXPORTS = {
    "priorities.csv": ("csv", "text/csv"),
    "priorities.json": ("json", "application/json"),
    "priority-report.md": ("markdown", "text/markdown"),
}


@router.get("/export/{kind}")
def export(kind: str, db: Session = Depends(get_db)):
    if kind == "baseline.json":
        return JSONResponse(priority_service.baseline(db))
    if kind == "narrative.json":
        return JSONResponse(priority_service.narrative(db))
    if kind in PRIORITY_EXPORTS:
        from app.services import priority as priority_service

        try:
            paths = priority_service.write_artifacts(db)
        except priority_service.InsightError as exc:
            raise ApiError(exc.code, exc.message, status_code=404) from exc
        key, media_type = PRIORITY_EXPORTS[kind]
        return FileResponse(paths[key], media_type=media_type, filename=kind)
    if kind not in EXPORT_FILES:
        raise ApiError("insight_export_not_found", "不支持的导出类型", status_code=404)
    _latest(db)
    filename, media_type, download_name = EXPORT_FILES[kind]
    path = Path(insights.ARTIFACT_DIR) / filename
    if not path.exists():
        raise ApiError(
            "insight_export_missing", "导出文件不存在，请重新生成洞察", status_code=404
        )
    return FileResponse(path, media_type=media_type, filename=download_name)
