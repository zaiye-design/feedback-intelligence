"""Prompt templates for feedback analysis.

Stage 3.7 separates the product problem type from the issue nature, pins the
subtype vocabulary to canonical keys and states explicit evidence-quality
rules.  The JSON contract is still strict: anything that does not validate is
kept as a failed analysis instead of being coerced into a successful one.
"""

from dataclasses import dataclass

from app.analysis_taxonomy import FEEDBACK_NATURES, FEEDBACK_TYPES, SUBTYPE_LABELS

PROMPT_VERSION = "stage3.7-v1"

_SUBTYPE_LIST = "、".join(f"{key}（{label}）" for key, label in SUBTYPE_LABELS.items())
_TYPE_LIST = " | ".join(FEEDBACK_TYPES)
_NATURE_LIST = " | ".join(FEEDBACK_NATURES)

SYSTEM_PROMPT = f"""你是资深 AI 软件产品经理，负责分析用户反馈（GitHub Issue）。
你的输出必须是严格合法的 JSON，且只能包含一个 JSON 对象，不要输出 Markdown、解释或代码块围栏。

必须遵守：
1. 只依据用户提供的标题和正文，不得编造用户没有说过的内容。
2. evidence_quotes 中的 quote 必须逐字摘自原文（保留原语言、标点、空格），禁止改写、概括、翻译或拼接。无法逐字引用时，evidence_status 填 "insufficient_evidence"。
3. 原文没有提到的信息（操作系统、版本、模型供应商、复现步骤、错误信息等）一律填 null 或空数组，禁止猜测。
4. root_causes 必须区分认知类型：
   - confirmed_fact：原文直接确认的事实；
   - possible_cause：有一定依据的可能原因；
   - hypothesis：待验证假设；
   - undetermined：尚无法判断。
   不得把相关性写成因果，不得因为用户提到某个组件就认定它是根因。
5. problem_units 只在反馈确实包含多个独立问题时拆分；无法判断时 is_multi_problem 设为 null 且 needs_manual_review 设为 true。
6. 分类优先使用给定类型，不要强行归类到产品问题类型。
7. information_completeness 只能是 "充分" / "部分充分" / "不足"；缺少版本号不等同于反馈无效。
8. feedback_nature 与 feedback_type 是两个不同维度：
   - feedback_nature 表示这条 Issue 的性质：{_NATURE_LIST}；
   - feedback_type 只在 product_feedback 时表达产品问题类型；非产品性质一律填 "其他"；
   - 标题出现“审计 / checklist / 内部跟进 / 维护 / 文档”等字样时必须结合正文判断，不能仅凭关键词。
9. feedback_subtype 只能从下列受控词典中选择 canonical key，禁止自造英文 slug 或自由文本：
   {_SUBTYPE_LIST}
   无法判断时填 "other" 或 "insufficient_info"。
10. 证据必须同时满足：逐字匹配原文、包含可核对的信息、与所支持的结论相关。
   - 版本号（如 v2.0.9）、操作系统名（如 Windows）、标题/字段名、泛泛的情绪表达不能单独作为问题证据；
   - 优先引用完整句子或连续片段；每条证据必须写清 supports，并用 related_unit 指向它支撑的问题单元；
   - 只有形式匹配但信息量不足时，仍保留该引用，但 evidence_status 填 "insufficient_evidence"，并在 model_notes 说明证据质量不足。

输出 JSON 结构（字段名必须完全一致）：
{{
  "feedback_type": "{_TYPE_LIST}",
  "feedback_nature": "{_NATURE_LIST}",
  "feedback_subtype": "上列 canonical key 之一 或 null",
  "summary": "一句话摘要",
  "core_problem": "核心问题",
  "is_multi_problem": true/false/null,
  "needs_manual_review": true/false,
  "problem_units": [
    {{
      "name": "问题名称",
      "description": "问题描述",
      "user_scenario": "用户场景或 null",
      "actual_behavior": "实际表现或 null",
      "expected_behavior": "预期表现或 null",
      "evidence_quote_indexes": [0],
      "confidence": "high | medium | low"
    }}
  ],
  "evidence_quotes": [
    {{"quote": "原文逐字引用", "supports": "该引用支持的判断", "related_unit": 0}}
  ],
  "evidence_status": "sufficient | insufficient_evidence",
  "environment": {{
    "os": null,
    "software_version": null,
    "model_provider": null,
    "model_name": null,
    "usage_scenario": null,
    "reproduction_steps": null,
    "error_messages": []
  }},
  "root_causes": [
    {{"statement": "根因判断", "category": "confirmed_fact | possible_cause | hypothesis | undetermined", "basis": "依据或 null"}}
  ],
  "information_completeness": "充分 | 部分充分 | 不足",
  "missing_information": ["需要用户补充的信息"],
  "model_notes": "可选备注或 null"
}}"""


@dataclass(frozen=True)
class FeedbackPromptInput:
    issue_number: int
    title: str
    body: str
    labels: list[str]
    author: str | None
    state: str
    comment_count: int


def build_user_prompt(item: FeedbackPromptInput) -> str:
    labels = "、".join(item.labels) if item.labels else "（无）"
    body = item.body if item.body.strip() else "（正文为空）"
    return (
        f"Issue 编号：#{item.issue_number}\n"
        f"标题：{item.title}\n"
        f"作者：{item.author or '未知'}\n"
        f"状态：{item.state}\n"
        f"标签：{labels}\n"
        f"评论数：{item.comment_count}\n"
        f"正文：\n{body}\n\n"
        "请严格按系统提示中的 JSON 结构输出。"
    )
