"""Deterministic judge used only when AUTO_EVAL_MOCK_JUDGE=true.

Real users always evaluate with the configured model; this provider exists so
automated tests and local demos can exercise the full pipeline without API cost.
"""

from __future__ import annotations

import json
import re

from app.llm.base import LLMProvider, LLMResponse
from app.llm.judge import DIMENSIONS


class MockJudgeProvider(LLMProvider):
    name = "mock-judge"
    model = "mock-judge-v1"
    is_mock = True

    def complete(self, system: str, user: str) -> LLMResponse:
        body_match = re.search(r'"body": "(.*?)",\n  "labels"', user, re.S)
        body = (body_match.group(1) if body_match else "").replace('\\"', '"')
        quote_match = re.search(r'"quote": "(.*?)"', user)
        quote = quote_match.group(1) if quote_match else (body[:40] or "无正文")

        dims = {
            key: {
                "verdict": "correct" if key not in {"overall"} else "pass_with_issues",
                "basis": f"Mock 评审：{key} 维度按原文与结构检查，未发现硬性冲突。",
                "evidence": [quote] if key in {"classification", "evidence"} else [],
                "confidence": "medium",
                "needs_human_review": key in {"evidence", "nature"},
            }
            for key in DIMENSIONS
        }
        dims["evidence"]["verdict"] = "weak"
        dims["completeness"]["verdict"] = "partially_sufficient"
        payload = {
            "dimensions": dims,
            "is_badcase": False,
            "needs_human_review": True,
            "summary": "Mock 评审通过，存在需要人工确认的弱证据。",
        }
        text = json.dumps(payload, ensure_ascii=False)
        return LLMResponse(
            raw_text=text,
            latency_ms=8,
            model=self.model,
            provider=self.name,
            input_tokens=len(user) // 4,
            output_tokens=len(text) // 4,
            total_tokens=(len(user) + len(text)) // 4,
            finish_reason="stop",
        )

    def test_connection(self):  # pragma: no cover
        raise NotImplementedError
