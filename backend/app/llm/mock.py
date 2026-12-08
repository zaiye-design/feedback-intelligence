"""Deterministic mock provider.

Used when ``LLM_PROVIDER=mock`` (development without an API key) and by the
automated tests. It never pretends to be a real model: the provider name is
stored on every analysis row and the UI renders a "Mock 模拟" badge. Results
produced this way must never be reported as real model output.
"""

from __future__ import annotations

import json
import re
import time

from app.analysis_taxonomy import guess_nature_from_text
from app.llm.base import LLMProvider, LLMResponse
from app.llm.schema import ConnectionResult

_TYPE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Agent / MCP 工具调用", ("mcp", "agent", "工具调用", "function call", "tool call")),
    ("性能问题", ("很慢", "卡顿", "性能", "加载慢", "cpu", "内存占用", "耗时")),
    ("兼容性问题", ("兼容", "windows", "macos", "linux", "ubuntu", "deb", "arm64", "x86")),
    ("交互体验", ("交互", "界面", "不好用", "难用", "ui", "ux", "布局", "入口")),
    ("Bug", ("崩溃", "闪退", "报错", "错误", "失败", "无法", "不能", "异常", "bug", "error", "exception")),
    ("功能需求", ("希望", "建议", "支持", "增加", "新增", "能否", "可不可以", "feature", "request", "add")),
]

_SPLIT_MARKERS = ("另外", "还有一个", "还有", "此外", "同时", "以及")


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;\n])", text)
    return [p.strip() for p in parts if p.strip()]


def _detect_type(text: str) -> tuple[str, str, str | None]:
    """Deterministic mock classification using the Stage 3.7 vocabulary."""
    nature = guess_nature_from_text(text)
    if nature != "product_feedback":
        subtype = {
            "internal_audit": "internal_audit_task",
            "documentation": "documentation_task",
            "repository_maintenance": "repository_maintenance",
        }[nature]
        return "其他", nature, subtype

    lowered = text.lower()
    for label, keywords in _TYPE_RULES:
        if any(k in lowered for k in keywords):
            subtype = None
            if label == "Bug":
                if "崩溃" in text or "闪退" in text:
                    subtype = "crash"
                elif "无法" in text or "不能" in text:
                    subtype = "connection_failure"
                else:
                    subtype = "other"
            elif label == "功能需求":
                subtype = "other"
            elif label == "性能问题":
                subtype = "performance_degradation"
            elif label == "交互体验":
                subtype = "ui_ux"
            elif label == "兼容性问题":
                subtype = "compatibility"
            return label, nature, subtype
    return "其他", nature, None


def _detect_environment(text: str) -> dict:
    os_name = None
    for name in ("Windows", "macOS", "MacOS", "Linux", "Ubuntu", "Debian", "iOS", "Android"):
        if name.lower() in text.lower():
            os_name = "macOS" if name == "MacOS" else name
            break

    version_match = re.search(r"(?:v|版本\s*)?(\d+\.\d+(?:\.\d+)?)", text)
    version = version_match.group(1) if version_match else None

    provider = None
    for name in ("OpenAI", "Anthropic", "DeepSeek", "Ollama", "Azure", "Gemini", "通义", "智谱"):
        if name.lower() in text.lower():
            provider = name
            break

    errors = re.findall(
        r"((?:ECONNREFUSED|ENOTFOUND|ETIMEDOUT|ERR_[A-Z_]+|[A-Za-z]*Error[:：][^\n。]{0,80}))", text
    )
    return {
        "os": os_name,
        "software_version": version,
        "model_provider": provider,
        "model_name": None,
        "usage_scenario": None,
        "reproduction_steps": None,
        "error_messages": [e.strip() for e in errors[:3]],
    }


