"""Stage 3.11-D: calibration batch lifecycle and multi-core-partial review."""

from __future__ import annotations

import pytest

from app.models import (
    AutoCalibrationBatch,
    AutoEvaluationCalibration,
    AutoEvaluationResult,
    FeedbackAnalysis,
    HumanEvaluation,
)
from app.services import auto_calibration as service
from tests.test_calibration import BODY, _analysis, _dimensions, _result


def _rows(db, batch_id: int) -> int:
    return service.row_count(db, batch_id)


def _calibrate(dimensions, *, analysis, body=BODY):
    return service.calibrate_result(
        dimensions=dimensions,
        rule_findings={"invalid_subtype": True},
        analysis=analysis,
        body=body,
    )


def test_same_version_force_never_moves_results(db_session):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    _result(db_session, analysis)
    first, reused = service.create_batch(db_session)
    assert reused is False
    assert _rows(db_session, first.id) == 1

    second, reused_again = service.create_batch(db_session, force=True)
    assert reused_again is True
    assert second.id == first.id
    assert _rows(db_session, first.id) == 1
    assert db_session.query(AutoCalibrationBatch).count() == 1


def test_new_method_version_is_independent_and_supersedes_previous(db_session):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    result = _result(db_session, analysis)
    first, _ = service.create_batch(db_session)

    second, reused = service.create_batch(db_session, method_version="stage3.11-test-v2")
    assert reused is False
    assert second.id != first.id

    db_session.refresh(first)
    assert first.superseded_by_batch_id == second.id
    assert _rows(db_session, first.id) == 1
    assert _rows(db_session, second.id) == 1

    rows = db_session.query(AutoEvaluationCalibration).all()
    assert {row.method_version for row in rows} == {"stage3.11-v1", "stage3.11-test-v2"}
    assert {row.result_id for row in rows} == {result.id}

    payload = service.list_batches(db_session)
    by_id = {item["id"]: item for item in payload}
    assert by_id[first.id]["is_current"] is False
    assert by_id[first.id]["status_label"] == "已完成，结果已被后续批次替代"
    assert by_id[second.id]["is_current"] is True
    assert by_id[second.id]["status_label"] == "当前有效校准批次"


def test_orphan_batch_is_rebuilt_in_place(db_session):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    _result(db_session, analysis)

    orphan = AutoCalibrationBatch(method_version="stage3.11-v1", status="completed", total_count=16)
    db_session.add(orphan)
    db_session.commit()
    db_session.refresh(orphan)

    batch, reused = service.create_batch(db_session)
    assert reused is False
    assert batch.id == orphan.id
    assert batch.status == "completed"
    assert _rows(db_session, batch.id) == 1
    assert db_session.query(AutoCalibrationBatch).count() == 1


def test_failed_batch_is_not_reported_as_completed(db_session, monkeypatch):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    _result(db_session, analysis)

    def boom(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(service, "calibrate_result", boom)

    with pytest.raises(RuntimeError):
        service.create_batch(db_session)

    batch = db_session.query(AutoCalibrationBatch).one()
    db_session.refresh(batch)
    assert batch.status == "failed"
    assert batch.error_message and "RuntimeError" in batch.error_message
    assert batch.total_count == 0
    assert batch.needs_review_count == 0
    assert _rows(db_session, batch.id) == 0


def test_two_core_partials_trigger_review_without_changing_verdicts():
    analysis = FeedbackAnalysis(
        feedback_id=1,
        analysis_status="success",
        prompt_version="stage3.7-v1",
        feedback_type="Bug",
        feedback_nature="product_feedback",
        feedback_subtype="agent_workspace_root",
        summary="s",
        core_problem="p",
        structured_result={},
        raw_model_output="{}",
    )
    dimensions = _dimensions(
        classification={"verdict": "partially_correct", "basis": "b", "confidence": "medium"},
        subtype={"verdict": "partially_correct", "basis": "b", "confidence": "medium"},
    )
    calibrated = _calibrate(dimensions, analysis=analysis)

    assert calibrated["overall_verdict"] == "pass_with_issues"
    assert calibrated["needs_human_review"] is True
    assert "multiple_core_partials" in calibrated["reason_codes"]
    # Verdicts themselves are untouched.
    assert calibrated["dimensions"]["classification"]["verdict"] == "partially_correct"
    assert calibrated["dimensions"]["subtype"]["verdict"] == "partially_correct"


def test_single_core_partial_keeps_previous_rule():
    analysis = FeedbackAnalysis(
        feedback_id=1,
        analysis_status="success",
        prompt_version="stage3.7-v1",
        feedback_type="Bug",
        feedback_nature="product_feedback",
        feedback_subtype="agent_workspace_root",
        summary="s",
        core_problem="p",
        structured_result={
            "problem_units": [{"name": "连接失败", "description": "无法连接 Ollama"}],
            "evidence_quotes": [
                {"quote": BODY, "supports": "用户报告连接失败", "related_unit": 0}
            ],
            "root_causes": [],
            "information_completeness": "部分充分",
        },
        raw_model_output="{}",
    )
    dimensions = _dimensions(
        classification={"verdict": "partially_correct", "basis": "b", "confidence": "medium"},
    )
    calibrated = _calibrate(dimensions, analysis=analysis)

    assert calibrated["overall_verdict"] == "pass"
    assert calibrated["needs_human_review"] is False
    assert "multiple_core_partials" not in calibrated["reason_codes"]


def test_batch_creation_does_not_touch_human_evaluations(db_session):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    _result(db_session, analysis)
    before = db_session.query(HumanEvaluation).count()
    service.create_batch(db_session)
    assert db_session.query(HumanEvaluation).count() == before
    db_session.refresh(analysis)
    assert analysis.analysis_status == "success"


def test_stats_only_count_the_current_batch(db_session):
    analysis = _analysis(db_session, feedback_nature="product_feedback")
    _result(db_session, analysis)
    first, _ = service.create_batch(db_session)
    second, _ = service.create_batch(db_session, method_version="stage3.11-test-v2")

    stats = service.batch_stats(db_session)
    assert stats["batch"]["id"] == second.id
    assert stats["batch"]["is_current"] is True
    assert stats["latest"]["total"] == 1  # not 2 rows across two batches

    old = service.serialise_batch(db_session, first, current_id=second.id)
    assert old["result_count"] == 1
    assert old["is_current"] is False


def test_calibration_api_lists_batch_history(client):
    response = client.get("/api/auto-evaluations/calibrations/batches")
    assert response.status_code == 200
    payload = response.json()
    assert "items" in payload
    for item in payload["items"]:
        assert "result_count" in item
        assert "status_label" in item
        assert "is_current" in item
