"""Stage 3.7: old/new analysis compatibility and taxonomy persistence."""

from __future__ import annotations

from datetime import datetime, timezone

from app.models import FeedbackAnalysis


def _legacy_row(db_session, feedback, *, subtype: str = "workspace_root_validation") -> FeedbackAnalysis:
    row = FeedbackAnalysis(
        feedback_id=feedback.id,
        prompt_version="stage2-v1",
        provider="deepseek",
        model="deepseek-flash",
        analysis_status="success",
        feedback_type="Bug",
        feedback_nature=None,  # column did not exist in the old schema
        feedback_subtype=subtype,
        summary="旧版摘要",
        core_problem="旧版核心问题",
        structured_result={"feedback_type": "Bug", "summary": "旧版摘要"},
        evidence_validation_status="valid",
        evidence_validation={"status": "valid", "total": 1, "valid": 1, "checks": []},
        review_status="pending",
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    return row


def test_legacy_analysis_is_still_readable(mock_client, db_session):
    from tests.stage2_helpers import seed_feedback

    item = seed_feedback(db_session, 920001)
    row = _legacy_row(db_session, item)

    response = mock_client.get(f"/api/analyses/{row.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["feedback_nature"] is None
    assert body["structured_result"]["summary"] == "旧版摘要"
    # Legacy slug is normalised for display, not rewritten in the database.
    assert body["feedback_subtype"] == "workspace_root_validation"
    assert body["feedback_subtype_label"] == "Agent 工作区根目录"


def test_new_analysis_writes_nature_and_keeps_history(mock_client, db_session):
    from tests.stage2_helpers import seed_feedback
    from tests.test_analysis_api import _analyze

    item = seed_feedback(
        db_session,
        920002,
        title="内部审计任务：检查仓库依赖",
        body="这是一次内部审计，用于检查依赖版本，不面向终端用户。",
    )
    legacy = _legacy_row(db_session, item)

    run = _analyze(mock_client, db_session, item.id)
    assert run["status"] == "completed"

    history = mock_client.get(f"/api/feedback/{item.id}/analyses").json()["items"]
    assert len(history) == 2
    latest, old = history[0], history[1]
    assert latest["id"] != legacy.id
    assert latest["feedback_nature"] == "internal_audit"
    assert latest["feedback_subtype"] == "internal_audit_task"
    assert latest["feedback_subtype_label"] == "内部审计任务"
    assert old["structured_result"]["summary"] == "旧版摘要"


def test_review_of_new_analysis_preserves_nature(mock_client, db_session):
    from tests.stage2_helpers import seed_feedback
    from tests.test_analysis_api import _analyze

    item = seed_feedback(db_session, 920003)
    run = _analyze(mock_client, db_session, item.id)
    analysis_id = run["items"][0]["analysis_id"]

    detail = mock_client.get(f"/api/analyses/{analysis_id}").json()
    reviewed = dict(detail["structured_result"])
    reviewed["core_problem"] = "人工修正后的核心问题"

    response = mock_client.post(
        f"/api/analyses/{analysis_id}/review",
        json={"action": "modify", "reviewed_result": reviewed, "note": "人工修正"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "modified"
    assert body["structured_result"]["core_problem"] != "人工修正后的核心问题"
    assert body["effective_result"]["core_problem"] == "人工修正后的核心问题"
