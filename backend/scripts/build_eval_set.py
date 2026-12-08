"""Build the reusable Stage 3.7 evaluation set from the 12 real analyses.

The set intentionally separates three sources of truth:

* ``model_output``   — what DeepSeek actually returned (never treated as truth).
* ``human_labels``   — only labels a human explicitly confirmed; everything else
  stays ``pending_review`` so nobody can mistake model output for ground truth.
* ``badcase``        — known issues reported during Stage 3.6 review.

Run: backend/.venv/Scripts/python.exe scripts/build_eval_set.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import FeedbackAnalysis, FeedbackItem  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "backend" / "eval" / "stage37_dataset.json"

ISSUES = [25919, 19816, 19865, 19862, 19891, 19899, 19847, 19842, 19859, 19827, 19877, 19830]

# Only explicitly confirmed labels.  Everything else must stay pending_review.
HUMAN_LABELS: dict[int, dict] = {
    19830: {
        "feedback_nature": "internal_audit",
        "note": "用户明确指出这是内部审计任务，不应归为产品功能需求",
        "confirmed_by": "user_report + body_review",
    },
    19862: {
        "feedback_subtype": "agent_workspace_root",
        "note": "用户指出模型输出英文 slug；正文讨论 Agent 工作区根目录选择",
        "confirmed_by": "user_report + body_review",
    },
}

KNOWN_BADCASES = {
    19830: {"category": "classification", "problem": "内部审计任务被归为功能需求"},
    19862: {"category": "subtype", "problem": "子类型输出英文 slug workspace_root_validation"},
    19899: {"category": "evidence", "problem": "引用仅含 Windows / v2.0.9 等低信息片段"},
}


def main() -> int:
    db = SessionLocal()
    try:
        rows = []
        for issue in ISSUES:
            feedback = db.execute(
                select(FeedbackItem).where(FeedbackItem.issue_number == issue)
            ).scalar_one_or_none()
            if feedback is None:
                raise SystemExit(f"missing feedback #{issue}")
            analysis = db.execute(
                select(FeedbackAnalysis)
                .where(
                    FeedbackAnalysis.feedback_id == feedback.id,
                    FeedbackAnalysis.analysis_status == "success",
                )
                .order_by(FeedbackAnalysis.created_at.desc())
                .limit(1)
            ).scalar_one_or_none()
            if analysis is None:
                raise SystemExit(f"missing successful analysis for #{issue}")

            human = HUMAN_LABELS.get(issue, {})
            rows.append(
                {
                    "issue_number": issue,
                    "feedback_id": feedback.id,
                    "analysis_id": analysis.id,
                    "title": feedback.title,
                    "body": feedback.body,
                    "labels": feedback.labels,
                    "state": feedback.state,
                    "human_labels": {
                        "feedback_type": human.get("feedback_type"),
                        "feedback_nature": human.get("feedback_nature"),
                        "feedback_subtype": human.get("feedback_subtype"),
                        "status": "confirmed" if human else "pending_review",
                        "note": human.get("note"),
                        "confirmed_by": human.get("confirmed_by"),
                    },
                    "model_output": {
                        "provider": analysis.provider,
                        "model": analysis.model,
                        "feedback_type": analysis.feedback_type,
                        "feedback_nature": analysis.feedback_nature,
                        "feedback_subtype": analysis.feedback_subtype,
                        "core_problem": analysis.core_problem,
                        "evidence_quotes": [
                            {"quote": c.get("quote"), "supports": c.get("supports")}
                            for c in (analysis.evidence_validation or {}).get("checks", [])
                        ],
                        "evidence_validation_status": analysis.evidence_validation_status,
                    },
                    "badcase": KNOWN_BADCASES.get(issue),
                    "eval_status": "pending_review",
                }
            )
    finally:
        db.close()

    payload = {
        "version": "stage3.7-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "12 real DeepSeek analyses persisted during Stage 3.6",
        "issues": ISSUES,
        "human_review_note": (
            "只记录人工明确确认过的标签；其余字段保持 null/pending_review，"
            "禁止把模型输出当作人工标准答案。"
        ),
        "items": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT} ({len(rows)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
