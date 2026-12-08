"""Stage 3.7: evidence relevance checks (exact match + informativeness)."""

from __future__ import annotations

from app.services.evidence_quality import assess_quotes, evaluate_quote

BODY = (
    "更新到 2.0.9 后，只要切换话题界面就非常卡顿，响应很慢。"
    "另外导出对话为 Markdown 时直接报错，无法生成文件。"
    "环境：Windows 11，v2.0.9。解决问题"
)


def _check(quote: str, supports: str = "用户原文中对该问题的直接描述") -> dict:
    return {"index": 0, "quote": quote, "supports": supports, "valid": True, "reason": "原文匹配"}


def test_complete_relevant_quote_is_strong():
    quote = "更新到 2.0.9 后，只要切换话题界面就非常卡顿，响应很慢。"
    result = assess_quotes([_check(quote)], core_problem="切换话题时界面卡顿", units=[])
    assert result["verdict"] == "strong"
    assert result["per_quote"][0]["informative"] is True
    assert result["per_quote"][0]["relevant"] is True


def test_version_only_quote_is_not_informative():
    result = evaluate_quote("v2.0.9", supports="")
    assert result["exact_match"] is True
    assert result["informative"] is False
    assert "版本" in result["reason"]


def test_os_only_quote_is_not_informative():
    result = evaluate_quote("Windows", supports="")
    assert result["informative"] is False
    assert "系统" in result["reason"] or "环境" in result["reason"]


def test_generic_filler_quote_is_not_informative():
    result = evaluate_quote("解决问题", supports="")
    assert result["informative"] is False


def test_irrelevant_quote_gets_low_relevance():
    result = evaluate_quote("环境：Windows 11", supports="切换话题时卡顿")
    assert result["relevant"] is False


def test_evidence_pack_with_only_weak_quotes_is_weak_or_insufficient():
    checks = [
        _check("Windows"),
        _check("v2.0.9"),
    ]
    result = assess_quotes(checks, core_problem="切换话题时卡顿", units=[])
    assert result["verdict"] in {"weak", "insufficient"}
    assert result["per_quote"][0]["acceptable"] is False
    assert result["requires_manual_review"] is True
    assert result["exact_match_count"] == 2  # 匹配 ≠ 有效，统计仍然保留


def test_mixed_weak_and_strong_quotes_are_partial():
    checks = [
        _check("Windows"),
        _check("另外导出对话为 Markdown 时直接报错，无法生成文件。"),
    ]
    result = assess_quotes(checks, core_problem="导出 Markdown 报错", units=[])
    assert result["verdict"] == "weak"
    assert result["per_quote"][0]["acceptable"] is False
    assert result["per_quote"][1]["acceptable"] is True
    assert result["requires_manual_review"] is True


def test_no_quotes_is_insufficient():
    result = assess_quotes([], core_problem="x", units=[])
    assert result["verdict"] == "insufficient"
    assert result["per_quote"] == []


def test_auto_relevance_is_marked_heuristic():
    result = assess_quotes(
        [_check("更新到 2.0.9 后，只要切换话题界面就非常卡顿，响应很慢。")],
        core_problem="切换话题时界面卡顿",
        units=[],
    )
    assert "启发式" in result["note"]
