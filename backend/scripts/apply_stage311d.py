"""Stage 3.11-D: re-apply the calibration review flag to batch #4 in place.

Only ``needs_human_review`` and ``reason_codes`` may change; the eight
dimension verdicts, evaluability and overall verdict must stay identical.
Run with ``--dry-run`` first.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal
from app.models import (
    AutoCalibrationBatch,
    AutoEvaluationCalibration,
    AutoEvaluationResult,
    FeedbackAnalysis,
    FeedbackItem,
)
from app.services.auto_calibration import calibrate_result

BATCH_ID = 4


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--batch-id", type=int, default=BATCH_ID)
    args = parser.parse_args()

    db = SessionLocal()
    try:
        batch = db.get(AutoCalibrationBatch, args.batch_id)
        if batch is None:
            raise SystemExit(f"batch {args.batch_id} not found")
        rows = list(
            db.query(AutoEvaluationCalibration)
            .filter(AutoEvaluationCalibration.batch_id == args.batch_id)
            .order_by(AutoEvaluationCalibration.id)
        )
        print(f"batch #{batch.id} rows={len(rows)} review={batch.needs_review_count}")

        changes = []
        review = 0
        for row in rows:
            result = db.get(AutoEvaluationResult, row.result_id)
            analysis = db.get(FeedbackAnalysis, row.analysis_id)
            if result is None or analysis is None:
                raise SystemExit(f"calibration {row.id} references missing rows")
            feedback = db.get(FeedbackItem, analysis.feedback_id)
            if feedback is None:
                raise SystemExit(f"feedback {analysis.feedback_id} missing")

            fresh = calibrate_result(
                dimensions=result.dimensions or {},
                rule_findings=result.rule_findings or {},
                analysis=analysis,
                body=feedback.body,
            )

            if fresh["overall_verdict"] != row.overall_verdict:
                raise SystemExit(
                    f"overall changed for analysis {row.analysis_id}: "
                    f"{row.overall_verdict} -> {fresh['overall_verdict']}"
                )
            for key, dimension in fresh["dimensions"].items():
                old = (row.dimensions or {}).get(key) or {}
                if old.get("verdict") != dimension.get("verdict"):
                    raise SystemExit(
                        f"verdict changed for analysis {row.analysis_id} {key}: "
                        f"{old.get('verdict')} -> {dimension.get('verdict')}"
                    )
                if bool(old.get("evaluable")) != bool(dimension.get("evaluable")):
                    raise SystemExit(
                        f"evaluability changed for analysis {row.analysis_id} {key}"
                    )

            if fresh["needs_human_review"]:
                review += 1
            if row.needs_human_review != fresh["needs_human_review"] or list(
                row.reason_codes or []
            ) != list(fresh["reason_codes"]):
                changes.append(
                    {
                        "analysis_id": row.analysis_id,
                        "review": f"{row.needs_human_review} -> {fresh['needs_human_review']}",
                        "reasons": f"{row.reason_codes} -> {fresh['reason_codes']}",
                    }
                )
                if not args.dry_run:
                    row.needs_human_review = fresh["needs_human_review"]
                    row.reason_codes = fresh["reason_codes"]

        print(f"changes={len(changes)} new_review_count={review}")
        for item in changes:
            print("  analysis", item["analysis_id"], item["review"], item["reasons"])

        if not args.dry_run:
            batch.needs_review_count = review
            db.commit()
            print("committed")
        else:
            db.rollback()
            print("dry-run: rolled back")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
