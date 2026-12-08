"""Stage 3.10 automatic evaluation tests (rules + scripted LLM judge)."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import func, select

from app.llm.base import LLMError, LLMProvider, LLMResponse
from app.llm.judge import DIMENSIONS
from app.models import (
    AutoEvaluationResult,
    AutoEvaluationRun,
    FeedbackAnalysis,
    FeedbackItem,
    HumanEvaluation,
)
from app.services.auto_rules import apply_rule_caps, evaluate_rules
from tests.stage2_helpers import seed_feedback


def _judge_payload(**overrides):
    dims = {
        key: {
            "verdict": "correct",
            "basis": f"{key} 依据",
            "evidence": ["应用启动后无法连接本地 Ollama 服务"],
            "confidence": "medium",
            "needs_human_review": False,
        }
        for key in DIMENSIONS
    }
    dims["evidence"]["verdict"] = "strong"
    dims["completeness"]["verdict"] = "partially_sufficient"
    dims["overall"]["verdict"] = "pass_with_issues"
    dims.update(overrides)
    return {
        "dimensions": dims,
        "is_badcase": False,
        "needs_human_review": False,
        "summary": "总体可用",
    }


class JudgeProvider(LLMProvider):
    name = "judge-test"
    model = "judge-model"
    is_mock = False

    def __init__(self, outputs=None, error: Exception | None = None):
        self.outputs = list(outputs or [json.dumps(_judge_payload(), ensure_ascii=False)])
        self.error = error
        self.calls = 0

    def complete(self, system: str, user: str) -> LLMResponse:
        self.calls += 1
        if self.error:
            raise self.error
        text = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        return LLMResponse(
            raw_text=text,
            latency_ms=12,
            model=self.model,
            provider=self.name,
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
            finish_reason="stop",
        )

    def test_connection(self):  # pragma: no cover - not used
        raise NotImplementedError


def _seed_analysis(db_session, issue_number: int, *, status: str = "success", subtype: str = "configuration"):
    feedback = seed_feedback(db_session, issue_number)
    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        prompt_version="stage3.7-v1",
        provider="openai_compat",
        model="deepseek-flash",
        analysis_status=status,
        feedback_type="Bug",
        feedback_nature="product_feedback",
        feedback_subtype=subtype,
        summary="无法连接 Ollama",
        core_problem="本地 Ollama 连接失败",
        structured_result={
            "feedback_type": "Bug",
            "feedback_nature": "product_feedback",
            "feedback_subtype": subtype,
            "summary": "无法连接 Ollama",
            "core_problem": "本地 Ollama 连接失败",
            "problem_units": [
                {
                    "name": "Ollama 连接失败",
                    "description": "配置后提示连接失败",
                    "user_scenario": "设置本地 Ollama 地址",
                    "actual_behavior": "提示连接失败",
                    "expected_behavior": "正常对话",
                    "evidence_quote_indexes": [0],
                    "confidence": "high",
                }
            ],
            "evidence_quotes": [
                {"quote": "应用启动后无法连接本地 Ollama 服务", "supports": "连接失败", "related_unit": 0}
            ],
            "root_causes": [
                {"statement": "Ollama 服务不可达", "category": "confirmed_fact", "basis": "原文明确"}
            ],
            "information_completeness": "部分充分",
            "missing_information": ["复现步骤"],
            "environment": {"os": "Windows"},
            "evidence_status": "sufficient",
        },
        error_message=None if status == "success" else "[llm_output_truncated] 输出被截断",
    )
    db_session.add(analysis)
    db_session.commit()
    db_session.refresh(analysis)
    return feedback, analysis


def test_rules_flag_missing_quote_and_low_information():
    analysis = {
        "feedback_subtype": "configuration",
        "core_problem": "x",
        "summary": "y",
        "problem_units": [{"name": "u", "actual_behavior": "a", "evidence_quote_indexes": [0]}],
        "evidence_quotes": [
            {"quote": "完全不在原文里的引用"},
            {"quote": "Windows"},
        ],
        "feedback_type": "Bug",
        "feedback_nature": "product_feedback",
    }
    rules = evaluate_rules(body="应用启动后无法连接本地 Ollama 服务。Windows 11。", analysis=analysis)
    assert rules["quote_total"] == 2
    assert rules["quote_matched"] == 1
    assert rules["exact_match_ratio"] == 0.5
    assert rules["error_count"] >= 1
    assert any(finding["code"] == "low_information_evidence" for finding in rules["findings"])


def test_rule_caps_downgrade_strong_evidence_on_mismatch():
    dims = _judge_payload()["dimensions"]
    dims["evidence"]["verdict"] = "strong"
    rules = evaluate_rules(
        body="应用启动后无法连接本地 Ollama 服务。",
        analysis={
            "feedback_subtype": "configuration",
            "core_problem": "x",
            "summary": "y",
            "problem_units": [],
            "evidence_quotes": [{"quote": "不存在的引用"}],
        },
    )
    capped = apply_rule_caps(dims, rules)
    assert capped["evidence"]["verdict"] == "weak"
    assert capped["evidence"]["needs_human_review"] is True


def test_rule_caps_invalid_subtype():
    dims = _judge_payload()["dimensions"]
    dims["subtype"]["verdict"] = "correct"
    rules = evaluate_rules(
        body="正文",
        analysis={
            "feedback_subtype": "random_slug",
            "core_problem": "x",
            "summary": "y",
            "problem_units": [],
            "evidence_quotes": [{"quote": "正文"}],
        },
    )
    capped = apply_rule_caps(dims, rules)
    assert capped["subtype"]["verdict"] == "incorrect"


def test_process_run_success_and_skip_failed(db_session, provider_control):
    _, ok1 = _seed_analysis(db_session, 971001)
    _, ok2 = _seed_analysis(db_session, 971002)
    _, failed = _seed_analysis(db_session, 971003, status="failed")

    from app.services import auto_evaluation as service

    run, reused = service.create_run(db_session, analysis_ids=None, mode="manual")
    assert reused is False
    assert run.total_count == 3
    assert run.skipped_count == 1

    provider = JudgeProvider()
    service.process_run(run.id, lambda: provider)

    db_session.expire_all()
    run = db_session.get(AutoEvaluationRun, run.id)
    assert run.status == "completed"
    assert run.completed_count == 2
    assert run.failed_count == 0
    assert run.skipped_count == 1
    assert run.total_tokens == 300

    results = {
        item.analysis_id: item
        for item in db_session.scalars(
            select(AutoEvaluationResult).where(AutoEvaluationResult.run_id == run.id)
        )
    }
    assert results[ok1.id].status == "success"
    assert results[ok1.id].dimensions["classification"]["verdict"] == "correct"
    assert results[failed.id].status == "skipped"
    assert "跳过" in (results[failed.id].skip_reason or "")


def test_process_run_invalid_judge_output_marks_failed(db_session):
    _, analysis = _seed_analysis(db_session, 971010)
    from app.services import auto_evaluation as service

    run, _ = service.create_run(db_session, analysis_ids=[analysis.id])
    service.process_run(run.id, lambda: JudgeProvider(outputs=["not json at all"]))
    db_session.expire_all()
    result = db_session.scalars(
        select(AutoEvaluationResult).where(AutoEvaluationResult.run_id == run.id)
    ).first()
    assert result.status == "failed"
    assert "judge" in (result.error_message or "")


def test_retry_failed_creates_new_run(db_session):
    _, analysis = _seed_analysis(db_session, 971020)
    from app.services import auto_evaluation as service

    run, _ = service.create_run(db_session, analysis_ids=[analysis.id])
    service.process_run(run.id, lambda: JudgeProvider(error=LLMError("timeout", code="judge_timeout")))
    db_session.expire_all()
    run = db_session.get(AutoEvaluationRun, run.id)
    assert run.status == "failed"

    retry = service.retry_failed(db_session, run.id)
    assert retry.mode == "retry"
    assert retry.total_count == 1
    service.process_run(retry.id, lambda: JudgeProvider())
    db_session.expire_all()
    retry = db_session.get(AutoEvaluationRun, retry.id)
    assert retry.status == "completed"
    assert retry.parameters["retry_of"] == run.id


def test_idempotency_key_returns_same_run(db_session, client):
    from app.main import app

    _, analysis = _seed_analysis(db_session, 971030)
    app.state.auto_eval_provider_factory = lambda: JudgeProvider()
    try:
        payload = {"analysis_ids": [analysis.id], "idempotency_key": "batch-971030"}
        first = client.post("/api/auto-evaluations/runs", json=payload)
        assert first.status_code == 202
        second = client.post("/api/auto-evaluations/runs", json=payload)
    finally:
        app.state.auto_eval_provider_factory = None
    assert second.status_code == 202
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["reused"] is True


def test_auto_eval_does_not_touch_human_or_analysis(db_session):
    feedback, analysis = _seed_analysis(db_session, 971040)
    from app.models import EvaluationCase

    case = EvaluationCase(feedback_id=feedback.id, issue_number=feedback.issue_number, status="reviewed")
    db_session.add(case)
    db_session.flush()
    human = HumanEvaluation(
        case_id=case.id,
        analysis_id=analysis.id,
        reviewer="A",
        classification_verdict="correct",
        nature_verdict="correct",
        subtype_verdict="correct",
        segmentation_verdict="correct",
        evidence_verdict="weak",
        root_cause_verdict="correct",
        completeness_verdict="partially_sufficient",
        overall_verdict="pass_with_issues",
    )
    db_session.add(human)
    db_session.commit()
    original = dict(analysis.structured_result)

    from app.services import auto_evaluation as service

    run, _ = service.create_run(db_session, analysis_ids=[analysis.id])
    service.process_run(run.id, lambda: JudgeProvider())

    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(HumanEvaluation)) == 1
    assert db_session.get(FeedbackAnalysis, analysis.id).structured_result == original
    assert db_session.get(FeedbackItem, feedback.id).body == feedback.body


def test_stats_aggregate_dimensions_and_prompt_versions(db_session):
    _, a1 = _seed_analysis(db_session, 971050)
    _, a2 = _seed_analysis(db_session, 971051)
    from app.services import auto_evaluation as service

    run, _ = service.create_run(db_session, analysis_ids=[a1.id, a2.id])
    service.process_run(run.id, lambda: JudgeProvider())
    data = service.stats(db_session)
    assert data["totals"]["success"] == 2
    assert data["totals"]["analyses_covered"] == 2
    assert data["dimensions"]["evidence"]["strong"] == 2
    assert data["prompt_versions"][0]["prompt_version"] == "stage3.7-v1"


def test_latest_and_history(db_session):
    _, analysis = _seed_analysis(db_session, 971060)
    from app.services import auto_evaluation as service

    first, _ = service.create_run(db_session, analysis_ids=[analysis.id])
    service.process_run(first.id, lambda: JudgeProvider())
    second, _ = service.create_run(db_session, analysis_ids=[analysis.id])
    service.process_run(second.id, lambda: JudgeProvider())

    latest = service.latest_result(db_session, analysis.id)
    history = service.results_for_analysis(db_session, analysis.id)
    assert latest is not None
    assert latest.run_id == second.id
    assert len(history) == 2


def test_api_requires_targets(client):
    response = client.post("/api/auto-evaluations/runs", json={"analysis_ids": []})
    assert response.status_code == 422


def test_api_latest_404(client):
    response = client.get("/api/auto-evaluations/analyses/999999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "analysis_not_found"
