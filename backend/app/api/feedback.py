"""Feedback list and detail endpoints with filtering, paging and facets."""

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.models import AnalysisRun, AnalysisRunItem, FeedbackAnalysis, FeedbackItem
from app.schemas import (
    AnalysisSummary,
    FacetValue,
    Facets,
    FeedbackDetail,
    FeedbackListItem,
    FeedbackListResponse,
    Pagination,
)

router = APIRouter(tags=["feedback"])

SORT_MAP = {
    "created_desc": (FeedbackItem.issue_created_at.desc().nulls_last(), FeedbackItem.id.desc()),
    "created_asc": (FeedbackItem.issue_created_at.asc().nulls_last(), FeedbackItem.id.asc()),
    "updated_desc": (FeedbackItem.issue_updated_at.desc().nulls_last(), FeedbackItem.id.desc()),
    "comments_desc": (FeedbackItem.comment_count.desc(), FeedbackItem.id.desc()),
}

REVIEW_FILTERS = {"pending", "confirmed", "modified", "rejected", "needs_recheck"}

# One row per feedback: its most recent analysis (successful or failed).
LATEST_ANALYSIS = (
    select(
        FeedbackAnalysis.id.label("analysis_id"),
        FeedbackAnalysis.feedback_id.label("analysis_feedback_id"),
        FeedbackAnalysis.analysis_status.label("analysis_status"),
        FeedbackAnalysis.review_status.label("review_status"),
        FeedbackAnalysis.feedback_type.label("feedback_type"),
        FeedbackAnalysis.provider.label("analysis_provider"),
        FeedbackAnalysis.model.label("analysis_model"),
        FeedbackAnalysis.evidence_validation_status.label("evidence_status"),
        FeedbackAnalysis.created_at.label("analysis_created_at"),
    )
    .distinct(FeedbackAnalysis.feedback_id)
    .order_by(
        FeedbackAnalysis.feedback_id,
        FeedbackAnalysis.created_at.desc(),
        FeedbackAnalysis.id.desc(),
    )
    .subquery("latest_analysis")
)

LATEST_JOIN = LATEST_ANALYSIS.c.analysis_feedback_id == FeedbackItem.id

ACTIVE_ITEM = (
    select(AnalysisRunItem.id)
    .join(AnalysisRun, AnalysisRun.id == AnalysisRunItem.run_id)
    .where(
        AnalysisRunItem.feedback_id == FeedbackItem.id,
        AnalysisRun.status.in_(("queued", "running")),
        AnalysisRunItem.status.in_(("pending", "running")),
    )
    .exists()
)


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.split(",") if v.strip()]


def _apply_filters(statement, title, body, keyword, state, source, label, label_mode, author):
    if title:
        statement = statement.where(FeedbackItem.title.ilike(f"%{title}%"))
    if body:
        statement = statement.where(FeedbackItem.body.ilike(f"%{body}%"))
    if keyword:
        pattern = f"%{keyword}%"
        statement = statement.where(
            or_(FeedbackItem.title.ilike(pattern), FeedbackItem.body.ilike(pattern))
        )
    states = _split_csv(state)
    if states:
        statement = statement.where(FeedbackItem.state.in_(states))
    sources = _split_csv(source)
    if sources:
        statement = statement.where(FeedbackItem.source_name.in_(sources))
    labels = _split_csv(label)
    if labels:
        if label_mode == "all":
            statement = statement.where(FeedbackItem.labels.contains(labels))
        else:
            conditions = [FeedbackItem.labels.contains([lbl]) for lbl in labels]
            statement = statement.where(or_(*conditions))
    if author:
        statement = statement.where(FeedbackItem.author.ilike(f"%{author}%"))
    return statement


def _apply_analysis_filter(statement, analysis_status: str | None):
    if not analysis_status or analysis_status == "all":
        return statement
    lat = LATEST_ANALYSIS.c
    if analysis_status == "none":
        return statement.where(lat.analysis_id.is_(None))
    if analysis_status == "analyzed":
        return statement.where(lat.analysis_id.is_not(None))
    if analysis_status == "running":
        return statement.where(ACTIVE_ITEM)
    if analysis_status == "failed":
        return statement.where(lat.analysis_status == "failed")
    if analysis_status in REVIEW_FILTERS:
        return statement.where(lat.review_status == analysis_status)
    return statement


