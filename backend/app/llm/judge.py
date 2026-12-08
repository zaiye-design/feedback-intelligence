"""Independent LLM-as-a-judge prompt and parser (Stage 3.10).

The judge is explicitly told not to trust the analysed model. Its output is a
*quality assessment*, never ground truth.
"""

from __future__ import annotations

import json
from typing import Any

JUDGE_PROMPT_VERSION = "auto-eval-v1"

DIMENSIONS = [
    "classification",
    "nature",
    "subtype",
    "segmentation",
    "evidence",
    "root_cause",
    "completeness",
    "overall",
]

VERDICTS: dict[str, set[str]] = {
    "classification": {"correct", "partially_correct", "incorrect", "uncertain"},
    "nature": {"correct", "partially_correct", "incorrect", "uncertain"},
    "subtype": {"correct", "partially_correct", "incorrect", "uncertain"},
    "segmentation": {"correct", "over_split", "under_split", "missed_problem", "uncertain"},
    "evidence": {"strong", "weak", "insufficient", "uncertain"},
    "root_cause": {"correct", "partially_correct", "incorrect", "uncertain"},
    "completeness": {"sufficient", "partially_sufficient", "insufficient", "uncertain"},
    "overall": {"pass", "pass_with_issues", "fail", "needs_review"},
}

CONFIDENCE = {"high", "medium", "low"}

SYSTEM_PROMPT = """你是一名独立的 AI 输出质量评审员（LLM-as-a-Judge）。你的任务是审查另一个模型对用户反馈的分析结果，而不是替它重新分析。

工作原则：
1. 不要默认相信被评审模型的结论。先阅读原始反馈，再逐项核对分析结果。
2. 主动寻找分类错误、问题遗漏、过度拆分、证据不匹配和把推测写成事实的情况。
3. 每一条证据引用都必须能在原始正文中逐字找到，并且真正支持对应结论；低信息量片段（如单独的系统名、版本号）不能算强证据。
4. 无法判断时使用 uncertain，不要猜测；不得补造原文中不存在的信息。
5. 根因只有在原文明确陈述时才可视为 confirmed_fact，否则只能是 possible_cause / hypothesis。
6. 你输出的是质量评估，不是 Ground Truth，也不代表用户真实意图。

只输出一个 JSON 对象，不要 Markdown 代码块，不要额外文字。结构如下：
{
  "dimensions": {
    "classification": {"verdict": "correct|partially_correct|incorrect|uncertain", "basis": "判断依据", "evidence": ["原文逐字片段"], "confidence": "high|medium|low", "needs_human_review": true},
    "nature": {"verdict": "...", ...},
    "subtype": {"verdict": "...", ...},
    "segmentation": {"verdict": "correct|over_split|under_split|missed_problem|uncertain", ...},
    "evidence": {"verdict": "strong|weak|insufficient|uncertain", ...},
    "root_cause": {"verdict": "correct|partially_correct|incorrect|uncertain", ...},
    "completeness": {"verdict": "sufficient|partially_sufficient|insufficient|uncertain", ...},
    "overall": {"verdict": "pass|pass_with_issues|fail|needs_review", ...}
  },
  "is_badcase": false,
  "needs_human_review": false,
  "summary": "一句话总评"
}

要求：
- 八个维度必须全部给出，不能省略。
- 每个维度的 basis 必须具体，引用检查结论而不是空话。
- evidence 数组最多 5 条，必须是原文逐字子串；没有合适引用时给空数组。
- needs_human_review 在证据不足、分类边界模糊或你只能猜测时设为 true。
- is_badcase 仅在存在明确质量缺陷（错误分类、遗漏独立问题、无效证据、把推测当事实）时设为 true。
"""


def build_judge_prompt(
    *,
    issue_number: int | None,
    title: str,
    body: str | None,
    labels: list[str] | None,
    analysis: dict[str, Any],
) -> str:
    """Render the user message with the original issue and the analysis under review."""

    payload = {
        "issue_number": issue_number,
        "title": title,
        "body": body or "",
        "labels": labels or [],
        "analysis": analysis,
    }
    return (
        "请评审下面这份 AI 分析。原始反馈在前，被评审的分析在后。\n\n"
        "=== 原始反馈 ===\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n"
        "=== 待评审分析结束 ===\n\n"
        "请按系统提示输出八个维度的 JSON 评估。"
    )


class JudgeOutputError(ValueError):
    """Raised when judge output cannot be parsed or validated."""

    def __init__(self, message: str, raw: str | None = None) -> None:
        super().__init__(message)
        self.raw = raw


def parse_judge_output(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1] if text.count("```") >= 2 else text
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise JudgeOutputError("评测模型未返回 JSON 对象", raw)
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise JudgeOutputError(f"评测模型 JSON 解析失败：{exc.msg}", raw) from exc
    if not isinstance(data, dict):
        raise JudgeOutputError("评测模型返回的不是对象", raw)

    dimensions = data.get("dimensions")
    if not isinstance(dimensions, dict):
        raise JudgeOutputError("缺少 dimensions 字段", raw)

    normalised: dict[str, dict[str, Any]] = {}
    for key in DIMENSIONS:
        item = dimensions.get(key)
        if not isinstance(item, dict):
            raise JudgeOutputError(f"缺少维度 {key}", raw)
        verdict = str(item.get("verdict", "")).strip().lower()
        if verdict not in VERDICTS[key]:
            raise JudgeOutputError(f"维度 {key} 的 verdict 非法：{verdict}", raw)
        confidence = str(item.get("confidence", "medium")).strip().lower()
        if confidence not in CONFIDENCE:
            confidence = "medium"
        evidence = item.get("evidence") or []
        if isinstance(evidence, str):
            evidence = [evidence]
        evidence = [str(q).strip() for q in evidence if str(q).strip()][:5]
        normalised[key] = {
            "verdict": verdict,
            "basis": str(item.get("basis") or "").strip()[:2000],
            "evidence": evidence,
            "confidence": confidence,
            "needs_human_review": bool(item.get("needs_human_review", False)),
        }

    return {
        "dimensions": normalised,
        "is_badcase": bool(data.get("is_badcase", False)),
        "needs_human_review": bool(data.get("needs_human_review", False)),
        "summary": str(data.get("summary") or "").strip()[:1000],
    }
