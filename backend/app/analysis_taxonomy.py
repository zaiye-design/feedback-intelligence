"""Stage 3.7 taxonomy: product feedback type, task nature and subtype dictionary.

Two orthogonal dimensions:

* ``feedback_type`` — what kind of product problem it is (Bug, 功能需求, ...).
* ``feedback_nature`` — what kind of issue this record is (product feedback,
  repository maintenance, documentation, internal audit, ...).  An internal
  audit task must not be forced into the product-type dimension.

``feedback_subtype`` is a controlled vocabulary.  The database stores the
canonical key (stable ASCII), while the UI/API expose a Chinese label.
"""

from __future__ import annotations

import re

FEEDBACK_TYPES = [
    "Bug",
    "功能需求",
    "性能问题",
    "交互体验",
    "兼容性问题",
    "Agent / MCP 工具调用",
    "其他",
    "无法判断",
]

# Model may answer with these English synonyms; normalise to the Chinese label.
_TYPE_ALIASES = {
    "bug": "Bug",
    "defect": "Bug",
    "feature": "功能需求",
    "feature request": "功能需求",
    "enhancement": "功能需求",
    "performance": "性能问题",
    "performance issue": "性能问题",
    "ux": "交互体验",
    "ui": "交互体验",
    "ui/ux": "交互体验",
    "compatibility": "兼容性问题",
    "agent": "Agent / MCP 工具调用",
    "agent / mcp": "Agent / MCP 工具调用",
    "mcp": "Agent / MCP 工具调用",
    "other": "其他",
    "unknown": "无法判断",
    "insufficient": "无法判断",
}

NATURE_PRODUCT = "product_feedback"
FEEDBACK_NATURES = [
    NATURE_PRODUCT,
    "repository_maintenance",
    "documentation",
    "internal_audit",
    "support_question",
    "unknown",
]

_NATURE_ALIASES = {
    "product_feedback": NATURE_PRODUCT,
    "product": NATURE_PRODUCT,
    "产品反馈": NATURE_PRODUCT,
    "用户反馈": NATURE_PRODUCT,
    "repository_maintenance": "repository_maintenance",
    "repo_maintenance": "repository_maintenance",
    "maintenance": "repository_maintenance",
    "仓库维护": "repository_maintenance",
    "代码维护": "repository_maintenance",
    "documentation": "documentation",
    "docs": "documentation",
    "文档任务": "documentation",
    "文档": "documentation",
    "internal_audit": "internal_audit",
    "audit": "internal_audit",
    "内部审计": "internal_audit",
    "内部跟进": "internal_audit",
    "internal task": "internal_audit",
    "support_question": "support_question",
    "question": "support_question",
    "咨询": "support_question",
    "提问": "support_question",
    "unknown": "unknown",
    "无法判断": "unknown",
}

# canonical key -> Chinese display label
SUBTYPE_LABELS: dict[str, str] = {
    "crash": "崩溃 / 闪退",
    "data_loss": "数据丢失 / 损坏",
    "connection_failure": "连接 / 网络失败",
    "provider_config": "模型服务商配置",
    "agent_tool_call": "Agent / 工具调用",
    "agent_memory": "Agent 记忆检索",
    "agent_workspace_root": "Agent 工作区根目录",
    "performance_degradation": "性能下降 / 卡顿",
    "resource_exhaustion": "资源占用异常",
    "ui_ux": "界面 / 交互",
    "export_import": "导出 / 导入",
    "compatibility": "兼容性",
    "configuration": "配置 / 设置",
    "documentation_task": "文档任务",
    "internal_audit_task": "内部审计任务",
    "repository_maintenance": "仓库维护任务",
    "insufficient_info": "信息不足",
    "other": "其他",
}

_SUBTYPE_ALIASES: dict[str, str] = {}
for _key, _label in SUBTYPE_LABELS.items():
    _SUBTYPE_ALIASES[_key] = _key
    _SUBTYPE_ALIASES[_label] = _key

_SUBTYPE_ALIASES.update(
    {
        "workspace_root_validation": "agent_workspace_root",
        "workspace_root": "agent_workspace_root",
        "root_validation": "agent_workspace_root",
        "flash crash": "crash",
        "闪退": "crash",
        "连接失败": "connection_failure",
        "网络失败": "connection_failure",
        "network": "connection_failure",
        "ollama 连接": "connection_failure",
        "s3 兼容存储": "compatibility",
        "memory": "agent_memory",
        "tool_call": "agent_tool_call",
        "tool call": "agent_tool_call",
        "performance": "performance_degradation",
        "卡顿": "performance_degradation",
        "slow": "performance_degradation",
        "界面": "ui_ux",
        "交互": "ui_ux",
        "导出": "export_import",
        "导入": "export_import",
        "配置": "configuration",
        "设置": "configuration",
        "文档": "documentation_task",
        "审计": "internal_audit_task",
    }
)

