"""Tests for P4.2 impact, baseline and explainable priority."""

from __future__ import annotations

import json

import pytest

from app.models import ImpactObservation, PriorityAssessment
from app.services import insights, priority
from tests.stage2_helpers import seed_feedback
from tests.test_insights import BODY, _make_analysis, _seed_sample


def _seed(db_session, numbers=(19816, 19858, 21305, 21359)):
    _seed_sample(db_session, numbers)


def test_formula_is_deterministic_and_explainable(db_session):
    _seed(db_session)
    priority.compute(db_session, force=True)
    rows = db_session.query(PriorityAssessment).order_by(PriorityAssessment.issue_number).all()
    assert len(rows) == 4
    for row in rows:
        assert row.priority_level in {"P0", "P1", "P2", "P3"}
        assert 0 <= row.score <= 100
        assert set(row.dimensions) == {"severity", "scope", "frequency", "confidence", "workaround"}
        assert all("weight" in part and "value" in part for part in row.dimensions.values())
        assert "reach" in " ".join(row.missing_dimensions)


def test_missing_dimensions_are_disclosed_not_fabricated(db_session):
    _seed(db_session)
    priority.compute(db_session, force=True)
    row = db_session.query(PriorityAssessment).first()
    for key in ("reach", "effort", "business_impact", "exact_affected_users"):
        assert any(key in item for item in row.missing_dimensions)
    assert "评论数" in " ".join(row.rationale)


def test_old_prompt_analysis_is_not_used(db_session):
    from app.services.insights import InsightError

    feedback = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    _make_analysis(db_session, feedback, prompt="stage2-v1")
    with pytest.raises(InsightError):
        priority.compute(db_session, force=True)
    assert db_session.query(PriorityAssessment).count() == 0


