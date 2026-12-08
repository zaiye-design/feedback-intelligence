"""Model/prompt capability registry.

Stage 3.11-B: never compare prompt version strings lexicographically.  A
version declares which analysis fields it can produce; the calibration layer
uses that declaration to decide whether a dimension is evaluable at all.
"""

from __future__ import annotations

from typing import Any

CAPABILITY_FIELDS = (
    "feedback_nature",
    "canonical_subtype",
    "evidence_quality",
    "root_cause_categories",
    "information_completeness",
)

_REGISTRY: dict[str, dict[str, Any]] = {
    "stage2-v1": {
        "label": "Stage 2 分析",
        "fields": {
            "feedback_nature": False,
            "canonical_subtype": False,
            "evidence_quality": False,
            "root_cause_categories": True,
            "information_completeness": True,
        },
        "notes": "没有 feedback_nature；子类型为自由文本；无 evidence quality 结构。",
    },
    "stage3.7-v1": {
        "label": "Stage 3.7 分析",
        "fields": {
            "feedback_nature": True,
            "canonical_subtype": True,
            "evidence_quality": True,
            "root_cause_categories": True,
            "information_completeness": True,
        },
        "notes": "完整支持 nature、canonical subtype 与证据质量结构。",
    },
}

UNKNOWN_VERSION = "unknown"


def normalize_version(prompt_version: str | None) -> str:
    value = (prompt_version or "").strip()
    return value if value in _REGISTRY else UNKNOWN_VERSION


def capabilities(prompt_version: str | None) -> dict[str, Any]:
    """Return the capability record for a prompt version.

    Unknown versions are treated conservatively: optional newer fields are
    considered unsupported, but the fields present on every legacy row remain
    evaluable.
    """

    version = normalize_version(prompt_version)
    if version == UNKNOWN_VERSION:
        return {
            "version": UNKNOWN_VERSION,
            "label": "未知版本",
            "known": False,
            "fields": {field: False for field in CAPABILITY_FIELDS},
            "notes": "未登记的 Prompt 版本，按保守能力处理。",
        }
    record = _REGISTRY[version]
    return {
        "version": version,
        "label": record["label"],
        "known": True,
        "fields": dict(record["fields"]),
        "notes": record["notes"],
    }


def supports(prompt_version: str | None, field: str) -> bool:
    if field not in CAPABILITY_FIELDS:
        raise ValueError(f"unknown capability field: {field}")
    return bool(capabilities(prompt_version)["fields"].get(field))


def registry_snapshot() -> list[dict[str, Any]]:
    return [capabilities(version) for version in _REGISTRY]
