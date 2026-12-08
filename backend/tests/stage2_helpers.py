"""Shared helpers for Stage 2 tests: seeding feedback and scripted providers."""

from __future__ import annotations

from typing import Any

from app.llm.base import ConnectionResult, LLMError, LLMResponse, LLMProvider
from app.models import FeedbackItem


def seed_feedback(
    db_session,
    issue_number: int,
    *,
    title: str | None = None,
    body: str | None = None,
    labels: list[str] | None = None,
    state: str = "open",
    author: str = "tester",
) -> FeedbackItem:
    item = FeedbackItem(
        issue_key=f"github_issue:{issue_number}",
        issue_number=issue_number,
        source_type="github_issue",
        source_name="Cherry Studio",
        repository="CherryHQ/cherry-studio",
        title=title if title is not None else f"测试反馈 {issue_number}",
        body=body if body is not None else "应用启动后无法连接本地 Ollama 服务，日志显示 ECONNREFUSED。",
        state=state,
        author=author,
        url=f"https://github.com/CherryHQ/cherry-studio/issues/{issue_number}",
        labels=labels or ["bug"],
        comment_count=0,
        raw_payload={"Issue编号": issue_number, "标题": title},
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)
    return item


class ScriptedProvider(LLMProvider):
    """Returns pre-baked raw outputs or raises pre-baked errors, in order."""

    name = "scripted"
    model = "scripted-model"

    def __init__(
        self,
        *,
        outputs: list[str] | None = None,
        errors: list[LLMError] | None = None,
        is_mock: bool = False,
    ) -> None:
        self._outputs = list(outputs or [])
        self._errors = list(errors or [])
        self.is_mock = is_mock
        self.calls = 0

    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:  # noqa: ARG002
        self.calls += 1
        if self._errors:
            raise self._errors.pop(0)
        if not self._outputs:
            raise LLMError("scripted_empty", "脚本化模型没有更多输出")
        return LLMResponse(
            raw_text=self._outputs.pop(0),
            latency_ms=5,
            model=self.model,
            provider=self.name,
            input_tokens=11,
            output_tokens=22,
            total_tokens=33,
            finish_reason="stop",
        )

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(
            ok=True, latency_ms=1, model=self.model, provider=self.name, message="ok"
        )


def make_result_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "feedback_type": "Bug",
        "feedback_subtype": "连接失败",
        "summary": "连接本地 Ollama 服务失败。",
        "core_problem": "配置本地 Ollama 地址后对话提示连接失败。",
        "is_multi_problem": False,
        "needs_manual_review": False,
        "problem_units": [
            {
                "name": "本地模型连接失败",
                "description": "连接本地 Ollama 服务失败",
                "user_scenario": "在设置中配置本地 Ollama 地址后发起对话",
                "actual_behavior": "提示连接失败",
                "expected_behavior": "正常对话",
                "evidence_quote_indexes": [0],
                "confidence": "high",
            }
        ],
        "evidence_quotes": [
            {"quote": "对话提示连接失败", "supports": "连接失败的表现", "related_unit": 0}
        ],
        "evidence_status": "sufficient",
        "environment": {
            "os": None,
            "software_version": None,
            "model_provider": "Ollama",
            "model_name": None,
            "usage_scenario": "本地模型对话",
            "reproduction_steps": None,
            "error_messages": ["ECONNREFUSED"],
        },
        "root_causes": [
            {
                "statement": "日志显示 ECONNREFUSED",
                "category": "confirmed_fact",
                "basis": "原文错误日志",
            },
            {
                "statement": "Ollama 服务未监听预期端口",
                "category": "hypothesis",
                "basis": "仅有连接拒绝信息，尚未验证",
            },
        ],
        "information_completeness": "部分充分",
        "missing_information": ["软件版本", "操作系统"],
        "model_notes": None,
    }
    payload.update(overrides)
    return payload