class MockProvider(LLMProvider):
    name = "mock"
    model = "mock-stage2"
    is_mock = True

    def __init__(self, latency_ms: int = 5):
        self._latency_ms = latency_ms

    @staticmethod
    def _parse_prompt(user_prompt: str) -> tuple[str, str]:
        title_match = re.search(r"标题：(.+)", user_prompt)
        body_match = re.search(r"正文：\n(.*?)(?:\n\n请|\Z)", user_prompt, re.S)
        title = title_match.group(1).strip() if title_match else ""
        body = body_match.group(1).strip() if body_match else ""
        if body == "（正文为空）":
            body = ""
        return title, body

    def build_result(self, user_prompt: str) -> dict:
        title, body = self._parse_prompt(user_prompt)
        text = f"{title}\n{body}".strip()
        sentences = _split_sentences(body or "")
        feedback_type, feedback_nature, subtype = _detect_type(text)

        multi = any(marker in text for marker in _SPLIT_MARKERS) and len(sentences) >= 2

        quotes = []
        for sentence in sentences[:2]:
            quotes.append(
                {
                    "quote": sentence[:300],
                    "supports": "用户原文中对该问题的直接描述",
                    "related_unit": 0,
                }
            )

        units = []
        if sentences:
            primary = sentences[0][:120]
            units.append(
                {
                    "name": primary[:80] or "用户反馈的问题",
                    "description": primary,
                    "user_scenario": None,
                    "actual_behavior": primary,
                    "expected_behavior": None,
                    "evidence_quote_indexes": [0] if quotes else [],
                    "confidence": "medium",
                }
            )
        if multi and len(sentences) > 1:
            second = sentences[1][:120]
            units.append(
                {
                    "name": f"次要问题：{second[:60]}",
                    "description": second,
                    "user_scenario": None,
                    "actual_behavior": second,
                    "expected_behavior": None,
                    "evidence_quote_indexes": [1] if len(quotes) > 1 else [],
                    "confidence": "low",
                }
            )

        environment = _detect_environment(text)
        root_causes: list[dict] = []
        if environment["error_messages"]:
            root_causes.append(
                {
                    "statement": f"原文出现错误信息：{environment['error_messages'][0]}",
                    "category": "confirmed_fact",
                    "basis": "用户原文直接给出该错误文本",
                }
            )
        root_causes.append(
            {
                "statement": "问题可能与本地服务配置或网络环境有关，需复现验证",
                "category": "hypothesis",
                "basis": "仅根据用户描述推断，原文未确认因果关系",
            }
        )

        signals = sum(
            1
            for value in (
                environment["os"],
                environment["software_version"],
                environment["error_messages"],
                body,
            )
            if value
        )
        completeness = "充分" if signals >= 3 else ("部分充分" if signals >= 2 else "不足")

        missing = [
            item
            for item, present in (
                ("操作系统与软件版本", environment["os"] and environment["software_version"]),
                ("可复现步骤", False),
                ("完整错误日志", bool(environment["error_messages"])),
            )
            if not present
        ]

        return {
            "feedback_type": feedback_type,
            "feedback_nature": feedback_nature,
            "feedback_subtype": subtype,
            "summary": (title or sentences[0] if sentences else "用户提交了一条反馈")[:200],
            "core_problem": (sentences[0] if sentences else title)[:500] or "无法从原文判断核心问题",
            "is_multi_problem": multi if sentences else None,
            "needs_manual_review": not sentences or multi is None,
            "problem_units": units,
            "evidence_quotes": quotes,
            "evidence_status": "sufficient" if quotes else "insufficient_evidence",
            "environment": environment,
            "root_causes": root_causes,
            "information_completeness": completeness,
            "missing_information": missing,
            "model_notes": "由 Mock 模式生成的确定性模拟结果，仅用于开发与测试。",
        }

    def complete(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        started = time.perf_counter()
        payload = json.dumps(self.build_result(user_prompt), ensure_ascii=False)
        # Rough 4-chars-per-token estimate so mock runs also exercise usage fields.
        input_tokens = max(1, len(system_prompt) // 4)
        output_tokens = max(1, len(payload) // 4)
        return LLMResponse(
            raw_text=payload,
            latency_ms=self._latency_ms,
            model=self.model,
            provider=self.name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=input_tokens + output_tokens,
            finish_reason="stop",
        )

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(
            ok=True,
            message="Mock 模式无需连接真实模型服务（结果为模拟数据）",
            provider=self.name,
            model=self.model,
            latency_ms=0,
        )
