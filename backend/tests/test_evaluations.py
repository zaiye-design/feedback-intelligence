"""Stage 3.9 人工评测工作台 API 测试。"""

from __future__ import annotations

import pytest

from app.models import FeedbackAnalysis, FeedbackItem
from tests.stage2_helpers import seed_feedback


def make_analysis(
    db,
    feedback: FeedbackItem,
    *,
    prompt_version: str = "stage3.7-v1",
    analysis_status: str = "success",
    units: int = 2,
    quality: str = "weak",
) -> FeedbackAnalysis:
    structured = {
        "feedback_type": "Bug",
        "feedback_subtype": "connection",
        "summary": "测试摘要",
        "core_problem": "连接失败",
        "problem_units": [
            {
                "name": f"问题 {index + 1}",
                "description": "描述",
                "user_scenario": "场景",
                "actual_behavior": "实际",
                "expected_behavior": "预期",
                "confidence": "medium",
            }
            for index in range(units)
        ],
        "evidence_quotes": [],
        "evidence_status": "sufficient",
        "environment": {"os": "Windows"},
        "root_causes": [{"statement": "可能是配置问题", "category": "hypothesis", "basis": "推断"}],
        "information_completeness": "部分充分",
        "missing_information": [],
        "model_notes": None,
    }
    evidence = {
        "status": "valid",
        "total": 1,
        "valid": 1,
        "invalid": 0,
        "checks": [{"index": 0, "quote": "连接失败", "supports": "测试", "valid": True, "reason": None}],
        "quality": {"verdict": quality, "total_quotes": 1, "usable_quotes": 1, "checks": [], "method": "heuristic-v1"},
    }
    row = FeedbackAnalysis(
        feedback_id=feedback.id,
        prompt_version=prompt_version,
        provider="openai_compat",
        model="deepseek-flash",
        analysis_status=analysis_status,
        feedback_type="Bug",
        feedback_nature="product_feedback",
        feedback_subtype="connection",
        summary="测试摘要",
        core_problem="连接失败",
        structured_result=structured,
        evidence_validation_status="valid",
        evidence_validation=evidence,
        raw_model_output="{}",
        latency_ms=1000,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def verdict_payload(analysis_id: int, **overrides) -> dict:
    payload = {
        "analysis_id": analysis_id,
        "reviewer": "pm-tester",
        "classification_verdict": "correct",
        "nature_verdict": "correct",
        "nature_expected": None,
        "subtype_verdict": "correct",
        "subtype_expected": None,
        "segmentation_verdict": "correct",
        "evidence_verdict": "weak",
        "root_cause_verdict": "correct",
        "completeness_verdict": "partially_sufficient",
        "overall_verdict": "pass_with_issues",
        "reviewer_notes": "测试记录",
        "is_badcase": False,
        "expected_revision": None,
    }
    payload.update(overrides)
    return payload


def test_sync_creates_one_case_per_feedback_and_is_idempotent(client, db_session):
    first = seed_feedback(db_session, 25919, title="分组功能")
    second = seed_feedback(db_session, 19830, title="审计任务")
    make_analysis(db_session, first)
    make_analysis(db_session, second)

    response = client.post("/api/evaluations/cases/sync", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["created"] == 2
    assert body["total"] == 2

    again = client.post("/api/evaluations/cases/sync", json={})
    assert again.status_code == 200
    assert again.json()["created"] == 0
    assert again.json()["existing"] == 2

    cases = client.get("/api/evaluations/cases").json()
    assert cases["pagination"]["total"] == 2
    assert {item["issue_number"] for item in cases["items"]} == {25919, 19830}


def test_create_case_requires_success_analysis(client, db_session):
    feedback = seed_feedback(db_session, 19830)
    response = client.post("/api/evaluations/cases", json={"feedback_id": feedback.id})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "analysis_not_found"


def test_create_case_deduplicates(client, db_session):
    feedback = seed_feedback(db_session, 19862)
    make_analysis(db_session, feedback)
    first = client.post("/api/evaluations/cases", json={"feedback_id": feedback.id})
    second = client.post("/api/evaluations/cases", json={"feedback_id": feedback.id})
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


def test_detail_shows_original_and_version_comparison(client, db_session):
    feedback = seed_feedback(db_session, 25919, title="多需求反馈")
    older = make_analysis(db_session, feedback, prompt_version="stage2-v1", units=3)
    newer = make_analysis(db_session, feedback, prompt_version="stage3.7-v1", units=1)
    client.post("/api/evaluations/cases/sync", json={})

    case_id = client.get("/api/evaluations/cases").json()["items"][0]["id"]
    detail = client.get(f"/api/evaluations/cases/{case_id}").json()

    assert detail["feedback"]["issue_number"] == 25919
    assert detail["feedback"]["body"]
    assert detail["sample_group"] == "multi_version"
    assert [item["id"] for item in detail["analyses"]] == [newer.id, older.id]
    comparison = detail["comparison"][0]
    assert comparison["from_analysis_id"] == older.id
    assert comparison["to_analysis_id"] == newer.id
    assert comparison["changes"]["problem_units"] == {"before": 3, "after": 1, "changed": True}


def test_save_evaluation_counts_only_reviewed(client, db_session):
    one = seed_feedback(db_session, 25919)
    two = seed_feedback(db_session, 19830)
    make_analysis(db_session, one)
    make_analysis(db_session, two)
    client.post("/api/evaluations/cases/sync", json={})
    cases = {item["issue_number"]: item["id"] for item in client.get("/api/evaluations/cases").json()["items"]}

    empty_stats = client.get("/api/evaluations/stats").json()
    assert empty_stats["cases"]["pending_review"] == 2
    assert empty_stats["rates"]["classification"]["rate"] is None
    assert empty_stats["rates"]["classification"]["sufficient"] is False

    detail = client.get(f"/api/evaluations/cases/{cases[25919]}").json()
    analysis_id = detail["analyses"][0]["id"]
    saved = client.put(
        f"/api/evaluations/cases/{cases[25919]}/evaluation",
        json=verdict_payload(analysis_id, classification_verdict="partially_correct"),
    )
    assert saved.status_code == 200
    assert saved.json()["status"] == "reviewed"

    stats = client.get("/api/evaluations/stats").json()
    assert stats["cases"]["reviewed"] == 1
    assert stats["cases"]["pending_review"] == 1
    assert stats["rates"]["classification"]["numerator"] == 0
    assert stats["rates"]["classification"]["denominator"] == 1
    assert stats["rates"]["classification"]["rate"] == 0.0
    assert stats["rates"]["classification"]["sufficient"] is False  # 样本小于 5
    assert stats["distributions"]["overall"]["pass_with_issues"] == 1


@pytest.mark.parametrize(
    ("verdicts", "numerator", "denominator", "rate"),
    [([], 0, 0, None), (["correct"], 1, 1, 1.0), (["incorrect"], 0, 1, 0.0),
     (["correct", "incorrect"], 1, 2, 0.5)],
)
def test_nature_rate_per_saved_analysis(client, db_session, verdicts, numerator, denominator, rate):
    feedback = seed_feedback(db_session, 980201)
    analyses = [make_analysis(db_session, feedback, prompt_version=f"demo-{i}") for i in range(2)]
    case = client.post("/api/evaluations/cases", json={"feedback_id": feedback.id}).json()
    for analysis, verdict in zip(analyses, verdicts):
        saved = client.put(
            f"/api/evaluations/cases/{case['id']}/evaluation",
            json=verdict_payload(analysis.id, nature_verdict=verdict),
        )
        assert saved.status_code == 200
    stats = client.get("/api/evaluations/stats").json()
    assert stats["cases"]["total"] == 1
    assert stats["rates"]["nature"] == {
        "numerator": numerator, "denominator": denominator, "rate": rate, "sufficient": False,
    }


def test_update_keeps_history_and_revision(client, db_session):
    feedback = seed_feedback(db_session, 19830)
    make_analysis(db_session, feedback)
    client.post("/api/evaluations/cases/sync", json={})
    case_id = client.get("/api/evaluations/cases").json()["items"][0]["id"]
    analysis_id = client.get(f"/api/evaluations/cases/{case_id}").json()["analyses"][0]["id"]

    first = client.put(f"/api/evaluations/cases/{case_id}/evaluation", json=verdict_payload(analysis_id, overall_verdict="pass"))
    assert first.status_code == 200
    revision = first.json()["evaluation"]["revision"]
    assert revision == 1

    updated = client.put(
        f"/api/evaluations/cases/{case_id}/evaluation",
        json=verdict_payload(analysis_id, overall_verdict="fail", reviewer_notes="复核后改判", expected_revision=revision),
    )
    assert updated.status_code == 200
    assert updated.json()["evaluation"]["revision"] == 2
    assert updated.json()["evaluation"]["overall_verdict"] == "fail"
    assert updated.json()["is_badcase"] is True  # fail 自动标记 badcase

    events = client.get(f"/api/evaluations/cases/{case_id}/events").json()["items"]
    actions = [event["action"] for event in events]
    assert "evaluation_created" in actions
    assert "evaluation_updated" in actions


def test_conflict_on_stale_revision(client, db_session):
    feedback = seed_feedback(db_session, 19862)
    make_analysis(db_session, feedback)
    client.post("/api/evaluations/cases/sync", json={})
    case_id = client.get("/api/evaluations/cases").json()["items"][0]["id"]
    analysis_id = client.get(f"/api/evaluations/cases/{case_id}").json()["analyses"][0]["id"]

    client.put(f"/api/evaluations/cases/{case_id}/evaluation", json=verdict_payload(analysis_id))
    client.put(
        f"/api/evaluations/cases/{case_id}/evaluation",
        json=verdict_payload(analysis_id, expected_revision=1),
    )
    conflict = client.put(
        f"/api/evaluations/cases/{case_id}/evaluation",
        json=verdict_payload(analysis_id, expected_revision=1),
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "evaluation_conflict"


def test_nature_change_requires_note(client, db_session):
    feedback = seed_feedback(db_session, 19830)
    make_analysis(db_session, feedback)
    client.post("/api/evaluations/cases/sync", json={})
    case_id = client.get("/api/evaluations/cases").json()["items"][0]["id"]
    analysis_id = client.get(f"/api/evaluations/cases/{case_id}").json()["analyses"][0]["id"]

    missing_note = client.put(
        f"/api/evaluations/cases/{case_id}/evaluation",
        json=verdict_payload(analysis_id, nature_expected="internal_audit", reviewer_notes=None),
    )
    assert missing_note.status_code == 422
    assert missing_note.json()["error"]["code"] == "review_note_required"

    with_note = client.put(
        f"/api/evaluations/cases/{case_id}/evaluation",
        json=verdict_payload(analysis_id, nature_expected="internal_audit", reviewer_notes="仓库维护任务，非产品需求"),
    )
    assert with_note.status_code == 200
    assert with_note.json()["evaluation"]["nature_expected"] == "internal_audit"


def test_analysis_must_belong_to_case_and_be_successful(client, db_session):
    first = seed_feedback(db_session, 19862)
    second = seed_feedback(db_session, 19899)
    make_analysis(db_session, first)
    other = make_analysis(db_session, second)
    client.post("/api/evaluations/cases/sync", json={})
    cases = {item["issue_number"]: item["id"] for item in client.get("/api/evaluations/cases").json()["items"]}
    case_id = cases[19862]

    foreign = client.put(f"/api/evaluations/cases/{case_id}/evaluation", json=verdict_payload(other.id))
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "analysis_not_found"

    failed = make_analysis(db_session, first, analysis_status="failed")
    not_success = client.put(f"/api/evaluations/cases/{case_id}/evaluation", json=verdict_payload(failed.id))
    assert not_success.status_code == 409
    assert not_success.json()["error"]["code"] == "analysis_not_successful"


def test_badcase_filter_and_status_filter(client, db_session):
    first = seed_feedback(db_session, 19830)
    second = seed_feedback(db_session, 25919)
    make_analysis(db_session, first)
    make_analysis(db_session, second)
    client.post("/api/evaluations/cases/sync", json={})
    cases = {item["issue_number"]: item["id"] for item in client.get("/api/evaluations/cases").json()["items"]}

    analysis_id = client.get(f"/api/evaluations/cases/{cases[19830]}").json()["analyses"][0]["id"]
    client.put(
        f"/api/evaluations/cases/{cases[19830]}/evaluation",
        json=verdict_payload(analysis_id, overall_verdict="fail", is_badcase=True),
    )

    badcases = client.get("/api/evaluations/cases?is_badcase=true").json()
    assert badcases["pagination"]["total"] == 1
    assert badcases["items"][0]["issue_number"] == 19830

    reviewed = client.get("/api/evaluations/cases?status=reviewed").json()
    assert reviewed["pagination"]["total"] == 1
    pending = client.get("/api/evaluations/cases?status=pending_review").json()
    assert pending["pagination"]["total"] == 1

    by_issue = client.get("/api/evaluations/cases?issue_number=25919").json()
    assert by_issue["pagination"]["total"] == 1
    assert by_issue["items"][0]["issue_number"] == 25919


def test_newer_analysis_marks_case_needs_recheck(client, db_session):
    feedback = seed_feedback(db_session, 25919)
    old = make_analysis(db_session, feedback)
    client.post("/api/evaluations/cases/sync", json={})
    case_id = client.get("/api/evaluations/cases").json()["items"][0]["id"]
    client.put(f"/api/evaluations/cases/{case_id}/evaluation", json=verdict_payload(old.id))
    assert client.get("/api/evaluations/cases").json()["items"][0]["status"] == "reviewed"

    make_analysis(db_session, feedback, prompt_version="stage3.7-v1", units=1)
    detail = client.get(f"/api/evaluations/cases/{case_id}").json()
    assert detail["status"] == "needs_recheck"
    assert detail["analysis_count"] == 2


def test_prompt_versions_list(client, db_session):
    feedback = seed_feedback(db_session, 19899)
    make_analysis(db_session, feedback, prompt_version="stage2-v1")
    make_analysis(db_session, feedback, prompt_version="stage3.7-v1")
    response = client.get("/api/evaluations/prompt-versions")
    assert response.status_code == 200
    assert "stage3.7-v1" in response.json()["items"]


def test_unknown_case_error_shape(client):
    response = client.get("/api/evaluations/cases/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "evaluation_case_not_found"