# Keyword heuristics are only the second pass, after exact alias matching, and
# are deliberately narrow so that the model cannot invent new keys.
_SUBTYPE_RULES: list[tuple[str, str]] = [
    # Task-nature keywords first: an internal audit titled "Markdown ..." is
    # still an audit task, not an export/import product issue.
    (r"审计|audit|内部跟进", "internal_audit_task"),
    (r"文档任务|documentation|docs update|更新文档", "documentation_task"),
    (r"仓库维护|maintenance|重构|refactor|依赖升级", "repository_maintenance"),
    (r"workspace|工作区|根目录|filesystem root", "agent_workspace_root"),
    (r"econn|连接失败|连接不上|网络错误|network|timeout|超时", "connection_failure"),
    (r"memory|记忆|检索", "agent_memory"),
    (r"tool|工具调用|mcp", "agent_tool_call"),
    (r"crash|崩溃|闪退", "crash"),
    (r"数据丢失|数据损坏|data loss", "data_loss"),
    (r"导出|export|markdown", "export_import"),
    (r"性能|卡顿|slow|冻结|freeze", "performance_degradation"),
    (r"内存|memory|ram|cpu", "resource_exhaustion"),
    (r"界面|交互|布局|ui|ux|webview", "ui_ux"),
    (r"兼容|compatib|s3", "compatibility"),
    (r"provider|供应商|api key|模型配置", "provider_config"),
    (r"设置|配置|config", "configuration"),
]


def normalize_type(raw: str | None) -> str:
    value = (raw or "").strip()
    if not value:
        return "无法判断"
    lowered = value.lower()
    if value in FEEDBACK_TYPES:
        return value
    if lowered in _TYPE_ALIASES:
        return _TYPE_ALIASES[lowered]
    return "其他"


def normalize_nature(raw: str | None) -> str:
    value = (raw or "").strip()
    if not value:
        return "unknown"
    if value in FEEDBACK_NATURES:
        return value
    lowered = value.lower()
    if lowered in _NATURE_ALIASES:
        return _NATURE_ALIASES[lowered]
    # Natural-language hints from the model.
    if re.search(r"审计|audit|内部跟进|internal track", value, re.I):
        return "internal_audit"
    if re.search(r"文档|documentation", value, re.I):
        return "documentation"
    if re.search(r"仓库|维护|maintenance|refactor|重构", value, re.I):
        return "repository_maintenance"
    if re.search(r"产品|用户|product|feedback", value, re.I):
        return NATURE_PRODUCT
    return "unknown"


def guess_nature_from_text(text: str) -> str:
    """Keyword heuristic used by Mock/eval tooling only — not a model verdict."""
    lowered = (text or "").lower()
    if any(k in lowered for k in ("审计", "audit", "内部跟进", "internal track")):
        return "internal_audit"
    if any(k in lowered for k in ("文档任务", "documentation", "docs update", "更新文档")):
        return "documentation"
    if any(k in lowered for k in ("仓库维护", "依赖升级", "重构", "maintenance", "refactor")):
        return "repository_maintenance"
    if any(k in lowered for k in ("?", "？")) and not any(
        k in lowered for k in ("bug", "错误", "失败", "崩溃")
    ):
        return "support_question"
    return NATURE_PRODUCT


def normalize_subtype(raw: str | None) -> str:
    """Map a free-form subtype to the canonical vocabulary.

    Unknown values become ``other`` instead of being stored verbatim, so the
    UI never shows an English slug invented by the model.
    """
    value = (raw or "").strip()
    if not value:
        return "other"
    if value in _SUBTYPE_ALIASES:
        return _SUBTYPE_ALIASES[value]
    lowered = value.lower()
    if lowered in _SUBTYPE_ALIASES:
        return _SUBTYPE_ALIASES[lowered]
    for pattern, key in _SUBTYPE_RULES:
        if re.search(pattern, value, re.I):
            return key
    return "other"


def subtype_label(key: str | None) -> str:
    # Legacy rows may hold a free-form/English value; normalise for display.
    return SUBTYPE_LABELS.get(normalize_subtype(key), "其他")


def is_canonical_subtype(value: str | None) -> bool:
    return (value or "") in SUBTYPE_LABELS


