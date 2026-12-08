"""Deterministic rule layer for Stage 3.10 automatic evaluation."""

from __future__ import annotations

import re
from typing import Any

from app.analysis_taxonomy import SUBTYPE_LABELS
from app.services.evidence_quality import is_informative

AUDIT_KEYWORDS = ("audit", "审计", "checklist", "review checklist", "内部任务", "inventory")
MAINTENANCE_KEYWORDS = ("dependency", "dependencies", "依赖", "升级依赖", "ci ", "重构")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _contains(body: str, quote: str) -> bool:
    return bool(quote) and _norm(quote) in _norm(body)


def evaluate_rules(
    *,
    body: str | None,
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """Run deterministic checks; never calls a model."""

    body_text = body or ""
    quotes = [str(q.get("quote") or "") for q in (analysis.get("evidence_quotes") or [])]
    units = analysis.get("problem_units") or []
    findings: list[dict[str, str]] = []

    matched = [q for q in quotes if _contains(body_text, q)]
    missing = [q for q in quotes if q and q not in matched]
    exact_ratio = round(len(matched) / len(quotes), 3) if quotes else 0.0
    if not quotes:
        findings.append({"level": "warn", "code": "no_evidence", "message": "分析未提供任何原文引用"})
    elif missing:
        findings.append(
            {
                "level": "error",
                "code": "evidence_mismatch",
                "message": f"{len(missing)} 条引用无法在原文中逐字找到",
            }
        )
    else:
        findings.append(
            {"level": "ok", "code": "evidence_exact", "message": f"{len(matched)} 条引用均逐字匹配"}
        )

    low_info = [q for q in matched if not is_informative(q)[0]]
    if low_info:
        findings.append(
            {
                "level": "warn",
                "code": "low_information_evidence",
                "message": f"{len(low_info)} 条引用信息量偏低（如单列系统名/版本号）",
            }
        )

    subtype = str(analysis.get("feedback_subtype") or "").strip()
    subtype_valid = bool(subtype) and (subtype in SUBTYPE_LABELS or subtype == "other")
    if not subtype:
        findings.append({"level": "warn", "code": "missing_subtype", "message": "未给出子类型"})
    elif not subtype_valid:
        findings.append(
            {
                "level": "error",
                "code": "invalid_subtype",
                "message": f"子类型 {subtype} 不在受控词典中",
            }
        )

    structure_issues: list[str] = []
    for index, unit in enumerate(units, start=1):
        if not str(unit.get("name") or "").strip():
            structure_issues.append(f"问题单元 {index} 缺少名称")
        if not str(unit.get("actual_behavior") or unit.get("description") or "").strip():
            structure_issues.append(f"问题单元 {index} 缺少实际表现/描述")
        for ref in unit.get("evidence_quote_indexes") or []:
            if not isinstance(ref, int) or ref < 0 or ref >= max(len(quotes), 1):
                structure_issues.append(f"问题单元 {index} 的证据下标 {ref} 越界")
    if units and not structure_issues:
        findings.append({"level": "ok", "code": "units_complete", "message": f"{len(units)} 个问题单元结构完整"})
    if not units:
        findings.append({"level": "warn", "code": "no_units", "message": "未拆分出问题单元"})
    if structure_issues:
        findings.append(
            {"level": "error", "code": "unit_structure", "message": "；".join(structure_issues[:5])}
        )

    missing_fields: list[str] = []
    if not str(analysis.get("core_problem") or "").strip():
        missing_fields.append("core_problem")
    if not str(analysis.get("summary") or "").strip():
        missing_fields.append("summary")
    if missing_fields:
        findings.append(
            {
                "level": "warn",
                "code": "missing_fields",
                "message": "缺少字段：" + "、".join(missing_fields),
            }
        )

    nature = str(analysis.get("feedback_nature") or "").strip()
    feedback_type = str(analysis.get("feedback_type") or "").strip()
    lower_body = body_text.lower()
    body_is_audit = any(keyword in lower_body for keyword in AUDIT_KEYWORDS)
    body_is_maintenance = any(keyword in lower_body for keyword in MAINTENANCE_KEYWORDS)
    nature_conflict = False
    if nature == "internal_audit" and feedback_type in {"功能需求", "feature_request"}:
        findings.append(
            {
                "level": "warn",
                "code": "nature_type_overlap",
                "message": "任务性质为内部审计，但产品类型仍标为功能需求，需确认两维度是否混淆",
            }
        )
        nature_conflict = False
    if body_is_audit and nature in {"", "none", "unknown"}:
        findings.append(
            {
                "level": "warn",
                "code": "nature_missing_for_audit",
                "message": "原文呈现任务/审计特征，但分析未给出任务性质",
            }
        )
        nature_conflict = True
    if body_is_maintenance and feedback_type in {"功能需求", "feature_request"}:
        findings.append(
            {
                "level": "warn",
                "code": "maintenance_as_feature",
                "message": "原文更像仓库维护类任务，但被归为功能需求",
            }
        )
        nature_conflict = True

    errors = sum(1 for item in findings if item["level"] == "error")
    warns = sum(1 for item in findings if item["level"] == "warn")
    return {
        "quote_total": len(quotes),
        "quote_matched": len(matched),
        "quote_missing": missing[:5],
        "exact_match_ratio": exact_ratio,
        "invalid_subtype": not subtype_valid,
        "unit_count": len(units),
        "unit_structure_issues": structure_issues[:10],
        "missing_fields": missing_fields,
        "nature_conflict": nature_conflict,
        "findings": findings,
        "error_count": errors,
        "warning_count": warns,
    }


def apply_rule_caps(
    dimensions: dict[str, dict[str, Any]],
    rules: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Downgrade judge verdicts that contradict hard deterministic fails."""

    capped = {key: dict(value) for key, value in dimensions.items()}

    evidence = capped.get("evidence")
    if evidence and rules["quote_total"] == 0:
        evidence["verdict"] = "insufficient"
        evidence["basis"] = (evidence.get("basis") or "") + "（规则：分析未提供任何原文引用）"
        evidence["needs_human_review"] = True
    elif evidence and rules["exact_match_ratio"] < 1:
        if evidence["verdict"] == "strong":
            evidence["verdict"] = "weak"
        evidence["basis"] = (evidence.get("basis") or "") + "（规则：存在无法逐字匹配的引用）"
        evidence["needs_human_review"] = True

    subtype = capped.get("subtype")
    if subtype and rules["invalid_subtype"]:
        if subtype["verdict"] == "correct":
            subtype["verdict"] = "incorrect"
        subtype["basis"] = (subtype.get("basis") or "") + "（规则：子类型不在受控词典）"

    segmentation = capped.get("segmentation")
    if segmentation and rules["unit_structure_issues"]:
        if segmentation["verdict"] == "correct":
            segmentation["verdict"] = "uncertain"
        segmentation["basis"] = (segmentation.get("basis") or "") + "（规则：问题单元结构不完整）"

    nature = capped.get("nature")
    if nature and rules["nature_conflict"]:
        if nature["verdict"] == "correct":
            nature["verdict"] = "uncertain"
        nature["needs_human_review"] = True

    return capped