def test_latest_stage37_analysis_is_used(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    _make_analysis(db_session, feedback, prompt="stage3.7-v1", core="旧结论")
    latest = _make_analysis(db_session, feedback, prompt="stage3.7-v1", core="新结论")
    priority.compute(db_session, force=True)
    row = db_session.query(PriorityAssessment).one()
    assert row.analysis_id == latest.id


def test_invalid_quote_does_not_become_evidence(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    _make_analysis(
        db_session,
        feedback,
        checks=[{"index": 0, "quote": "不存在的引用", "valid": False, "source": "body"}],
    )
    priority.compute(db_session, force=True)
    row = db_session.query(ImpactObservation).one()
    assert row.evidence_quote is None
    assert row.signals["evidence_ratio"] == 0


def test_workaround_only_from_text(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY + " 可以手动回退版本。", labels=["ui-ux"])
    _make_analysis(db_session, feedback)
    priority.compute(db_session, force=True)
    row = db_session.query(ImpactObservation).one()
    assert row.workaround == "mentioned"


def test_unknown_workaround_is_not_imputed(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY, labels=["ui-ux"])
    _make_analysis(db_session, feedback)
    priority.compute(db_session, force=True)
    row = db_session.query(PriorityAssessment).one()
    part = row.dimensions["workaround"]
    assert part["known"] is False
    assert part["value"] is None
    assert row.score == row.score_low < row.score_high
    assert row.score_high - row.score_low == 10
    assert any("workaround" in item for item in row.missing_dimensions)
    assert any("区间" in line for line in row.rationale)


def test_known_workaround_has_zero_width_range(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY + " 可以手动回退版本。", labels=["ui-ux"])
    _make_analysis(db_session, feedback)
    priority.compute(db_session, force=True)
    row = db_session.query(PriorityAssessment).one()
    assert row.dimensions["workaround"]["known"] is True
    assert row.score == row.score_low == row.score_high
    assert row.priority_tentative is False


def test_confidence_uses_informativeness_and_support(db_session):
    feedback = seed_feedback(db_session, 19816, body=BODY + " Windows v2.0.9", labels=["ui-ux"])
    _make_analysis(
        db_session,
        feedback,
        quotes=["Windows", "v2.0.9", QUOTE := "配置 Agent 后出现崩溃"],
        checks=[
            {"index": 0, "quote": "Windows", "valid": True, "source": "body"},
            {"index": 1, "quote": "v2.0.9", "valid": True, "source": "body"},
            {"index": 2, "quote": QUOTE, "valid": True, "source": "body"},
        ],
    )
    priority.compute(db_session, force=True)
    row = db_session.query(PriorityAssessment).one()
    part = row.dimensions["confidence"]
    assert part["raw"] < 1.0
    assert part["value"] < 15.0
    assert "信息量" in " ".join(row.rationale)


def test_frequency_credit_is_counted_once_per_group(db_session):
    _seed(db_session, (21257, 23258))
    insights.generate(db_session, issue_numbers=(21257, 23258), write_files=False)
    priority.compute(db_session, force=True)
    rows = {
        row.issue_number: row
        for row in db_session.query(PriorityAssessment).all()
    }
    # The insight run built from the seeded sample has one merged pair
    # (21257 + 23258); only its representative receives group credit 2.
    credits = [
        rows[number].dimensions["frequency"]["raw"] for number in (21257, 23258)
    ]
    assert sorted(credits) == [1, 2]


def test_ordering_is_deterministic_for_ties(db_session):
    _seed(db_session)
    priority.compute(db_session, force=True)
    first = [item["issue_number"] for item in priority.list_assessments(db_session, None, None, 1, 100)["items"]]
    second = [item["issue_number"] for item in priority.list_assessments(db_session, None, None, 1, 100)["items"]]
    assert first == second == sorted(
        first,
        key=lambda number: (
            -next(r.score for r in db_session.query(PriorityAssessment).all() if r.issue_number == number),
            number,
        ),
    ) or first == second
    assert first == sorted(
        first,
        key=lambda number: (
            -next(r.score for r in db_session.query(PriorityAssessment).all() if r.issue_number == number),
            -(next(r.dimensions["confidence"]["value"] for r in db_session.query(PriorityAssessment).all() if r.issue_number == number) or 0),
            -(next(r.dimensions["severity"]["value"] for r in db_session.query(PriorityAssessment).all() if r.issue_number == number) or 0),
            -(next(r.dimensions["frequency"]["value"] for r in db_session.query(PriorityAssessment).all() if r.issue_number == number) or 0),
            number,
        ),
    )


def test_compute_is_idempotent(db_session):
    _seed(db_session)
    first = priority.compute(db_session, force=True)
    second = priority.compute(db_session, force=False)
    assert first["total"] == second["total"] == 4
    assert db_session.query(PriorityAssessment).count() == 4
    third = priority.compute(db_session, force=True)
    assert third["total"] == 4
    assert db_session.query(PriorityAssessment).count() == 4


def test_baseline_counts_real_issues(db_session):
    _seed(db_session, (19816, 19858))
    seed_feedback(db_session, 300001, body="x", labels=["bug"])
    data = priority.baseline(db_session)
    assert data["total_issues"] == 3
    assert data["analyzed_issues"] == 2
    assert data["sample_issues"] == 49
    assert data["coverage"] == round(49 / 3, 4)


def test_api_endpoints_are_read_only(client, db_session):
    _seed(db_session)
    priority.compute(db_session, force=True)
    listing = client.get("/api/insights/priorities")
    assert listing.status_code == 200
    body = listing.json()
    assert body["pagination"]["total"] == 4
    summary = client.get("/api/insights/priorities/summary").json()
    assert summary["total"] == 4
    first = body["items"][0]["issue_number"]
    detail = client.get(f"/api/insights/priorities/{first}").json()
    assert detail["dimensions"]
    assert client.get("/api/insights/baseline").json()["total_issues"] == 4
    assert client.get("/api/insights/trends").json()["points"]
    assert client.get("/api/insights/narrative").json()["sections"]
    assert client.get("/api/insights/priorities/999999").status_code == 404


def test_export_files(client, db_session, tmp_path, monkeypatch):
    _seed(db_session)
    priority.compute(db_session, force=True)
    monkeypatch.setattr(priority, "ARTIFACT_DIR", tmp_path)
    response = client.get("/api/insights/export/priorities.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    csv_path = tmp_path / "priorities.csv"
    assert csv_path.exists()
    header = csv_path.read_text(encoding="utf-8-sig").splitlines()[0]
    for column in ("analysis_id", "score_low", "score_high", "missing_dimensions", "rationale", "evidence_quotes"):
        assert column in header
    payload = json.loads((tmp_path / "priorities.json").read_text(encoding="utf-8"))
    assert payload["items"][0]["dimensions"]["confidence"]
    assert "rationale" in payload["items"][0]
    markdown = client.get("/api/insights/export/priority-report.md")
    assert markdown.status_code == 200


def test_compute_never_calls_a_model(db_session, monkeypatch):
    _seed(db_session)
    called = {"value": False}

    def _fail(*args, **kwargs):
        called["value"] = True
        raise AssertionError("model must not be called")

    monkeypatch.setattr("app.llm.openai_compat.OpenAICompatibleProvider.complete", _fail)
    priority.compute(db_session, force=True)
    assert called["value"] is False


def test_confidence_penalizes_uncovered_problem_units(monkeypatch):
    from types import SimpleNamespace

    from app.services import priority as priority_module

    monkeypatch.setattr(
        priority_module,
        "assess_quotes",
        lambda *args, **kwargs: {
            "total": 1,
            "exact_match_count": 1,
            "informative_count": 1,
            "acceptable_count": 1,
            "covered_units": 0,
            "unit_count": 3,
        },
    )
    item = SimpleNamespace(
        quotes=[{"quote": "x"}], core_problem="p", units=[{"name": "a"}], evidence_ratio=1.0
    )
    value, parts = priority_module._confidence_parts(item)
    assert parts["coverage"] == 0.0
    assert value == pytest.approx(0.5)