def nature_label(key: str | None) -> str:
    labels = {
        "product_feedback": "产品反馈",
        "repository_maintenance": "仓库维护",
        "documentation": "文档任务",
        "internal_audit": "内部审计",
        "support_question": "使用咨询",
        "unknown": "未判断",
    }
    return labels.get((key or "").strip(), "未判断")


# ---------------------------------------------------------------------------
# Stage 3.11-B: explicit legacy subtype map.
#
# Legacy analyses (stage2-v1) stored free-form Chinese descriptions or ad-hoc
# English slugs.  Only mappings whose meaning is unambiguous are treated as
# automatic; ambiguous ones stay ``ambiguous`` and must go to manual review.
# Historical rows are never rewritten.
# ---------------------------------------------------------------------------

LEGACY_SUBTYPE_MAP: dict[str, dict[str, str]] = {
    "默认值 / 偏好设置": {
        "canonical": "configuration",
        "confidence": "alias",
        "note": "默认值与偏好设置属于配置类。",
    },
    "UI / 内联重命名编辑器": {
        "canonical": "ui_ux",
        "confidence": "alias",
        "note": "内联重命名编辑器是界面交互问题。",
    },
    "Windows 提交内存耗尽导致系统冻结": {
        "canonical": "resource_exhaustion",
        "confidence": "alias",
        "note": "提交内存耗尽属于资源占用异常。",
    },
    "workspace_root_validation": {
        "canonical": "agent_workspace_root",
        "confidence": "alias",
        "note": "现有别名，Agent 工作区根目录校验。",
    },
    "S3 兼容存储备份失败": {
        "canonical": "compatibility",
        "confidence": "ambiguous",
        "note": "既可能是 S3 兼容性，也可能是存储/备份故障，语义不唯一。",
    },
    "模型在普通对话中不可用（智能体对话可用）": {
        "canonical": "provider_config",
        "confidence": "ambiguous",
        "note": "可能是模型配置，也可能是对话链路差异，无法仅凭描述确定。",
    },
    "Agent 流式响应中断后的错误恢复": {
        "canonical": "agent_tool_call",
        "confidence": "ambiguous",
        "note": "属于 Agent 链路问题，但 streaming 恢复无对应 canonical key。",
    },
    "Agent 记忆检索间歇性失败": {
        "canonical": "agent_memory",
        "confidence": "alias",
        "note": "记忆检索语义明确。",
    },
    "导出范围选择": {
        "canonical": "export_import",
        "confidence": "alias",
        "note": "导出范围属于导出/导入能力。",
    },
    "mini-app 从 Launchpad 打开时 WebView 嵌入/挂载失败": {
        "canonical": "ui_ux",
        "confidence": "alias",
        "note": "WebView 嵌入/挂载属于界面交互层。",
    },
    "Agent 右侧栏用户输入预览": {
        "canonical": "ui_ux",
        "confidence": "alias",
        "note": "右侧栏预览是界面交互问题。",
    },
    "Markdown 兼容性与跨界面呈现审计（内部跟进任务）": {
        "canonical": "internal_audit_task",
        "confidence": "alias",
        "note": "标题即内部审计任务，语义明确。",
    },
    "Markdown 兼容性与跨界面呈现审计": {
        "canonical": "internal_audit_task",
        "confidence": "alias",
        "note": "内部审计任务，审计语义明确。",
    },
}


def resolve_subtype(raw: str | None, *, prompt_version: str | None = None) -> dict[str, str]:
    """Resolve a subtype value without rewriting the stored analysis.

    Returns ``canonical``/``label``/``confidence``/``note`` where confidence is
    one of ``exact`` (already canonical), ``alias`` (safe legacy mapping),
    ``ambiguous`` (candidate only) or ``unknown``.
    """

    value = (raw or "").strip()
    if not value:
        return {
            "original": value,
            "canonical": "other",
            "label": SUBTYPE_LABELS["other"],
            "confidence": "unknown",
            "note": "子类型为空。",
        }
    if value in SUBTYPE_LABELS:
        return {
            "original": value,
            "canonical": value,
            "label": SUBTYPE_LABELS[value],
            "confidence": "exact",
            "note": "已是 canonical key。",
        }
    legacy = LEGACY_SUBTYPE_MAP.get(value)
    if legacy:
        canonical = legacy["canonical"]
        return {
            "original": value,
            "canonical": canonical,
            "label": SUBTYPE_LABELS.get(canonical, "其他"),
            "confidence": legacy["confidence"],
            "note": legacy["note"],
        }
    return {
        "original": value,
        "canonical": "other",
        "label": SUBTYPE_LABELS["other"],
        "confidence": "unknown",
        "note": "未登记的历史子类型，不做自动映射。",
    }
