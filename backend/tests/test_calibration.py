"""Stage 3.11-B offline calibration tests (no model calls)."""

from __future__ import annotations

from sqlalchemy import select

from app.analysis_taxonomy import LEGACY_SUBTYPE_MAP, resolve_subtype
from app.analysis_versions import capabilities, supports
from app.models import (
    AutoEvaluationCalibration,
    AutoEvaluationResult,
    AutoEvaluationRun,
    FeedbackAnalysis,
    FeedbackItem,
)
from app.services import auto_calibration as calibration
from app.services.auto_calibration import calibrate_result
from tests.stage2_helpers import seed_feedback

BODY = "应用启动后无法连接本地 Ollama 服务，日志显示 ECONNREFUSED。"


def _dimensions(**overrides):
    dims = {
        "classification": {"verdict": "correct", "basis": "分类与原文一致", "confidence": "high"},
        "nature": {"verdict": "correct", "basis": "产品反馈", "confidence": "high"},
        "subtype": {"verdict": "correct", "basis": "子类型与原文一致", "confidence": "high"},
        "segmentation": {"verdict": "correct", "basis": "拆分合理", "confidence": "medium"},
        "evidence": {"verdict": "strong", "basis": "引用逐字匹配", "confidence": "high"},
        "root_cause": {"verdict": "correct", "basis": "根因分类正确", "confidence": "medium"},
        "completeness": {"verdict": "partially_sufficient", "basis": "缺少版本", "confidence": "medium"},
        "overall": {"verdict": "pass_with_issues", "basis": "总体可用", "confidence": "medium"},
    }
    for key, value in overrides.items():
        dims[key] = {**dims[key], **value}
    return dims


def _analysis(db, **overrides):
    feedback = seed_feedback(db, issue_number=990001, body=overrides.pop("body", BODY))
    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        analysis_status="success",
        prompt_version=overrides.pop("prompt_version", "stage2-v1"),
        feedback_type=overrides.pop("feedback_type", "Bug"),
        feedback_nature=overrides.pop("feedback_nature", None),
        feedback_subtype=overrides.pop("feedback_subtype", "默认值 / 偏好设置"),
        summary="应用无法连接本地服务",
        core_problem="本地 Ollama 连接失败",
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
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return analysis


