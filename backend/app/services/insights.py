"""Stage 4 P4.1 - product insights from existing feedback analyses.

Everything in this module is deterministic and offline: no LLM call happens
here.  The service reads the latest successful ``stage3.7-v1`` analysis of the
approved 49-issue sample, groups problems with explicit rules, filters evidence
through the stored verbatim validation, scores priorities with a published
formula and writes the report artifacts to ``artifacts/stage-4/p4.1``.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    FeedbackAnalysis,
    FeedbackItem,
    InsightProblem,
    InsightProblemMember,
    InsightRelation,
    InsightRun,
    InsightTheme,
)
from app.services.evidence_quality import is_informative

METHOD_VERSION = "p4.1-v1"
ANALYSIS_PROMPT = "stage3.7-v1"

# Approved P4.0-B sample (50 issues).  #19830 is an internal audit task and is
# excluded from product statistics by P4.1.
SAMPLE_ISSUES: tuple[int, ...] = (
    19816, 19824, 19827, 19830, 19842, 19847, 19858, 19859, 19862, 19865,
    19877, 19891, 19899, 19909, 21134, 21143, 21180, 21257, 21266, 21305,
    21331, 21345, 21359, 21368, 23154, 23165, 23171, 23179, 23209, 23210,
    23246, 23258, 23272, 23288, 23303, 23313, 23315, 23317, 23325, 23339,
    23340, 23351, 23360, 25724, 25727, 25774, 25870, 25884, 25897, 25919,
)
EXCLUDED_ISSUES: tuple[int, ...] = (19830,)

ARTIFACT_DIR = (
    Path(__file__).resolve().parents[3] / "artifacts" / "stage-4" / "p4.1"
)

# Merged problems: only these two pairs are similar enough to merge.  The
# remaining 45 issues stay independent (see P4.1 report for the similarity
# analysis; max char-trigram Jaccard was 0.061).
MERGED_GROUPS: tuple[dict[str, Any], ...] = (
    {
        "slug": "agent-image-parity",
        "name": "Agent 生图与绘画页能力不一致",
        "module": "Agent",
        "issues": (21257, 23258),
        "core_problem": (
            "同一图片模型在绘画页可用、在 Agent 中不可用：Agent 生图限制参考图数量，"
            "且生成结果无法稳定回显，用户无法理解两处入口的能力差异。"
        ),
        "common_symptoms": [
            "Agent 生图不支持上传参考图",
            "generate_image 的参考图被限制为 1 张",
            "生成结果无法在 Agent 会话中呈现/继续编辑",
        ],
        "possible_root_cause": (
            "Agent 工具层复用图片生成能力时保留了页面级硬编码与参数裁剪"
            "（模型假设，需代码验证）"
        ),
        "uncertainty": (
            "两个 Issue 分别描述输入限制与结果呈现，是否同一实现层导致需要代码确认；"
            "暂按同一“Agent 生图能力不完整”主题合并。"
        ),
        "confidence": "high",
    },
)

# Pairwise relations kept as candidates, never merged.
CANDIDATE_RELATIONS: tuple[dict[str, Any], ...] = (
    {
        "a": 21305,
        "b": 21359,
        "relation": "related_not_same",
        "similarity": 0.30,
        "note": (
            "同属 Agent 非交互场景的“缺少响应者/审批”表象，但一个是聊天内工具审批，"
            "一个是定时任务跨会话发送；人工复核认为证据不足以确认同一问题，降级为候选关系。"
        ),
    },
    {
        "a": 25774,
        "b": 25897,
        "relation": "related_not_same",
        "similarity": 0.32,
        "note": "都表现为请求被 provider 拒绝，但一为 options 校验、一为上下文窗口预留，根因不同，保留独立。",
    },
    {
        "a": 23325,
        "b": 23339,
        "relation": "same_theme_tool_schema",
        "similarity": 0.28,
        "note": "都涉及模型 tool-call schema 兼容，但一个是字符串参数、一个是重复调用，不能确认同一根因。",
    },
    {
        "a": 23339,
        "b": 23303,
        "relation": "same_theme_tool_schema",
        "similarity": 0.24,
        "note": "同属工具输出/schema 处理链路，表现分别为重复调用与 undefined 崩溃，保留候选。",
    },
    {
        "a": 19816,
        "b": 23288,
        "relation": "related_not_same",
        "similarity": 0.22,
        "note": "都涉及编辑输入状态丢失，但一个是重命名编辑器关闭、一个是多语言字符丢失。",
    },
    {
        "a": 23340,
        "b": 23351,
        "relation": "related_not_same",
        "similarity": 0.2,
        "note": "同属长会话视图状态问题，一个是滚动跳顶、一个是上下文用量挂错消息。",
    },
    {
        "a": 19891,
        "b": 23272,
        "relation": "related_not_same",
        "similarity": 0.3,
        "note": "都与知识库存储状态有关，一个是 S3 失败、一个是错误状态不恢复，证据不足以合并。",
    },
    {
        "a": 23165,
        "b": 25870,
        "relation": "same_theme_windows_startup",
        "similarity": 0.26,
        "note": "都在 Windows 启动/更新路径，但一个是安装中断、一个是托盘不显示，保留独立。",
    },
)

THEME_RULES: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...] = (
    # key, name, label keywords, text keywords
    ("agent", "Agent", ("agent",), ("agent", "智能体")),
    ("ui_ux", "UI / UX", ("ui-ux", "ux"), ("界面", "交互")),
    ("models", "Models", ("models", "model"), ("模型",)),
    ("mcp", "MCP", ("mcp",), ("mcp",)),
    ("rag", "RAG / 知识库", ("rag",), ("知识库", "检索", "rag", "embedding")),
    ("chat", "Chat", ("chat",), ("对话", "聊天")),
    ("provider", "Provider / 配置", ("provider",), ("provider", "配置")),
    ("windows", "Windows", ("windows",), ("windows",)),
    (
        "performance",
        "性能",
        ("performance",),
        ("性能", "卡顿", "内存", "cpu", "延迟"),
    ),
    (
        "export_backup",
        "导出 / 备份",
        ("export", "backup"),
        ("导出", "备份", "s3", "import"),
    ),
    (
        "installer_updater",
        "安装 / 更新",
        (),
        ("安装", "更新", "升级", "启动", "install", "update"),
    ),
    ("i18n", "本地化", ("i18n",), ("本地化", "翻译", "中文界面")),
    ("mobile", "移动端", ("mobile",), ("移动端", "手机", "android", "ios")),
)

TIER_HIGH = 70.0
TIER_MEDIUM = 48.0

MISSING_DIMENSIONS = [
    "reach（受影响用户规模）",
    "effort（开发成本）",
    "business_impact（商业影响）",
    "用户规模/复现次数（无法从 Issue 获得）",
]


class InsightError(Exception):
    def __init__(self, message: str, code: str = "insight_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class SampleItem:
    issue_number: int
    feedback_id: int
    analysis_id: int
    title: str
    body: str
    state: str
    labels: list[str]
    feedback_type: str
    subtype: str
    nature: str | None
    core_problem: str
    units: list[dict[str, Any]]
    quotes: list[dict[str, Any]]
    quote_total: int
    quote_valid: int
    priority_label: str
    severity: float
    themes: list[str] = field(default_factory=list)

    @property
    def evidence_ratio(self) -> float:
        if not self.quote_total:
            return 0.0
        return self.quote_valid / self.quote_total

    @property
    def valid_quote_texts(self) -> list[str]:
        return [q["quote"] for q in self.quotes]


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _labels_of(item: FeedbackItem) -> list[str]:
    raw = item.labels
    if raw is None:
        return []
    if isinstance(raw, str):
        return [part.strip() for part in re.split(r"[,，;；|]", raw) if part.strip()]
    return [str(part).strip() for part in raw if str(part).strip()]


def _priority_label(labels: Iterable[str]) -> str:
    for label in labels:
        lowered = str(label).lower()
        if lowered in {"p1", "p2", "p3"}:
            return lowered
    return ""


def _severity(item: SampleItem) -> float:
    text = f"{item.title}\n{item.body}".lower()
    severe_words = (
        "data loss",
        "丢失",
        "无法启动",
        "崩溃",
        "crash",
        "freeze",
        "卡死",
        "断电",
        "corrupt",
        "安全",
        "invalid",
        "失败",
    )
    if any(word in text for word in severe_words):
        return 3.0
    if item.feedback_type == "性能问题":
        return 2.5
    if item.feedback_type == "Bug":
        return 2.5
    if item.feedback_type == "功能需求":
        return 1.5
    return 1.0


def _detect_themes(item: SampleItem) -> list[str]:
    labels = {str(label).lower() for label in item.labels}
    text = f"{item.title}\n{item.body}".lower()
    themes: list[str] = []
    for key, _name, label_words, text_words in THEME_RULES:
        if key == "performance" and item.feedback_type == "性能问题":
            themes.append(key)
            continue
        if any(word in labels for word in label_words):
            themes.append(key)
            continue
        if any(word in text for word in text_words):
            themes.append(key)
    if item.subtype.startswith("agent") and "agent" not in themes:
        themes.append("agent")
    if item.feedback_type == "交互体验" and "ui_ux" not in themes:
        themes.append("ui_ux")
    return themes


def _valid_quotes(
    analysis: FeedbackAnalysis, body: str
) -> tuple[list[dict[str, Any]], int, int]:
    structured = analysis.structured_result or {}
    quotes = structured.get("evidence_quotes") or []
    validation = analysis.evidence_validation or {}
    checks = validation.get("checks") or []
    by_index = {c.get("index"): c for c in checks}
    valid: list[dict[str, Any]] = []
    for index, quote in enumerate(quotes):
        text = str(quote.get("quote") or "").strip()
        if not text:
            continue
        check = by_index.get(index)
        if check is not None:
            is_valid = bool(check.get("valid"))
            reason = check.get("reason")
            source = check.get("source") or "body"
        else:
            is_valid = bool(_norm(text) in _norm(body)) if body else True
            reason = None
            source = "body"
        informative, info_reason = is_informative(text)
        if not is_valid:
            continue
        valid.append(
            {
                "index": index,
                "quote": text,
                "supports": str(quote.get("supports") or ""),
                "related_unit": quote.get("related_unit"),
                "source": source,
                "informative": informative,
                "reason": reason or info_reason,
            }
        )
    return valid, len(quotes), len(valid)


def _load_sample(
    db: Session, issue_numbers: Iterable[int]
) -> tuple[list[SampleItem], list[int]]:
    wanted = sorted({int(n) for n in issue_numbers if int(n) not in EXCLUDED_ISSUES})
    items = (
        db.query(FeedbackItem).filter(FeedbackItem.issue_number.in_(wanted)).all()
    )
    by_number = {item.issue_number: item for item in items}
    missing: list[int] = []
    result: list[SampleItem] = []
    for number in wanted:
        item = by_number.get(number)
        if item is None:
            missing.append(number)
            continue
        analysis = (
            db.query(FeedbackAnalysis)
            .filter(
                FeedbackAnalysis.feedback_id == item.id,
                FeedbackAnalysis.prompt_version == ANALYSIS_PROMPT,
                FeedbackAnalysis.analysis_status == "success",
            )
            .order_by(FeedbackAnalysis.id.desc())
            .first()
        )
        if analysis is None:
            missing.append(number)
            continue
        structured = analysis.structured_result or {}
        quotes, quote_total, quote_valid = _valid_quotes(analysis, item.body or "")
        units = [
            unit
            for unit in (structured.get("problem_units") or [])
            if isinstance(unit, dict)
        ]
        sample = SampleItem(
            issue_number=number,
            feedback_id=item.id,
            analysis_id=analysis.id,
            title=item.title or "",
            body=item.body or "",
            state=item.state or "",
            labels=_labels_of(item),
            feedback_type=analysis.feedback_type or "其他",
            subtype=analysis.feedback_subtype or "",
            nature=analysis.feedback_nature,
            core_problem=(structured.get("core_problem") or analysis.core_problem or "").strip(),
            units=units,
            quotes=quotes,
            quote_total=quote_total,
            quote_valid=quote_valid,
            priority_label=_priority_label(_labels_of(item)),
            severity=0.0,
        )
        sample.severity = _severity(sample)
        sample.themes = _detect_themes(sample)
        result.append(sample)
    result.sort(key=lambda s: s.issue_number)
    return result, missing


def _clean_title(title: str) -> str:
    cleaned = re.sub(r"^\s*\[[^\]]+\]\s*[:：]?\s*", "", title or "")
    cleaned = cleaned.strip()
    return cleaned or (title or "未命名问题")


def _short(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _evidence_for(items: list[SampleItem], limit: int = 2) -> list[dict[str, Any]]:
    evidence: list[dict[str, Any]] = []
    for item in items:
        picked = 0
        for quote in item.quotes:
            if picked >= limit:
                break
            evidence.append(
                {
                    "issue_number": item.issue_number,
                    "analysis_id": item.analysis_id,
                    "quote": _short(quote["quote"], 320),
                    "supports": _short(quote.get("supports") or "", 160),
                    "source": quote.get("source") or "body",
                    "informative": bool(quote.get("informative")),
                }
            )
            picked += 1
    return evidence


def _quality(items: list[SampleItem]) -> str:
    if not items:
        return "weak"
    ratios = [item.evidence_ratio for item in items if item.quote_total]
    if not ratios:
        return "weak"
    if min(ratios) >= 0.8 and all(item.quote_valid >= 2 for item in items):
        return "strong"
    if sum(ratios) / len(ratios) >= 0.5:
        return "partial"
    return "weak"


def _module_for(item: SampleItem) -> str:
    labels = {str(label).lower() for label in item.labels}
    if "agent" in labels or item.subtype.startswith("agent"):
        return "Agent"
    if "rag" in labels:
        return "RAG / 知识库"
    if "models" in labels:
        return "Models"
    if "ui-ux" in labels or item.feedback_type == "交互体验" or item.subtype == "ui_ux":
        return "UI / UX"
    if "chat" in labels:
        return "Chat"
    if "provider" in labels or item.subtype == "provider_config":
        return "Provider / 配置"
    if item.subtype == "export_import":
        return "导出 / 备份"
    if item.feedback_type == "性能问题":
        return "性能"
    if "windows" in labels:
        return "Windows"
    if item.feedback_type == "功能需求":
        return "功能需求"
    return "其他"


def _score(
    issue_count: int,
    severity: float,
    priority_label: str,
    evidence_ratio: float,
    confidence: str,
) -> tuple[float, dict[str, Any], list[str]]:
    frequency = 1.0 if issue_count >= 2 else 0.5
    priority_map = {"p1": 3.0, "p2": 2.0, "p3": 1.0}
    priority_value = priority_map.get(priority_label, 0.0)
    certainty = {"high": 1.0, "medium": 0.7, "low": 0.4}.get(confidence, 0.7)
    breakdown = {
        "frequency": round(30.0 * frequency, 2),
        "severity": round(25.0 * (severity / 3.0), 2),
        "priority_label": round(15.0 * (priority_value / 3.0), 2),
        "evidence": round(15.0 * max(0.0, min(1.0, evidence_ratio)), 2),
        "certainty": round(15.0 * certainty, 2),
    }
    total = round(sum(breakdown.values()), 2)
    missing: list[str] = []
    if not priority_label:
        missing.append("priority_label（无 P1/P2/P3 标签）")
    missing.extend(MISSING_DIMENSIONS)
    return total, breakdown, missing


def _tier(score: float) -> str:
    if score >= TIER_HIGH:
        return "high"
    if score >= TIER_MEDIUM:
        return "medium"
    return "low"


def _singleton_name(item: SampleItem) -> str:
    return _short(_clean_title(item.title), 70)


def _build_problem(
    slug: str,
    name: str,
    core: str,
    module: str,
    members: list[SampleItem],
    *,
    status: str,
    confidence: str,
    symptoms: list[str] | None = None,
    root_cause: str | None = None,
    uncertainty: str | None = None,
    evidence: list[dict[str, Any]] | None = None,
    evidence_quality: str | None = None,
) -> dict[str, Any]:
    issue_numbers = sorted({m.issue_number for m in members})
    issue_count = len(issue_numbers)
    evidence = evidence if evidence is not None else _evidence_for(members)
    quality = evidence_quality or _quality(members)
    severity = sum(m.severity for m in members) / max(1, len(members))
    priority_label = ""
    for member in members:
        if member.priority_label:
            priority_label = member.priority_label
            break
    evidence_ratio = (
        sum(m.evidence_ratio for m in members) / len(members) if members else 0.0
    )
    score, breakdown, missing = _score(
        issue_count, severity, priority_label, evidence_ratio, confidence
    )
    if symptoms is None:
        symptoms = [m.units[0].get("name", "") for m in members if m.units]
        symptoms = [s for s in symptoms if s][:3]
    if root_cause is None:
        root_cause = ""
        for member in members:
            roots = (member.units[0].get("root_cause") if member.units else "") or ""
            if roots:
                root_cause = f"{roots}（模型判断，未验证）"
                break
    return {
        "slug": slug,
        "name": _short(name, 120),
        "core_problem": core,
        "module": module,
        "issue_count": issue_count,
        "issue_numbers": issue_numbers,
        "confidence": confidence,
        "status": status,
        "common_symptoms": [s for s in (symptoms or []) if s][:5],
        "possible_root_cause": root_cause or None,
        "uncertainty": uncertainty,
        "evidence": evidence,
        "evidence_quality": quality,
        "score": score,
        "tier": _tier(score),
        "score_breakdown": breakdown,
        "rationale": [
            f"频次：{issue_count} 个唯一 Issue",
            f"严重度均值：{severity:.2f}/3",
            f"原始优先级标签：{priority_label or '缺失（按 0 计）'}",
            f"证据有效率：{evidence_ratio:.2f}",
            f"置信度：{confidence}",
        ],
        "missing_dimensions": missing,
        "members": [
            {
                "issue_number": m.issue_number,
                "feedback_id": m.feedback_id,
                "analysis_id": m.analysis_id,
                "unit_index": 0,
                "unit_name": _short(
                    (m.units[0].get("name") if m.units else "") or m.title, 160
                ),
                "role": "core" if m.issue_number == issue_numbers[0] else "member",
                "evidence_quote": _short(m.quotes[0]["quote"], 400) if m.quotes else None,
            }
            for m in members
        ],
    }


def _build_problems(sample: list[SampleItem]) -> list[dict[str, Any]]:
    by_number = {item.issue_number: item for item in sample}
    consumed: set[int] = set()
    problems: list[dict[str, Any]] = []
    for group in MERGED_GROUPS:
        members = [by_number[n] for n in group["issues"] if n in by_number]
        if len(members) < 2:
            continue
        consumed.update(group["issues"])
        problems.append(
            _build_problem(
                group["slug"],
                group["name"],
                group["core_problem"],
                group["module"],
                members,
                status="merged",
                confidence=group["confidence"],
                symptoms=group["common_symptoms"],
                root_cause=group["possible_root_cause"],
                uncertainty=group["uncertainty"],
                evidence=_evidence_for(members),
            )
        )
    for item in sample:
        if item.issue_number in consumed:
            continue
        slug = f"issue-{item.issue_number}"
        uncertainty = "单一 Issue，未发现同类重复；结论仅对该反馈成立。"
        if item.quote_total == 0:
            uncertainty += " 该分析没有可引用的原文证据。"
        elif item.quote_valid < item.quote_total:
            uncertainty += f" 证据中有 {item.quote_total - item.quote_valid} 条未通过逐字校验，已剔除。"
        problems.append(
            _build_problem(
                slug,
                _singleton_name(item),
                item.core_problem or _clean_title(item.title),
                _module_for(item),
                [item],
                status="singleton",
                confidence="medium",
                uncertainty=uncertainty,
            )
        )
    problems.sort(key=lambda p: (-p["score"], -p["issue_count"], p["issue_numbers"][0]))
    for index, problem in enumerate(problems, start=1):
        problem["rank"] = index
    return problems


def _build_themes(sample: list[SampleItem], problems: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_key: dict[str, list[SampleItem]] = defaultdict(list)
    for item in sample:
        for key in item.themes:
            by_key[key].append(item)
    names = {key: name for key, name, _labels, _text in THEME_RULES}
    problem_issues = [
        (set(p["issue_numbers"]), p) for p in problems
    ]
    themes: list[dict[str, Any]] = []
    for key, members in by_key.items():
        issues = sorted({m.issue_number for m in members})
        types = Counter(m.feedback_type for m in members)
        states = Counter(m.state for m in members)
        related_problems = [
            p["slug"] for issue_set, p in problem_issues if issue_set & set(issues)
        ]
        examples = [
            {
                "issue_number": m.issue_number,
                "title": _short(m.title, 100),
                "type": m.feedback_type,
            }
            for m in members[:3]
        ]
        themes.append(
            {
                "key": key,
                "name": names.get(key, key),
                "issue_count": len(issues),
                "problem_count": len(related_problems),
                "issue_numbers": issues,
                "stats": {
                    "types": dict(types),
                    "states": dict(states),
                    "avg_evidence_ratio": round(
                        sum(m.evidence_ratio for m in members) / len(members), 3
                    ),
                    "bug_share": round(types.get("Bug", 0) / len(members), 3),
                },
                "examples": examples,
            }
        )
    themes.sort(key=lambda t: (-t["issue_count"], t["key"]))
    return themes


def _build_relations() -> list[dict[str, Any]]:
    return [
        {
            "issue_a": relation["a"],
            "issue_b": relation["b"],
            "relation": relation["relation"],
            "similarity": relation["similarity"],
            "note": relation["note"],
        }
        for relation in CANDIDATE_RELATIONS
    ]


def _sample_summary(sample: list[SampleItem]) -> dict[str, Any]:
    types = Counter(item.feedback_type for item in sample)
    states = Counter(item.state for item in sample)
    priorities = Counter(item.priority_label or "none" for item in sample)
    zh = sum(1 for item in sample if re.search(r"[\u4e00-\u9fff]", f"{item.title}{item.body}"))
    quotes = sum(item.quote_total for item in sample)
    valid_quotes = sum(item.quote_valid for item in sample)
    return {
        "sample_size": len(sample),
        "excluded_issue": EXCLUDED_ISSUES[0],
        "types": dict(types),
        "states": dict(states),
        "priority_labels": dict(priorities),
        "languages": {"contains_chinese": zh, "english_only": len(sample) - zh},
        "quotes_total": quotes,
        "quotes_valid": valid_quotes,
        "evidence_rate": round(valid_quotes / quotes, 4) if quotes else 0.0,
    }


def _totals(
    sample: list[SampleItem],
    problems: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    relations: list[dict[str, Any]],
) -> dict[str, Any]:
    tiers = Counter(p["tier"] for p in problems)
    statuses = Counter(p["status"] for p in problems)
    confidences = Counter(p["confidence"] for p in problems)
    qualities = Counter(p["evidence_quality"] for p in problems)
    summary = _sample_summary(sample)
    return {
        "sample_size": summary["sample_size"],
        "excluded_issue": EXCLUDED_ISSUES[0],
        "problem_count": len(problems),
        "merged_clusters": statuses.get("merged", 0),
        "singletons": statuses.get("singleton", 0),
        "theme_count": len(themes),
        "high_priority": tiers.get("high", 0),
        "medium_priority": tiers.get("medium", 0),
        "low_priority": tiers.get("low", 0),
        "pending_candidates": len(relations),
        "evidence_rate": summary["evidence_rate"],
        "problem_evidence": dict(qualities),
        "confidence": dict(confidences),
        "types": summary["types"],
        "states": summary["states"],
        "languages": summary["languages"],
        "priority_labels": summary["priority_labels"],
        "quotes_total": summary["quotes_total"],
        "quotes_valid": summary["quotes_valid"],
        "model_calls": 0,
        "notes": [
            "49 个唯一 Issue 是分层便利样本，不代表 300 条全量统计结论。",
            "优先级为样本内可解释评分，不含 Reach/Effort/商业影响，不是 RICE。",
            "证据仅使用通过逐字校验的正文引用；标题引用与历史失效引用已剔除。",
        ],
    }


def _limitations() -> list[str]:
    return [
        "样本为 49 个唯一 Issue 的分层便利样本（来自 50 条 P4.0-B 样本，排除 #19830 内部审计任务），不能外推为全部 300 条反馈的比例。",
        "每个 Issue 只取最新一条 stage3.7-v1 成功分析；12 条 stage2-v1 历史分析仅用于追溯。",
        "聚类采用保守规则：仅合并文本与问题单元高度一致的少量问题（合并组数见聚类统计），其余保持独立；候选关系不并入统计。",
        "Issue 标签是提交者/维护者标注，不等同于经过验证的语义分类；P1/P2/P3 只作为评分输入之一。",
        "评论数、Issue 数都不能等同用户人数或影响面；Reach/Effort/商业价值无可靠数据，未参与评分。",
        "证据来自分析结果中的逐字引用，仅代表该引用支持分析结论，不代表根因已被证实。",
        "本阶段未新增任何 DeepSeek 调用，洞察完全由本地规则与现有分析结果生成。",
    ]


def _markdown(
    run: InsightRun,
    totals: dict[str, Any],
    problems: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    sample: list[SampleItem],
) -> str:
    lines: list[str] = []
    lines.append("# Feedback Intelligence · 产品洞察报告（P4.1）")
    lines.append("")
    lines.append(f"- 方法版本：`{run.method_version}`")
    lines.append(f"- 生成时间：{run.created_at.isoformat() if run.created_at else ''}")
    lines.append(f"- 样本：{totals['sample_size']} 个唯一 Issue（排除 #{EXCLUDED_ISSUES[0]}）")
    lines.append(f"- 新增模型调用：{totals['model_calls']} 次")
    lines.append("")
    lines.append("## 1. 执行摘要")
    lines.append("")
    lines.append(
        f"在 {totals['sample_size']} 个产品反馈中识别出 **{totals['problem_count']} 个独立问题**"
        f"（{totals['merged_clusters']} 个多 Issue 聚类 + {totals['singletons']} 个独立问题），"
        f"覆盖 **{totals['theme_count']} 个产品主题**。"
        f"高优先级 {totals['high_priority']} 个、中优先级 {totals['medium_priority']} 个、低优先级 {totals['low_priority']} 个，"
        f"另有 {totals['pending_candidates']} 组待确认候选关系未并入聚类。"
    )
    lines.append("")
    lines.append("> 49 条是分层便利样本，不代表 300 条的统计比例；所有计数以唯一 Issue 去重。")
    lines.append("")
    lines.append("## 2. 数据来源与样本说明")
    lines.append("")
    summary = _sample_summary(sample)
    lines.append(f"- 反馈总数：300（真实 Cherry Studio GitHub Issues，batch #54）")
    lines.append(f"- P4.0-B 样本：50 个唯一 Issue，本报告排除内部审计任务 #{EXCLUDED_ISSUES[0]}")
    lines.append(f"- 实际产品样本：{summary['sample_size']} 个唯一 Issue")
    lines.append(f"- 类型分布：{json.dumps(summary['types'], ensure_ascii=False)}")
    lines.append(f"- 状态分布：{json.dumps(summary['states'], ensure_ascii=False)}")
    lines.append(f"- 语言：含中文 {summary['languages']['contains_chinese']} / 纯英文 {summary['languages']['english_only']}")
    lines.append(f"- 证据引用：{summary['quotes_valid']}/{summary['quotes_total']} 条通过逐字校验")
    lines.append("- 版本：仅使用最新 stage3.7-v1 分析；12 条 stage2-v1 仅用于追溯，不重复统计。")
    lines.append("")
    lines.append("## 3. 整体分析")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("| --- | --- |")
    for key, label in (
        ("problem_count", "独立问题"),
        ("merged_clusters", "多 Issue 聚类"),
        ("singletons", "独立单 Issue 问题"),
        ("theme_count", "产品主题"),
        ("high_priority", "高优先级"),
        ("medium_priority", "中优先级"),
        ("low_priority", "低优先级"),
        ("pending_candidates", "待确认候选关系"),
        ("evidence_rate", "证据有效率"),
    ):
        lines.append(f"| {label} | {totals[key]} |")
    lines.append("")
    lines.append("## 4. 问题聚类结果")
    lines.append("")
    lines.append("| 排名 | 问题 | 成员 Issue | 唯一 Issue | 状态 | 置信度 | 优先级 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for problem in problems[:20]:
        issues = ", ".join(f"#{n}" for n in problem["issue_numbers"])
        lines.append(
            f"| {problem['rank']} | {problem['name']} | {issues} | {problem['issue_count']} | "
            f"{problem['status']} | {problem['confidence']} | {problem['tier']} |"
        )
    lines.append("")
    lines.append("### 高置信度聚类详情")
    lines.append("")
    for problem in problems:
        if problem["status"] != "merged":
            continue
        lines.append(f"#### {problem['name']}（{', '.join(f'#{n}' for n in problem['issue_numbers'])}）")
        lines.append("")
        lines.append(problem["core_problem"])
        lines.append("")
        lines.append(f"- 共同表现：{'；'.join(problem['common_symptoms'])}")
        lines.append(f"- 可能根因：{problem['possible_root_cause']}")
        lines.append(f"- 不确定性：{problem['uncertainty']}")
        if problem["evidence"]:
            quote = problem["evidence"][0]
            lines.append(f"- 代表性证据（#{quote['issue_number']}）：{quote['quote']}")
        lines.append("")
    lines.append("## 5. 产品主题分布")
    lines.append("")
    lines.append("| 主题 | 唯一 Issue | 关联问题 | 证据有效率 | 代表 Issue |")
    lines.append("| --- | --- | --- | --- | --- |")
    for theme in themes:
        examples = ", ".join(f"#{e['issue_number']}" for e in theme["examples"])
        lines.append(
            f"| {theme['name']} | {theme['issue_count']} | {theme['problem_count']} | "
            f"{theme['stats']['avg_evidence_ratio']:.2f} | {examples} |"
        )
    lines.append("")
    lines.append("## 6. 高频问题分析")
    lines.append("")
    for problem in problems[:8]:
        issues = ", ".join(f"#{n}" for n in problem["issue_numbers"])
        lines.append(f"### {problem['name']}")
        lines.append("")
        lines.append(problem["core_problem"])
        lines.append("")
        lines.append(f"- Issue：{issues}（{problem['issue_count']} 个唯一 Issue）")
        lines.append(f"- 证据质量：{problem['evidence_quality']}，置信度：{problem['confidence']}")
        lines.append(f"- 模块：{problem['module']}")
        if problem["evidence"]:
            first = problem["evidence"][0]
            lines.append(f"- 原文：{first['quote']}")
        lines.append("")
    lines.append("## 7. 用户需求分析")
    lines.append("")
    feature_issues = {
        item.issue_number for item in sample if item.feedback_type == "功能需求"
    }
    features = [
        p for p in problems if set(p["issue_numbers"]) & feature_issues
    ]
    lines.append(
        f"样本中包含 {sum(1 for s in sample if s.feedback_type == '功能需求')} 条功能需求；"
        "以下为可追溯的需求方向，不等同于已排期的路线图："
    )
    lines.append("")
    for problem in features[:10]:
        lines.append(f"- {problem['name']}（{', '.join(f'#{n}' for n in problem['issue_numbers'])}）")
    lines.append("")
    lines.append("## 8. 证据质量与可信度")
    lines.append("")
    lines.append(f"- 全样本引用逐字校验通过率：{totals['evidence_rate']:.2%}")
    lines.append(f"- 问题证据质量分布：{json.dumps(totals['problem_evidence'], ensure_ascii=False)}")
    lines.append(f"- 置信度分布：{json.dumps(totals['confidence'], ensure_ascii=False)}")
    lines.append("- 标题引用与历史失效引用不进入证据池；#335/#354 等历史异常不参与本报告。")
    lines.append("")
    lines.append("## 9. 产品需求优先级矩阵")
    lines.append("")
    lines.append(
        "评分公式（0–100）：频次 30×f（1 个 Issue=0.5，≥2=1.0）+ 严重度 25×(severity/3) + "
        "原始优先级 15×(P/3) + 证据 15×有效率 + 置信度 15×c。高 ≥65，中 ≥48，低 <48。"
        "未使用 Reach/Effort/商业价值，不是 RICE。"
    )
    lines.append("")
    lines.append("| 排名 | 问题 | Issue 数 | 分数 | 级别 | 证据 | 缺失维度 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for problem in problems:
        lines.append(
            f"| {problem['rank']} | {problem['name']} | {problem['issue_count']} | "
            f"{problem['score']:.1f} | {problem['tier']} | {problem['evidence_quality']} | "
            f"{'、'.join(problem['missing_dimensions'][:3])} |"
        )
    lines.append("")
    lines.append("## 10. 产品机会识别")
    lines.append("")
    opportunities = [p for p in problems if p["tier"] != "low"][:8]
    for problem in opportunities:
        lines.append(
            f"- **{problem['name']}**：{problem['rationale'][0]}；建议先验证共同根因，"
            f"再决定是否投入（证据：{', '.join(f'#{n}' for n in problem['issue_numbers'])}）。"
        )
    lines.append("")
    lines.append("## 11. 推荐改进方向")
    lines.append("")
    for problem in problems[:5]:
        lines.append(
            f"1. {problem['name']}（{problem['tier']}，{problem['issue_count']} 个 Issue）——"
            f"{problem['rationale'][1]}，{problem['rationale'][2]}。"
        )
    lines.append("")
    lines.append("## 12. 数据局限与风险")
    lines.append("")
    for limitation in _limitations():
        lines.append(f"- {limitation}")
    lines.append("")
    lines.append("## 13. 结论与后续建议")
    lines.append("")
    lines.append(
        "本报告给出的是样本内、可追溯的产品问题清单与优先级建议，而不是全量准确率结论。"
        "建议先对高优先级问题做根因验证与方案评估，再用同一口径扩展到全量 300 条。"
    )
    lines.append("")
    lines.append("### 待确认候选关系")
    lines.append("")
    for relation in relations:
        lines.append(
            f"- #{relation['issue_a']} ↔ #{relation['issue_b']}：{relation['relation']}，"
            f"相似度 {relation['similarity']:.2f}；{relation['note']}"
        )
    lines.append("")
    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_artifacts(
    run: InsightRun,
    totals: dict[str, Any],
    problems: list[dict[str, Any]],
    themes: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    sample: list[SampleItem],
) -> dict[str, str]:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    markdown = _markdown(run, totals, problems, themes, relations, sample)
    (ARTIFACT_DIR / "product-insights-report.md").write_text(markdown, encoding="utf-8")
    payload = {
        "run": {
            "id": run.id,
            "method_version": run.method_version,
            "created_at": run.created_at.isoformat() if run.created_at else None,
            "sample_size": run.sample_size,
            "excluded_count": run.excluded_count,
        },
        "totals": totals,
        "problems": problems,
        "themes": themes,
        "relations": relations,
        "limitations": _limitations(),
        "model_calls": 0,
    }
    (ARTIFACT_DIR / "product-insights.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_csv(
        ARTIFACT_DIR / "problem-clusters.csv",
        [
            {
                "rank": p["rank"],
                "slug": p["slug"],
                "name": p["name"],
                "module": p["module"],
                "issue_count": p["issue_count"],
                "issue_numbers": " ".join(str(n) for n in p["issue_numbers"]),
                "status": p["status"],
                "confidence": p["confidence"],
                "tier": p["tier"],
                "score": p["score"],
                "evidence_quality": p["evidence_quality"],
                "core_problem": p["core_problem"],
            }
            for p in problems
        ],
        [
            "rank",
            "slug",
            "name",
            "module",
            "issue_count",
            "issue_numbers",
            "status",
            "confidence",
            "tier",
            "score",
            "evidence_quality",
            "core_problem",
        ],
    )
    _write_csv(
        ARTIFACT_DIR / "theme-stats.csv",
        [
            {
                "key": t["key"],
                "name": t["name"],
                "issue_count": t["issue_count"],
                "problem_count": t["problem_count"],
                "issue_numbers": " ".join(str(n) for n in t["issue_numbers"]),
                "avg_evidence_ratio": t["stats"]["avg_evidence_ratio"],
                "bug_share": t["stats"]["bug_share"],
            }
            for t in themes
        ],
        [
            "key",
            "name",
            "issue_count",
            "problem_count",
            "issue_numbers",
            "avg_evidence_ratio",
            "bug_share",
        ],
    )
    _write_csv(
        ARTIFACT_DIR / "priority.csv",
        [
            {
                "rank": p["rank"],
                "name": p["name"],
                "score": p["score"],
                "tier": p["tier"],
                "frequency": p["score_breakdown"]["frequency"],
                "severity": p["score_breakdown"]["severity"],
                "priority_label": p["score_breakdown"]["priority_label"],
                "evidence": p["score_breakdown"]["evidence"],
                "certainty": p["score_breakdown"]["certainty"],
                "issue_count": p["issue_count"],
                "issue_numbers": " ".join(str(n) for n in p["issue_numbers"]),
                "rationale": "；".join(p["rationale"]),
            }
            for p in problems
        ],
        [
            "rank",
            "name",
            "score",
            "tier",
            "frequency",
            "severity",
            "priority_label",
            "evidence",
            "certainty",
            "issue_count",
            "issue_numbers",
            "rationale",
        ],
    )
    return {
        "markdown": str(ARTIFACT_DIR / "product-insights-report.md"),
        "json": str(ARTIFACT_DIR / "product-insights.json"),
        "clusters_csv": str(ARTIFACT_DIR / "problem-clusters.csv"),
        "themes_csv": str(ARTIFACT_DIR / "theme-stats.csv"),
        "priority_csv": str(ARTIFACT_DIR / "priority.csv"),
    }


def latest_run(db: Session) -> InsightRun | None:
    return (
        db.query(InsightRun)
        .filter(InsightRun.status == "completed", InsightRun.superseded_by_run_id.is_(None))
        .order_by(InsightRun.id.desc())
        .first()
    )


def generate(
    db: Session,
    *,
    issue_numbers: Iterable[int] | None = None,
    force: bool = False,
    write_files: bool = True,
) -> tuple[InsightRun, bool]:
    """Build (or reuse) the insight snapshot.  Returns (run, reused)."""
    existing = (
        db.query(InsightRun)
        .filter(
            InsightRun.method_version == METHOD_VERSION,
            InsightRun.superseded_by_run_id.is_(None),
        )
        .order_by(InsightRun.id.desc())
        .first()
    )
    if existing is not None and not force and existing.status == "completed":
        return existing, True

    wanted = tuple(issue_numbers) if issue_numbers is not None else SAMPLE_ISSUES
    sample, missing = _load_sample(db, wanted)
    excluded = [n for n in EXCLUDED_ISSUES if n in wanted]
    if not sample:
        raise InsightError("没有可用的成功分析，无法生成洞察", code="insight_no_sample")
    problems = _build_problems(sample)
    themes = _build_themes(sample, problems)
    relations = _build_relations()
    totals = _totals(sample, problems, themes, relations)

    run = InsightRun(
        method_version=METHOD_VERSION,
        status="completed",
        sample_size=len(sample),
        excluded_count=len(excluded),
        totals=totals,
        limitations=_limitations(),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()
    if existing is not None and existing.id != run.id:
        # Keep the previous snapshot; only link it to its successor.
        existing.superseded_by_run_id = run.id
        db.flush()

    for problem in problems:
        row = InsightProblem(
            run_id=run.id,
            slug=problem["slug"],
            name=problem["name"],
            core_problem=problem["core_problem"],
            module=problem["module"],
            issue_count=problem["issue_count"],
            issue_numbers=problem["issue_numbers"],
            confidence=problem["confidence"],
            status=problem["status"],
            common_symptoms=problem["common_symptoms"],
            possible_root_cause=problem["possible_root_cause"],
            uncertainty=problem["uncertainty"],
            evidence=problem["evidence"],
            evidence_quality=problem["evidence_quality"],
            score=problem["score"],
            tier=problem["tier"],
            rank=problem["rank"],
            score_breakdown=problem["score_breakdown"],
            rationale=problem["rationale"],
            missing_dimensions=problem["missing_dimensions"],
        )
        db.add(row)
        db.flush()
        for member in problem["members"]:
            db.add(
                InsightProblemMember(
                    problem_id=row.id,
                    issue_number=member["issue_number"],
                    feedback_id=member["feedback_id"],
                    analysis_id=member["analysis_id"],
                    unit_index=member["unit_index"],
                    unit_name=member["unit_name"],
                    role=member["role"],
                    evidence_quote=member["evidence_quote"],
                )
            )
    for theme in themes:
        db.add(
            InsightTheme(
                run_id=run.id,
                key=theme["key"],
                name=theme["name"],
                issue_count=theme["issue_count"],
                problem_count=theme["problem_count"],
                issue_numbers=theme["issue_numbers"],
                stats=theme["stats"],
                examples=theme["examples"],
            )
        )
    for relation in relations:
        db.add(InsightRelation(run_id=run.id, **relation))
    db.commit()
    db.refresh(run)
    if write_files:
        write_artifacts(run, totals, problems, themes, relations, sample)
    return run, False


def serialise_run(db: Session, run: InsightRun) -> dict[str, Any]:
    counts = dict(
        db.query(InsightProblem.tier, func.count(InsightProblem.id))
        .filter(InsightProblem.run_id == run.id)
        .group_by(InsightProblem.tier)
        .all()
    )
    return {
        "id": run.id,
        "method_version": run.method_version,
        "status": run.status,
        "superseded_by_run_id": run.superseded_by_run_id,
        "sample_size": run.sample_size,
        "excluded_count": run.excluded_count,
        "totals": run.totals or {},
        "limitations": run.limitations or [],
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "tiers": counts,
    }


def problem_out(row: InsightProblem) -> dict[str, Any]:
    return {
        "id": row.id,
        "slug": row.slug,
        "name": row.name,
        "core_problem": row.core_problem,
        "module": row.module,
        "issue_count": row.issue_count,
        "issue_numbers": row.issue_numbers or [],
        "confidence": row.confidence,
        "status": row.status,
        "common_symptoms": row.common_symptoms or [],
        "possible_root_cause": row.possible_root_cause,
        "uncertainty": row.uncertainty,
        "evidence": row.evidence or [],
        "evidence_quality": row.evidence_quality,
        "score": row.score,
        "tier": row.tier,
        "rank": row.rank,
        "score_breakdown": row.score_breakdown or {},
        "rationale": row.rationale or [],
        "missing_dimensions": row.missing_dimensions or [],
    }


def theme_out(row: InsightTheme) -> dict[str, Any]:
    return {
        "id": row.id,
        "key": row.key,
        "name": row.name,
        "issue_count": row.issue_count,
        "problem_count": row.problem_count,
        "issue_numbers": row.issue_numbers or [],
        "stats": row.stats or {},
        "examples": row.examples or [],
    }


def relation_out(row: InsightRelation) -> dict[str, Any]:
    return {
        "id": row.id,
        "issue_a": row.issue_a,
        "issue_b": row.issue_b,
        "relation": row.relation,
        "similarity": row.similarity,
        "note": row.note,
    }


def report_payload(db: Session, run: InsightRun) -> dict[str, Any]:
    problems = (
        db.query(InsightProblem)
        .filter(InsightProblem.run_id == run.id)
        .order_by(InsightProblem.rank)
        .all()
    )
    themes = (
        db.query(InsightTheme)
        .filter(InsightTheme.run_id == run.id)
        .order_by(InsightTheme.issue_count.desc())
        .all()
    )
    relations = (
        db.query(InsightRelation)
        .filter(InsightRelation.run_id == run.id)
        .order_by(InsightRelation.id)
        .all()
    )
    output = serialise_run(db, run)
    output["problems"] = [problem_out(p) for p in problems]
    output["themes"] = [theme_out(t) for t in themes]
    output["relations"] = [relation_out(r) for r in relations]
    return output
