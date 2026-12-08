"""Dashboard statistics, computed from real database rows only."""

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AnalysisRun, FeedbackAnalysis, FeedbackItem, ImportBatch
from app.schemas import (
    RecentFeedback,
    RecentImport,
    SourceCount,
    StateCount,
    StatsOverview,
)

router = APIRouter(tags=["stats"])


@router.get("/stats/overview", response_model=StatsOverview, summary="数据总览统计")
def overview(db: Session = Depends(get_db)) -> StatsOverview:
    total = db.scalar(select(func.count()).select_from(FeedbackItem)) or 0
    imported_total = (
        db.scalar(
            select(func.count())
            .select_from(FeedbackItem)
            .where(FeedbackItem.import_batch_id.is_not(None))
        )
        or 0
    )

    state_rows = db.execute(
        select(FeedbackItem.state, func.count(FeedbackItem.id))
        .group_by(FeedbackItem.state)
        .order_by(desc(func.count(FeedbackItem.id)))
    ).all()
    by_state = [StateCount(state=row[0], count=row[1]) for row in state_rows]
    state_map = {row.state: row.count for row in by_state}

    source_rows = db.execute(
        select(FeedbackItem.source_name, func.count(FeedbackItem.id))
        .group_by(FeedbackItem.source_name)
        .order_by(desc(func.count(FeedbackItem.id)))
    ).all()
    by_source = [SourceCount(source=row[0], count=row[1]) for row in source_rows]

    label_total = (
        db.scalar(
            text(
                "SELECT count(DISTINCT label) FROM feedback_items, "
                "jsonb_array_elements_text(feedback_items.labels) AS label"
            )
        )
        or 0
    )

    last_import_at = db.scalar(
        select(func.max(ImportBatch.completed_at)).where(ImportBatch.status == "completed")
    )

    recent_imports = db.scalars(
        select(ImportBatch).order_by(desc(ImportBatch.created_at)).limit(5)
    ).all()

    recent_feedback = db.scalars(
        select(FeedbackItem)
        .order_by(desc(FeedbackItem.issue_created_at).nulls_last(), desc(FeedbackItem.id))
        .limit(5)
    ).all()

    analyzed_feedback = (
        db.scalar(
            select(func.count(func.distinct(FeedbackAnalysis.feedback_id))).where(
                FeedbackAnalysis.analysis_status == "success"
            )
        )
        or 0
    )
    pending_review = (
        db.scalar(
            select(func.count())
            .select_from(FeedbackAnalysis)
            .where(
                FeedbackAnalysis.analysis_status == "success",
                FeedbackAnalysis.review_status == "pending",
            )
        )
        or 0
    )
    failed_analyses = (
        db.scalar(
            select(func.count())
            .select_from(FeedbackAnalysis)
            .where(FeedbackAnalysis.analysis_status == "failed")
        )
        or 0
    )
    analysis_runs = db.scalar(select(func.count()).select_from(AnalysisRun)) or 0

    return StatsOverview(
        total_feedback=total,
        imported_total=imported_total,
        open_issues=state_map.get("open", 0),
        closed_issues=state_map.get("closed", 0),
        other_issues=max(total - state_map.get("open", 0) - state_map.get("closed", 0), 0),
        source_count=len(by_source),
        by_source=by_source,
        by_state=by_state,
        label_total=label_total,
        last_import_at=last_import_at,
        recent_imports=[
            RecentImport(
                id=b.id,
                filename=b.filename,
                status=b.status,
                total_rows=b.total_rows,
                imported_count=b.imported_count,
                skipped_count=b.skipped_count,
                failed_count=b.failed_count,
                created_at=b.created_at,
                completed_at=b.completed_at,
            )
            for b in recent_imports
        ],
        recent_feedback=[
            RecentFeedback(
                id=item.id,
                issue_number=item.issue_number,
                title=item.title,
                state=item.state,
                source_name=item.source_name,
                author=item.author,
                created_at=item.issue_created_at or item.created_at,
            )
            for item in recent_feedback
        ],
        has_data=total > 0,
        analyzed_feedback=analyzed_feedback,
        pending_review=pending_review,
        failed_analyses=failed_analyses,
        analysis_runs=analysis_runs,
    )
