"""Tests for the P4.1 offline product-insight pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.models import FeedbackAnalysis, InsightProblem, InsightRelation, InsightRun
from app.services import insights

BODY = "用户在 Windows 上配置 Agent 后出现崩溃，日志显示 ECONNREFUSED。"
QUOTE = "配置 Agent 后出现崩溃"

GROUP_ISSUES = (21305, 21359, 21257, 23258)
SINGLETONS = (19816, 19858)


def _make_analysis(
    db_session,
    feedback,
    *,
    prompt: str = "stage3.7-v1",
    feedback_type: str = "Agent / MCP 工具调用",
    subtype: str = "agent_tool_call",
    core: str = "Agent 工具调用链路缺失",
    quotes: list[str] | None = None,
    checks: list[dict] | None = None,
    units: int = 1,
) -> FeedbackAnalysis:
    quotes = quotes or [QUOTE]
    structured = {
        "core_problem": core,
        "feedback_type": feedback_type,
        "feedback_subtype": subtype,
        "problem_units": [
            {
                "name": f"问题单元 {i + 1}",
                "description": core,
                "actual_behavior": core,
                "evidence_quote_indexes": [i],
            }
            for i in range(units)
        ],
        "evidence_quotes": [
            {"quote": quote, "supports": core, "related_unit": 0} for quote in quotes
        ],
        "root_causes": [],
    }
    validation = {
        "status": "valid",
        "total": len(quotes),
        "valid": len(quotes),
        "checks": checks
        or [
            {"index": i, "quote": q, "valid": True, "source": "body", "reason": None}
            for i, q in enumerate(quotes)
        ],
    }
    analysis = FeedbackAnalysis(
        feedback_id=feedback.id,
        prompt_version=prompt,
        provider="openai_compat",
        model="deepseek-flash",
        analysis_status="success",
        feedback_type=feedback_type,
        feedback_subtype=subtype,
        core_problem=core,
        structured_result=structured,
        evidence_validation=validation,
        evidence_validation_status="valid",
    )
    db_session.add(analysis)
    db_session.commit()
    db_session.refresh(analysis)
    return analysis


def _seed_sample(db_session, numbers=SINGLETONS + GROUP_ISSUES):
    from tests.stage2_helpers import seed_feedback

    for index, number in enumerate(numbers):
        labels = ["agent"] if number in GROUP_ISSUES else ["ui-ux"]
        feedback = seed_feedback(
            db_session,
            number,
            title=f"Sample issue {number}",
            body=BODY,
            labels=labels,
        )
        _make_analysis(
            db_session,
            feedback,
            core=f"问题 {number}",
            units=1,
            feedback_type="Agent / MCP 工具调用" if number in GROUP_ISSUES else "Bug",
            subtype="agent_tool_call" if number in GROUP_ISSUES else "ui_ux",
        )
    return numbers


def test_sample_constant_is_49_and_excludes_internal_audit():
    assert len(insights.SAMPLE_ISSUES) == 50
    assert 19830 in insights.SAMPLE_ISSUES
    assert insights.EXCLUDED_ISSUES == (19830,)
    assert len(insights.SAMPLE_ISSUES) - 1 == 49


def test_generation_merges_only_known_pairs(db_session):
    _seed_sample(db_session)
    run, reused = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    assert reused is False
    problems = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    assert len(problems) == 5  # one merged cluster + four singletons
    merged = [p for p in problems if p.status == "merged"]
    assert len(merged) == 1
    assert {n for p in merged for n in p.issue_numbers} == {21257, 23258}
    assert sum(p.issue_count for p in problems) == 6


def test_same_module_does_not_merge_by_default(db_session):
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    problems = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    agent_singletons = [
        p for p in problems if p.status == "singleton" and p.module == "Agent"
    ]
    assert all(p.issue_count == 1 for p in agent_singletons)
    assert len(merged := [p for p in problems if p.status == "merged"]) == 1


def test_invalid_quote_is_excluded_from_evidence(db_session):
    from tests.stage2_helpers import seed_feedback

    feedback = seed_feedback(db_session, 25919, body=BODY, labels=["models"])
    _make_analysis(
        db_session,
        feedback,
        quotes=[QUOTE, "不存在的原文片段"],
        checks=[
            {"index": 0, "quote": QUOTE, "valid": True, "source": "body", "reason": None},
            {
                "index": 1,
                "quote": "不存在的原文片段",
                "valid": False,
                "source": "body",
                "reason": "未在正文中找到",
            },
        ],
    )
    run, _ = insights.generate(db_session, issue_numbers=[25919], write_files=False)
    problem = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).one()
    assert problem.evidence_quality == "partial"
    assert all(item["issue_number"] == 25919 for item in problem.evidence)
    assert all("不存在" not in item["quote"] for item in problem.evidence)


def test_old_prompt_is_not_counted_and_latest_is_used(db_session):
    from tests.stage2_helpers import seed_feedback

    feedback = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    old = _make_analysis(
        db_session, feedback, prompt="stage2-v1", core="旧分析问题", subtype="ui_ux"
    )
    new = _make_analysis(db_session, feedback, core="新分析问题", subtype="ui_ux")
    run, _ = insights.generate(db_session, issue_numbers=[19816], write_files=False)
    problem = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).one()
    assert problem.issue_numbers == [19816]
    assert "新分析问题" in problem.core_problem
    member = problem.evidence[0]["analysis_id"] if problem.evidence else None
    assert member == new.id
    assert old.id != new.id


def test_missing_data_is_not_fabricated(db_session):
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    problems = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    for problem in problems:
        assert "reach（受影响用户规模）" in " ".join(problem.missing_dimensions)
        assert "effort（开发成本）" in " ".join(problem.missing_dimensions)
        assert problem.score_breakdown["priority_label"] >= 0
        assert "reach" not in problem.score_breakdown
        assert problem.confidence in {"high", "medium", "low"}


def test_priority_is_deterministic(db_session):
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    first = {
        p.slug: (p.score, p.tier, p.rank)
        for p in db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id)
    }
    rebuilt, _ = insights.generate(
        db_session,
        issue_numbers=SINGLETONS + GROUP_ISSUES,
        force=True,
        write_files=False,
    )
    second = {
        p.slug: (p.score, p.tier, p.rank)
        for p in db_session.query(InsightProblem).filter(InsightProblem.run_id == rebuilt.id)
    }
    assert first == second


def test_force_keeps_previous_snapshot(db_session):
    _seed_sample(db_session)
    first, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    second, _ = insights.generate(
        db_session,
        issue_numbers=SINGLETONS + GROUP_ISSUES,
        force=True,
        write_files=False,
    )
    assert second.id != first.id
    assert db_session.query(InsightRun).count() == 2
    db_session.refresh(first)
    assert first.superseded_by_run_id == second.id
    assert insights.latest_run(db_session).id == second.id


def test_21305_21359_is_candidate_not_merged(db_session):
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    problems = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    for problem in problems:
        assert not ({21305, 21359} <= set(problem.issue_numbers))
    relations = (
        db_session.query(InsightRelation).filter(InsightRelation.run_id == run.id).all()
    )
    assert any({rel.issue_a, rel.issue_b} == {21305, 21359} for rel in relations)


def test_generation_is_idempotent(db_session):
    _seed_sample(db_session)
    first, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    second, reused = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    assert reused is True
    assert first.id == second.id
    assert db_session.query(InsightRun).count() == 1


def test_excluded_issue_is_removed_from_sample(db_session):
    from tests.stage2_helpers import seed_feedback

    audit = seed_feedback(db_session, 19830, body=BODY)
    _make_analysis(db_session, audit, core="内部审计", feedback_type="其他")
    product = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    _make_analysis(db_session, product, core="产品问题", subtype="ui_ux")
    run, _ = insights.generate(db_session, issue_numbers=[19830, 19816], write_files=False)
    assert run.sample_size == 1
    problems = db_session.query(InsightProblem).filter(InsightProblem.run_id == run.id).all()
    assert all(19830 not in p.issue_numbers for p in problems)
    assert run.totals["excluded_issue"] == 19830


def test_empty_sample_raises(db_session):
    with pytest.raises(insights.InsightError):
        insights.generate(db_session, issue_numbers=[999999], write_files=False)


def test_no_llm_call_is_made(db_session, monkeypatch):
    from app.llm import openai_compat

    def fail(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("insights must not call an LLM")

    monkeypatch.setattr(openai_compat.OpenAICompatibleProvider, "complete", fail)
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=False
    )
    assert run.totals["model_calls"] == 0


def test_artifacts_are_written(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(insights, "ARTIFACT_DIR", tmp_path)
    _seed_sample(db_session)
    run, _ = insights.generate(
        db_session, issue_numbers=SINGLETONS + GROUP_ISSUES, write_files=True
    )
    assert (tmp_path / "product-insights-report.md").exists()
    payload = json.loads((tmp_path / "product-insights.json").read_text(encoding="utf-8"))
    assert payload["totals"]["problem_count"] == 5
    assert len(payload["problems"]) == 5
    assert payload["model_calls"] == 0


def test_api_endpoints(db_session, client, tmp_path, monkeypatch):
    monkeypatch.setattr(insights, "ARTIFACT_DIR", tmp_path)
    _seed_sample(db_session)
    generate = client.post(
        "/api/insights/generate",
        params={"force": "true"},
    )
    assert generate.status_code == 200
    payload = generate.json()
    assert payload["sample_size"] == 6

    overview = client.get("/api/insights/overview")
    assert overview.status_code == 200
    assert overview.json()["totals"]["problem_count"] == 5

    listing = client.get("/api/insights/problems", params={"tier": "high"})
    assert listing.status_code == 200
    body = listing.json()
    assert body["pagination"]["total"] >= 1

    problem_id = client.get("/api/insights/problems").json()["items"][0]["id"]
    detail = client.get(f"/api/insights/problems/{problem_id}")
    assert detail.status_code == 200
    assert detail.json()["members"]

    themes = client.get("/api/insights/themes")
    assert themes.status_code == 200
    assert themes.json()["total"] >= 1

    report = client.get("/api/insights/report")
    assert report.status_code == 200
    assert report.json()["problems"]

    export = client.get("/api/insights/export/markdown")
    assert export.status_code == 200
    assert "产品洞察报告" in export.text

    missing = client.get("/api/insights/problems/999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "insight_problem_not_found"


def test_page_load_logic_does_not_generate(client, db_session):
    """Reading endpoints must never create a run (no model call / no cost)."""
    client.get("/api/insights/overview")
    assert db_session.query(InsightRun).count() == 0