def _result(db, analysis, dimensions=None):
    run = AutoEvaluationRun(status="completed", total_count=1, completed_count=1)
    db.add(run)
    db.flush()
    result = AutoEvaluationResult(
        run_id=run.id,
        analysis_id=analysis.id,
        feedback_id=analysis.feedback_id,
        status="success",
        dimensions=dimensions or _dimensions(),
        rule_findings={"invalid_subtype": True},
        overall_verdict="pass_with_issues",
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


# ---------------------------------------------------------------------------
# Capability registry
# ---------------------------------------------------------------------------


def test_capability_registry_is_explicit_not_lexicographic():
    legacy = capabilities("stage2-v1")
    new = capabilities("stage3.7-v1")
    assert legacy["fields"]["feedback_nature"] is False
    assert new["fields"]["feedback_nature"] is True
    assert supports("stage2-v1", "canonical_subtype") is False
    assert supports("stage3.7-v1", "canonical_subtype") is True
    assert capabilities("stage9.9-v1")["known"] is False
    assert capabilities("stage9.9-v1")["fields"]["feedback_nature"] is False


def test_unknown_field_raises():
    try:
        supports("stage2-v1", "not_a_field")
    except ValueError as exc:
        assert "unknown capability field" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


# ---------------------------------------------------------------------------
# Legacy subtype mapping
# ---------------------------------------------------------------------------


def test_all_twelve_legacy_subtypes_are_covered():
    assert len(LEGACY_SUBTYPE_MAP) >= 12
    confidence = {resolve_subtype(value)["confidence"] for value in LEGACY_SUBTYPE_MAP}
    assert "alias" in confidence
    assert "ambiguous" in confidence


def test_ambiguous_mapping_is_not_forced():
    resolved = resolve_subtype("S3 兼容存储备份失败")
    assert resolved["confidence"] == "ambiguous"
    assert resolved["canonical"] == "compatibility"

    resolved = resolve_subtype("完全不认识的历史子类型")
    assert resolved["confidence"] == "unknown"
    assert resolved["canonical"] == "other"


def test_canonical_value_is_exact():
    assert resolve_subtype("provider_config")["confidence"] == "exact"


# ---------------------------------------------------------------------------
# Dimension calibration
# ---------------------------------------------------------------------------


def test_legacy_missing_nature_is_not_evaluable_without_auto_review(db_session):
    analysis = _analysis(db_session)
    out = calibrate_result(
        dimensions=_dimensions(),
        rule_findings={"invalid_subtype": False},
        analysis=analysis,
        body=BODY,
    )
    nature = out["dimensions"]["nature"]
    assert nature["verdict"] == "not_evaluable"
    assert nature["reason_code"] == "legacy_missing_field"
    assert out["evaluability"] == "partial"
    # not_evaluable from version capability must not by itself force review
    assert out["needs_human_review"] is False


def test_alias_mapping_removes_dictionary_penalty(db_session):
    analysis = _analysis(db_session, feedback_subtype="workspace_root_validation")
    out = calibrate_result(
        dimensions=_dimensions(subtype={"verdict": "incorrect", "basis": "子类型与原正文一致"}),
        rule_findings={"invalid_subtype": True},
        analysis=analysis,
        body=BODY,
    )
    subtype = out["dimensions"]["subtype"]
    assert subtype["verdict"] == "correct"
    assert subtype["reason_code"] == "legacy_subtype_normalized"
    assert out["subtype_normalized"] == "agent_workspace_root"


def test_ambiguous_subtype_triggers_review(db_session):
    analysis = _analysis(db_session, feedback_subtype="S3 兼容存储备份失败")
    out = calibrate_result(
        dimensions=_dimensions(subtype={"verdict": "incorrect", "basis": "子类型错误"}),
        rule_findings={"invalid_subtype": True},
        analysis=analysis,
        body=BODY,
    )
    subtype = out["dimensions"]["subtype"]
    assert subtype["verdict"] == "uncertain"
    assert subtype["reason_code"] == "legacy_subtype_ambiguous"
    assert out["needs_human_review"] is True


def test_evidence_splits_exact_match_and_support(db_session):
    analysis = _analysis(db_session)
    analysis.structured_result = {
        "problem_units": [{"name": "连接失败", "description": "Ollama 连不上"}],
        "evidence_quotes": [
            {"quote": "Windows", "supports": "环境", "related_unit": 0},
            {"quote": "v2.0.9", "supports": "版本", "related_unit": 0},
        ],
    }
    out = calibrate_result(
        dimensions=_dimensions(evidence={"verdict": "strong", "basis": "证据充分"}),
        rule_findings={"invalid_subtype": False},
        analysis=analysis,
        body=BODY,
    )
    metrics = out["evidence_metrics"]
    assert metrics["exact_match"]["ratio"] == 0.0
    assert metrics["support"]["ratio"] == 0.0
    assert out["dimensions"]["evidence"]["verdict"] == "weak"
    assert out["dimensions"]["evidence"]["metrics"]["exact_match"]["ratio"] == 0.0


def test_two_core_errors_make_overall_fail(db_session):
    analysis = _analysis(db_session, prompt_version="stage3.7-v1", feedback_nature="product_feedback")
    out = calibrate_result(
        dimensions=_dimensions(
            classification={"verdict": "incorrect"},
            root_cause={"verdict": "incorrect"},
        ),
        rule_findings={"invalid_subtype": False},
        analysis=analysis,
        body=BODY,
    )
    assert out["overall_verdict"] == "fail"
    assert out["needs_human_review"] is True


def test_single_core_error_is_pass_with_issues(db_session):
    analysis = _analysis(db_session, prompt_version="stage3.7-v1", feedback_nature="product_feedback")
    out = calibrate_result(
        dimensions=_dimensions(classification={"verdict": "incorrect"}),
        rule_findings={"invalid_subtype": False},
        analysis=analysis,
        body=BODY,
    )
    assert out["overall_verdict"] == "pass_with_issues"
    assert out["needs_human_review"] is True


def test_two_core_partials_are_pass_with_issues(db_session):
    analysis = _analysis(db_session, prompt_version="stage3.7-v1", feedback_nature="product_feedback")
    out = calibrate_result(
        dimensions=_dimensions(
            subtype={"verdict": "partially_correct"},
            classification={"verdict": "partially_correct"},
        ),
        rule_findings={"invalid_subtype": False},
        analysis=analysis,
        body=BODY,
    )
    assert out["overall_verdict"] == "pass_with_issues"


# ---------------------------------------------------------------------------
# Batch + API
# ---------------------------------------------------------------------------


def test_batch_is_idempotent_and_preserves_raw_result(db_session, client):
    analysis = _analysis(db_session)
    result = _result(db_session, analysis)
    raw_before = dict(result.dimensions)

    first = client.post("/api/auto-evaluations/calibrations")
    assert first.status_code == 201, first.text
    batch_id = first.json()["batch"]["id"]
    second = client.post("/api/auto-evaluations/calibrations")
    assert second.status_code == 201
    assert second.json()["batch"]["id"] == batch_id
    assert second.json()["reused"] is True

    db_session.refresh(result)
    assert result.dimensions == raw_before
    rows = db_session.scalars(select(AutoEvaluationCalibration)).all()
    assert len(rows) == 1
    assert rows[0].method_version == calibration.METHOD_VERSION


def test_calibration_api_endpoints(db_session, client):
    analysis = _analysis(db_session)
    result = _result(db_session, analysis)
    client.post("/api/auto-evaluations/calibrations")

    stats = client.get("/api/auto-evaluations/calibrations/stats")
    assert stats.status_code == 200
    assert stats.json()["batch"]["total"] >= 1

    by_result = client.get(f"/api/auto-evaluations/results/{result.id}/calibration")
    assert by_result.status_code == 200
    assert by_result.json()["analysis_id"] == analysis.id
    assert "evidence_metrics" in by_result.json()

    by_analysis = client.get(f"/api/auto-evaluations/analyses/{analysis.id}/calibration")
    assert by_analysis.status_code == 200

    latest = client.get("/api/auto-evaluations/calibrations/latest")
    assert latest.status_code == 200
    assert latest.json()["batch"]["method_version"] == calibration.METHOD_VERSION


def test_missing_calibration_returns_404(client):
    response = client.get("/api/auto-evaluations/results/999999/calibration")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "calibration_not_found"
