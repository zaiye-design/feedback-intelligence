import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal
from app.models import FeedbackAnalysis, FeedbackItem

FIDS = {
    346, 354, 355, 357, 361, 363, 365, 366, 369, 372, 375, 380, 381, 383, 410, 412,
    426, 449, 454, 465, 476, 481, 486, 491, 496, 499, 504, 506, 519, 520, 526, 535,
    541, 548, 559, 567, 568, 569, 572, 581, 582, 591, 594, 596, 597, 607, 625, 634,
    640, 645,
}

with SessionLocal() as db:
    rows = (
        db.query(FeedbackItem, FeedbackAnalysis)
        .join(FeedbackAnalysis, FeedbackAnalysis.feedback_id == FeedbackItem.id)
        .filter(
            FeedbackItem.id.in_(FIDS),
            FeedbackAnalysis.prompt_version == "stage3.7-v1",
            FeedbackAnalysis.analysis_status == "success",
        )
        .order_by(FeedbackItem.issue_number)
        .all()
    )
    print("rows", len(rows))
    for item, analysis in rows:
        if item.issue_number == 19830:
            continue
        sr = analysis.structured_result or {}
        labels = item.labels or []
        if isinstance(labels, str):
            labels = [labels]
        print(
            item.issue_number,
            analysis.feedback_type,
            analysis.feedback_subtype,
            "|",
            (item.title or "")[:60],
            "|",
            ",".join(str(x) for x in labels)[:46],
            "| units",
            len(sr.get("problem_units") or []),
            "| quotes",
            len(sr.get("evidence_quotes") or []),
        )
