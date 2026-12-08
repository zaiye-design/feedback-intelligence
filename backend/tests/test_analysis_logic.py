"""Analysis quality tests on the deterministic mock provider.

These validate schema handling and prompt plumbing, NOT real model accuracy.
"""

from __future__ import annotations

from app.llm.mock import MockProvider
from app.llm.prompts import SYSTEM_PROMPT, FeedbackPromptInput, build_user_prompt
from app.services.analysis import parse_analysis, validate_evidence


def _analyse(title: str, body: str):
    prompt = build_user_prompt(
        FeedbackPromptInput(
            issue_number=1,
            title=title,
            body=body,
            labels=["bug"],
            author="tester",
            state="open",
            comment_count=0,
        )
    )
    response = MockProvider().complete(SYSTEM_PROMPT, prompt)
    return parse_analysis(response.raw_text), body


def test_bug_classification():
    result, _ = _analyse("无法连接本地 Ollama", "配置本地 Ollama 地址后对话提示连接失败。")
    assert result.feedback_type == "Bug"
    assert result.feedback_subtype == "connection_failure"
    assert result.feedback_nature == "product_feedback"


def test_feature_request_classification():
    result, _ = _analyse("希望支持深色模式", "希望支持深色模式，夜间使用太刺眼。")
    assert result.feedback_type == "功能需求"


def test_multi_problem_is_split():
    body = "应用启动后白屏。另外，导出对话为 Markdown 后中文乱码，希望修复。"
    result, _ = _analyse("启动白屏与导出乱码", body)
    assert result.is_multi_problem is True
    assert len(result.problem_units) >= 2
    assert all(unit.name for unit in result.problem_units)


def test_single_problem_stays_single():
    result, _ = _analyse("知识库导入 PDF 后无法检索", "知识库导入 PDF 后无法检索。")
    assert result.is_multi_problem is False
    assert len(result.problem_units) == 1


def test_environment_fields_are_not_guessed():
    result, _ = _analyse("知识库检索异常", "知识库导入 PDF 后无法检索。")
    assert result.environment.os is None
    assert result.environment.software_version is None
    assert result.environment.model_provider is None
    assert result.environment.model_name is None
    assert result.environment.reproduction_steps is None


def test_environment_is_extracted_when_present():
    body = "Windows 11 上使用 v1.2.3 连接 Ollama 失败，日志显示 ECONNREFUSED。"
    result, _ = _analyse("连接失败", body)
    assert result.environment.os == "Windows"
    assert result.environment.software_version is not None
    assert result.environment.model_provider == "Ollama"
    assert "ECONNREFUSED" in result.environment.error_messages[0]


def test_confirmed_facts_and_hypotheses_are_separated():
    body = "连接失败，日志显示 ECONNREFUSED。"
    result, _ = _analyse("连接失败", body)
    categories = {cause.category for cause in result.root_causes}
    assert "confirmed_fact" in categories
    assert "hypothesis" in categories
    fact = next(c for c in result.root_causes if c.category == "confirmed_fact")
    hypothesis = next(c for c in result.root_causes if c.category == "hypothesis")
    assert "ECONNREFUSED" in fact.statement
    assert "可能" in hypothesis.statement or "需" in hypothesis.basis


def test_evidence_quotes_match_original_body():
    body = "知识库导入 PDF 后无法检索。期望能检索到 PDF 内容。"
    result, _ = _analyse("PDF 检索", body)
    validation = validate_evidence(result, body)
    assert validation["status"] == "valid"
    assert validation["valid"] == validation["total"]
    assert all(check["quote"] in body or check["valid"] for check in validation["checks"])


def test_empty_body_yields_insufficient_evidence():
    result, _ = _analyse("空正文反馈", "")
    assert result.evidence_status == "insufficient_evidence"
    validation = validate_evidence(result, "")
    assert validation["status"] == "insufficient"


def test_rewritten_quote_is_rejected_by_validator():
    body = "应用启动后白屏。"
    result, _ = _analyse("白屏", body)
    tampered = result.model_copy(
        update={
            "evidence_quotes": [
                result.evidence_quotes[0].model_copy(update={"quote": "应用启动之后出现白屏"})
            ]
        }
    )
    validation = validate_evidence(tampered, body)
    assert validation["status"] == "invalid"


def test_title_quote_is_marked_as_title_not_body():
    from app.llm.schema import AnalysisResult
    from tests.stage2_helpers import make_result_payload

    title = "[Feature]: Please add a 'click-to-copy' button to code snippets in the chat window."
    body = "The chat window lacks a copy button; users must select text manually."
    payload = make_result_payload(
        evidence_quotes=[
            {"quote": title, "supports": "用户诉求是点击复制", "related_unit": 0}
        ]
    )
    result = AnalysisResult.model_validate(payload)
    validation = validate_evidence(result, body, title)
    check = validation["checks"][0]
    assert check["valid"] is False
    assert check["source"] == "title"
    assert "标题" in check["reason"]
    assert validation["status"] == "invalid"


def test_body_quote_still_valid_with_title_present():
    from app.llm.schema import AnalysisResult
    from tests.stage2_helpers import make_result_payload

    body = "The chat window lacks a copy button; users must select text manually."
    title = "[Feature]: copy button"
    payload = make_result_payload(
        evidence_quotes=[
            {
                "quote": "The chat window lacks a copy button",
                "supports": "聊天窗口缺少复制按钮",
                "related_unit": 0,
            }
        ]
    )
    result = AnalysisResult.model_validate(payload)
    validation = validate_evidence(result, body, title)
    assert validation["checks"][0]["valid"] is True
    assert validation["checks"][0]["source"] == "body"
    assert validation["status"] == "valid"