@router.get("/feedback", response_model=FeedbackListResponse, summary="反馈列表查询")
def list_feedback(
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    title: str | None = Query(None, max_length=200, description="标题包含关键词"),
    body: str | None = Query(None, max_length=200, description="正文包含关键词"),
    keyword: str | None = Query(None, max_length=200, description="标题或正文包含关键词"),
    state: str | None = Query(None, description="状态，逗号分隔可多选"),
    source: str | None = Query(None, description="来源名称，逗号分隔可多选"),
    label: str | None = Query(None, description="标签，逗号分隔可多选"),
    label_mode: Literal["any", "all"] = Query("any", description="多标签匹配方式"),
    author: str | None = Query(None, max_length=200),
    analysis_status: Literal[
        "all",
        "none",
        "analyzed",
        "running",
        "failed",
        "pending",
        "confirmed",
        "modified",
        "rejected",
        "needs_recheck",
    ] = Query("all", description="AI 分析/审核状态筛选"),
    sort: Literal["created_desc", "created_asc", "updated_desc", "comments_desc"] = "created_desc",
) -> FeedbackListResponse:
    base = (
        select(FeedbackItem, *LATEST_ANALYSIS.c)
        .select_from(FeedbackItem)
        .outerjoin(LATEST_ANALYSIS, LATEST_JOIN)
    )
    base = _apply_filters(base, title, body, keyword, state, source, label, label_mode, author)
    base = _apply_analysis_filter(base, analysis_status)

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    total_pages = max((total + page_size - 1) // page_size, 0) if total else 0

    statement = base.order_by(*SORT_MAP[sort]).offset((page - 1) * page_size).limit(page_size)
    rows = db.execute(statement).all()

    active_ids: set[int] = set()
    feedback_ids = [row[0].id for row in rows]
    if feedback_ids:
        active_ids = set(
            db.execute(
                select(AnalysisRunItem.feedback_id)
                .join(AnalysisRun, AnalysisRun.id == AnalysisRunItem.run_id)
                .where(
                    AnalysisRunItem.feedback_id.in_(feedback_ids),
                    AnalysisRun.status.in_(("queued", "running")),
                )
                .distinct()
            ).scalars()
        )

    facet_states = db.execute(
        select(FeedbackItem.state, func.count(FeedbackItem.id))
        .group_by(FeedbackItem.state)
        .order_by(func.count(FeedbackItem.id).desc())
    ).all()
    facet_sources = db.execute(
        select(FeedbackItem.source_name, func.count(FeedbackItem.id))
        .group_by(FeedbackItem.source_name)
        .order_by(func.count(FeedbackItem.id).desc())
    ).all()
    label_expr = func.jsonb_array_elements_text(FeedbackItem.labels).label("label")
    facet_labels = db.execute(
        select(label_expr, func.count().label("cnt"))
        .select_from(FeedbackItem)
        .group_by(label_expr)
        .order_by(func.count().desc(), label_expr.asc())
        .limit(50)
    ).all()

    items: list[FeedbackListItem] = []
    for row in rows:
        item = row[0]
        analysis = None
        if row.analysis_id is not None:
            analysis = AnalysisSummary(
                id=row.analysis_id,
                analysis_status=row.analysis_status,
                review_status=row.review_status,
                feedback_type=row.feedback_type,
                provider=row.analysis_provider,
                model=row.analysis_model,
                evidence_validation_status=row.evidence_status,
                created_at=row.analysis_created_at,
            )
        items.append(_to_list_item(item, analysis, item.id in active_ids))

    return FeedbackListResponse(
        items=items,
        pagination=Pagination(
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        ),
        facets=Facets(
            states=[FacetValue(value=row[0], count=row[1]) for row in facet_states],
            sources=[FacetValue(value=row[0], count=row[1]) for row in facet_sources],
            labels=[FacetValue(value=row[0], count=row[1]) for row in facet_labels],
        ),
        applied_filters={
            "title": title,
            "body": body,
            "keyword": keyword,
            "state": _split_csv(state),
            "source": _split_csv(source),
            "label": _split_csv(label),
            "label_mode": label_mode,
            "analysis_status": analysis_status,
            "sort": sort,
        },
    )


@router.get("/feedback/{feedback_id}", response_model=FeedbackDetail, summary="反馈详情")
def get_feedback(
    feedback_id: int = Path(..., ge=1), db: Session = Depends(get_db)
) -> FeedbackDetail:
    item = db.get(FeedbackItem, feedback_id)
    if item is None:
        raise ApiError("feedback_not_found", "反馈不存在", 404)
    return FeedbackDetail(
        **_to_list_item(item, None, False).model_dump(),
        body=item.body,
        repository=item.repository,
        raw_payload=item.raw_payload,
        updated_at=item.updated_at,
        import_batch_id=item.import_batch_id,
    )


def _to_list_item(
    item: FeedbackItem,
    analysis: AnalysisSummary | None,
    analysis_active: bool,
) -> FeedbackListItem:
    body = item.body or ""
    excerpt = body[:180].replace("\\r", " ").replace("\\n", " ").strip()
    if len(body) > 180:
        excerpt += "…"
    return FeedbackListItem(
        id=item.id,
        issue_key=item.issue_key,
        issue_number=item.issue_number,
        source_type=item.source_type,
        source_name=item.source_name,
        title=item.title,
        state=item.state,
        author=item.author,
        labels=item.labels or [],
        comment_count=item.comment_count,
        url=item.url,
        issue_created_at=item.issue_created_at,
        issue_updated_at=item.issue_updated_at,
        created_at=item.created_at,
        body_excerpt=excerpt,
        analysis=analysis,
        analysis_active=analysis_active,
    )
