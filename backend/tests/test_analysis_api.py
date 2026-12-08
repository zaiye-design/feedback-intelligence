"""End-to-end analysis API tests against PostgreSQL with a mock provider."""

from __future__ import annotations

import json

from app.llm.base import LLMTimeout
from app.models import AnalysisRun, AnalysisRunItem
from tests.stage2_helpers import ScriptedProvider, make_result_payload, seed_feedback


def _run(client, db_session, run_id: int) -> dict:
    db_session.expire_all()
    response = client.get(f"/api/analysis/runs/{run_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _analyze(client, db_session, feedback_id: int) -> dict:
    response = client.post(f"/api/feedback/{feedback_id}/analyze")
    assert response.status_code == 202, response.text
    return _run(client, db_session, response.json()["id"])


def test_single_analysis_end_to_end(mock_client, db_session):
    item = seed_feedback(db_session, 910001)
    original_body = item.body

    run = _analyze(mock_client, db_session, item.id)
    assert run["status"] == "completed"
    assert run["completed_count"] == 1
    assert run["failed_count"] == 0
    assert run["progress"] == 1.0
    assert run["items"][0]["status"] == "success"
    analysis_id = run["items"][0]["analysis_id"]

    latest = mock_client.get(f"/api/feedback/{item.id}/analysis")
    assert latest.status_code == 200
    body = latest.json()
    assert body["id"] == analysis_id
    assert body["analysis_status"] == "success"
    assert body["provider"] == "mock"
    assert body["structured_result"]["feedback_type"] == "Bug"
    assert body["structured_result"]["root_causes"]
    assert body["evidence_validation_status"] == "valid"
    assert body["evidence_validation"]["checks"][0]["valid"] is True
    assert body["review_status"] == "pending"
    assert body["raw_model_output"]
    assert body["total_tokens"] and body["total_tokens"] > 0
    assert body["prompt_tokens"] and body["completion_tokens"]
    assert body["finish_reason"] == "stop"

    # Original feedback was never modified by analysis.
    detail = mock_client.get(f"/api/feedback/{item.id}").json()
    assert detail["body"] == original_body

    history = mock_client.get(f"/api/feedback/{item.id}/analyses").json()
    assert history["latest_id"] == analysis_id
    assert len(history["items"]) == 1


def test_multiple_analyses_keep_history(mock_client, db_session):
    item = seed_feedback(db_session, 910002)
    first = _analyze(mock_client, db_session, item.id)
    first_analysis_id = first["items"][0]["analysis_id"]
    second = _analyze(mock_client, db_session, item.id)
    second_analysis_id = second["items"][0]["analysis_id"]
    assert first_analysis_id != second_analysis_id

    history = mock_client.get(f"/api/feedback/{item.id}/analyses").json()
    assert [row["id"] for row in history["items"]] == [second_analysis_id, first_analysis_id]
    assert history["items"][1]["structured_result"]["feedback_type"] == "Bug"

    detail = mock_client.get(f"/api/analyses/{first_analysis_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == first_analysis_id


def test_batch_analysis_completes_all_items(mock_client, db_session):
    a = seed_feedback(db_session, 910003, title="应用崩溃", body="应用启动后崩溃。")
    b = seed_feedback(
        db_session,
        910004,
        title="希望支持深色模式",
        body="希望支持深色模式。",
        labels=["enhancement"],
    )
    response = mock_client.post("/api/analysis/runs", json={"feedback_ids": [a.id, b.id]})
    assert response.status_code == 202, response.text
    run = _run(mock_client, db_session, response.json()["id"])
    assert run["total_count"] == 2
    assert run["completed_count"] == 2
    assert {item["status"] for item in run["items"]} == {"success"}
    types = {
        row["structured_result"]["feedback_type"]
        for row in mock_client.get(f"/api/feedback/{a.id}/analyses").json()["items"]
    }
    assert "Bug" in types
    assert (
        mock_client.get(f"/api/feedback/{b.id}/analysis").json()["structured_result"][
            "feedback_type"
        ]
        == "功能需求"
    )


def test_batch_limit_is_enforced(mock_client):
    response = mock_client.post(
        "/api/analysis/runs", json={"feedback_ids": list(range(1, 22))}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "batch_too_large"
    assert response.json()["error"]["details"]["limit"] == 20


def test_batch_rejects_missing_feedback(mock_client, db_session):
    item = seed_feedback(db_session, 910005)
    response = mock_client.post(
        "/api/analysis/runs", json={"feedback_ids": [item.id, 999999]}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "feedback_not_found"
    assert response.json()["error"]["details"]["missing_feedback_ids"] == [999999]


def test_batch_deduplicates_ids(mock_client, db_session):
    item = seed_feedback(db_session, 910006)
    response = mock_client.post(
        "/api/analysis/runs", json={"feedback_ids": [item.id, item.id, item.id]}
    )
    assert response.status_code == 202
    run = _run(mock_client, db_session, response.json()["id"])
    assert run["total_count"] == 1


def test_analysis_requires_api_key(client, db_session):
    item = seed_feedback(db_session, 910007)
    response = client.post(f"/api/feedback/{item.id}/analyze")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "llm_not_configured"

    config = client.get("/api/ai/config").json()
    assert config["configured"] is False
    assert config["is_mock"] is False

    test = client.post("/api/ai/test-connection")
    assert test.status_code == 200
    assert test.json()["ok"] is False
    assert test.json()["error_code"] == "llm_not_configured"


def test_failed_analysis_preserves_previous_success(mock_client, provider_control, db_session):
    _, set_provider = provider_control
    item = seed_feedback(db_session, 910008)
    good = _analyze(mock_client, db_session, item.id)
    good_analysis_id = good["items"][0]["analysis_id"]

    set_provider(lambda: ScriptedProvider(errors=[LLMTimeout("上游模型超时")]))
    failed = _analyze(mock_client, db_session, item.id)
    assert failed["status"] == "failed"
    assert failed["failed_count"] == 1
    assert failed["items"][0]["status"] == "failed"
    assert "llm_timeout" in failed["items"][0]["error_message"]

    history = mock_client.get(f"/api/feedback/{item.id}/analyses").json()
    assert len(history["items"]) == 2
    assert history["items"][0]["analysis_status"] == "failed"
    assert history["items"][1]["id"] == good_analysis_id
    assert history["items"][1]["analysis_status"] == "success"
    assert history["items"][1]["structured_result"]["feedback_type"] == "Bug"


def test_failed_run_can_be_retried(mock_client, provider_control, db_session):
    _, set_provider = provider_control
    item = seed_feedback(db_session, 910009)
    set_provider(lambda: ScriptedProvider(errors=[LLMTimeout("模型超时")]))
    failed = _analyze(mock_client, db_session, item.id)
    assert failed["status"] == "failed"

    from app.llm.mock import MockProvider

    set_provider(lambda: MockProvider())
    retry = mock_client.post(f"/api/analysis/runs/{failed['id']}/retry")
    assert retry.status_code == 202, retry.text
    retried = _run(mock_client, db_session, retry.json()["id"])
    assert retried["id"] != failed["id"]
    assert retried["mode"] == "retry"
    assert retried["completed_count"] == 1

    # Original run is untouched.
    db_session.expire_all()
    original = _run(mock_client, db_session, failed["id"])
    assert original["status"] == "failed"


def test_review_confirm(mock_client, db_session):
    item = seed_feedback(db_session, 910010)
    analysis_id = _analyze(mock_client, db_session, item.id)["items"][0]["analysis_id"]

    response = mock_client.post(
        f"/api/analyses/{analysis_id}/review", json={"action": "confirm"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["review_status"] == "confirmed"
    assert body["reviewed_at"] is not None
    assert body["review_history"][-1]["action"] == "confirm"


def test_review_modify_preserves_ai_output(mock_client, db_session):
    item = seed_feedback(db_session, 910011)
    analysis_id = _analyze(mock_client, db_session, item.id)["items"][0]["analysis_id"]
    original = mock_client.get(f"/api/analyses/{analysis_id}").json()
    edited = dict(original["structured_result"])
    edited["core_problem"] = "人工修正后的核心问题"
    edited["feedback_type"] = "功能需求"

    response = mock_client.post(
        f"/api/analyses/{analysis_id}/review",
        json={
            "action": "modify",
            "reviewed_result": edited,
            "note": "分类应为功能需求",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["review_status"] == "modified"
    assert body["reviewed_result"]["core_problem"] == "人工修正后的核心问题"
    assert body["structured_result"]["core_problem"] == original["structured_result"]["core_problem"]
    assert body["review_history"][-1]["action"] == "modify"
    assert body["review_history"][-1]["note"] == "分类应为功能需求"
    # Evidence is re-validated after editing.
    assert body["evidence_validation"]["status"] in {"valid", "partial", "insufficient"}

    # The edited result survives a fresh request.
    again = mock_client.get(f"/api/analyses/{analysis_id}").json()
    assert again["reviewed_result"]["feedback_type"] == "功能需求"
    assert again["structured_result"]["feedback_type"] == original["structured_result"]["feedback_type"]


def test_review_reject_requires_note(mock_client, db_session):
    item = seed_feedback(db_session, 910012)
    analysis_id = _analyze(mock_client, db_session, item.id)["items"][0]["analysis_id"]

    missing = mock_client.post(
        f"/api/analyses/{analysis_id}/review", json={"action": "reject"}
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "review_note_required"

    rejected = mock_client.post(
        f"/api/analyses/{analysis_id}/review",
        json={"action": "reject", "note": "分类完全错误"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["review_status"] == "rejected"
    assert rejected.json()["review_note"] == "分类完全错误"


def test_review_needs_recheck_and_failed_conflict(mock_client, db_session):
    item = seed_feedback(db_session, 910013)
    analysis_id = _analyze(mock_client, db_session, item.id)["items"][0]["analysis_id"]
    response = mock_client.post(
        f"/api/analyses/{analysis_id}/review", json={"action": "needs_recheck"}
    )
    assert response.status_code == 200
    assert response.json()["review_status"] == "needs_recheck"

    from app.models import FeedbackAnalysis

    failed = FeedbackAnalysis(
        feedback_id=item.id,
        analysis_status="failed",
        error_message="[llm_timeout] timeout",
        review_status="pending",
    )
    db_session.add(failed)
    db_session.commit()
    db_session.refresh(failed)
    conflict = mock_client.post(
        f"/api/analyses/{failed.id}/review", json={"action": "confirm"}
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "analysis_not_successful"


def test_busy_feedback_conflicts(mock_client, db_session):
    item = seed_feedback(db_session, 910014)
    run = AnalysisRun(status="running", mode="single", total_count=1, provider="mock", model="m")
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)
    db_session.add(
        AnalysisRunItem(run_id=run.id, feedback_id=item.id, status="pending")
    )
    db_session.commit()

    response = mock_client.post(f"/api/feedback/{item.id}/analyze")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "analysis_in_progress"
    assert response.json()["error"]["details"]["feedback_ids"] == [item.id]


def test_analysis_status_filter_and_stats(mock_client, db_session):
    pending_item = seed_feedback(db_session, 910015)
    done_item = seed_feedback(db_session, 910016)

    before = mock_client.get("/api/feedback", params={"analysis_status": "none"}).json()
    assert before["pagination"]["total"] == 2

    _analyze(mock_client, db_session, done_item.id)

    analyzed = mock_client.get("/api/feedback", params={"analysis_status": "analyzed"}).json()
    assert analyzed["pagination"]["total"] == 1
    row = analyzed["items"][0]
    assert row["id"] == done_item.id
    assert row["analysis"]["analysis_status"] == "success"
    assert row["analysis"]["review_status"] == "pending"

    pending_review = mock_client.get(
        "/api/feedback", params={"analysis_status": "pending"}
    ).json()
    assert pending_review["pagination"]["total"] == 1

    none_left = mock_client.get("/api/feedback", params={"analysis_status": "none"}).json()
    assert none_left["pagination"]["total"] == 1
    assert none_left["items"][0]["id"] == pending_item.id

    stats = mock_client.get("/api/stats/overview").json()
    assert stats["analyzed_feedback"] == 1
    assert stats["pending_review"] == 1
    assert stats["analysis_runs"] == 1
    assert stats["total_feedback"] == 2


def test_analysis_not_found_shapes(mock_client, db_session):
    item = seed_feedback(db_session, 910017)
    assert mock_client.get(f"/api/feedback/{item.id}/analysis").status_code == 404
    missing = mock_client.get("/api/analyses/999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "analysis_not_found"
    assert mock_client.post("/api/feedback/999999/analyze").status_code == 404
    assert mock_client.get("/api/analysis/runs/999999").status_code == 404


def test_all_invalid_quotes_fail_analysis(provider_control, mock_client, db_session):
    from app.models import FeedbackAnalysis

    _, set_provider = provider_control
    item = seed_feedback(db_session, 910050)
    bad = make_result_payload(
        evidence_quotes=[
            {
                "quote": "应用启动后无法连接本地 Ollama 服务",
                "supports": "有效引用",
                "related_unit": 0,
            },
            {
                "quote": "这段引用在原始正文中完全不存在，用来触发证据校验失败。",
                "supports": "无法验证",
                "related_unit": 0,
            },
        ]
    )
    set_provider(
        lambda: ScriptedProvider(outputs=[json.dumps(bad, ensure_ascii=False)], is_mock=False)
    )
    detail = _analyze(mock_client, db_session, item.id)
    assert detail["status"] in {"failed", "partial"}
    assert detail["failed_count"] == 1
    assert "evidence_invalid" in detail["items"][0]["error_message"]
    db_session.expire_all()
    successes = (
        db_session.query(FeedbackAnalysis)
        .filter(FeedbackAnalysis.feedback_id == item.id, FeedbackAnalysis.analysis_status == "success")
        .count()
    )
    assert successes == 0
