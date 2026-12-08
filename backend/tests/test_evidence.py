"""Evidence validation: quotes must be exact substrings of the original body."""

from __future__ import annotations

from app.llm.schema import AnalysisResult
from app.services.analysis import validate_evidence
from tests.stage2_helpers import make_result_payload

BODY = (
    "在设置中配置本地 Ollama 地址后，对话提示连接失败，日志显示 ECONNREFUSED。"
    "系统是 Windows 11，版本 1.2.3。希望尽快修复。"
)


def _result(**overrides) -> AnalysisResult:
    return AnalysisResult.model_validate(make_result_payload(**overrides))


def test_exact_quote_is_valid():
    result = _result()
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "valid"
    assert validation["valid"] == 1
    assert validation["invalid"] == 0
    assert validation["checks"][0]["valid"] is True


def test_nonexistent_quote_is_invalid():
    result = _result(
        evidence_quotes=[{"quote": "这句话不在原文里", "supports": "测试", "related_unit": 0}]
    )
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "invalid"
    assert validation["checks"][0]["valid"] is False
    assert "未能" in validation["checks"][0]["reason"]


def test_rewritten_quote_is_invalid():
    result = _result(
        evidence_quotes=[
            {"quote": "配置 Ollama 地址后连接失败", "supports": "改写后的总结", "related_unit": 0}
        ]
    )
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "invalid"
    assert validation["checks"][0]["valid"] is False


def test_whitespace_and_newline_differences_are_tolerated():
    body = "第一行：连接失败\n第二行：ECONNREFUSED"
    result = _result(
        evidence_quotes=[
            {"quote": "第一行：连接失败 第二行：ECONNREFUSED", "supports": "跨行引用", "related_unit": None}
        ]
    )
    validation = validate_evidence(result, body)
    assert validation["status"] == "valid"


def test_multiple_quotes_mixed_status_is_partial():
    result = _result(
        evidence_quotes=[
            {"quote": "日志显示 ECONNREFUSED", "supports": "错误信息", "related_unit": 0},
            {"quote": "完全不存在的一句话", "supports": "编造", "related_unit": 0},
        ]
    )
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "partial"
    assert validation["total"] == 2
    assert validation["valid"] == 1
    assert validation["invalid"] == 1


def test_insufficient_evidence_status():
    result = _result(
        evidence_status="insufficient_evidence",
        evidence_quotes=[],
    )
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "insufficient"
    assert validation["total"] == 0


def test_missing_body_marks_quotes_unverifiable():
    result = _result()
    validation = validate_evidence(result, None)
    assert validation["status"] == "invalid"
    assert validation["invalid"] == 1
    assert "原文正文为空" in validation["checks"][0]["reason"]


def test_partial_quote_is_not_accepted():
    # A substring of a real sentence still counts only when it is contiguous
    # text that actually exists; a truncated middle fragment must not match.
    result = _result(
        evidence_quotes=[
            {"quote": "Ollama 地址后对话提示连接失败日志", "supports": "拼接", "related_unit": 0}
        ]
    )
    validation = validate_evidence(result, BODY)
    assert validation["status"] == "invalid"
