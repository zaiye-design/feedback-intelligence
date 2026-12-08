"""Stage 3.7: taxonomy normalisation and exact-subtype behaviour."""

from __future__ import annotations

import pytest

from app.analysis_taxonomy import (
    FEEDBACK_NATURES,
    FEEDBACK_TYPES,
    SUBTYPE_LABELS,
    normalize_nature,
    normalize_subtype,
    normalize_type,
    subtype_label,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Bug", "Bug"),
        ("bug", "Bug"),
        ("defect", "Bug"),
        ("feature request", "功能需求"),
        ("performance", "性能问题"),
        ("UI/UX", "交互体验"),
        ("mcp", "Agent / MCP 工具调用"),
        ("完全没听过的东西", "其他"),
        ("", "无法判断"),
        (None, "无法判断"),
    ],
)
def test_type_normalisation(raw, expected):
    assert normalize_type(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("product_feedback", "product_feedback"),
        ("产品反馈", "product_feedback"),
        ("repository_maintenance", "repository_maintenance"),
        ("仓库维护", "repository_maintenance"),
        ("documentation", "documentation"),
        ("internal_audit", "internal_audit"),
        ("内部审计", "internal_audit"),
        ("audit", "internal_audit"),
        ("support_question", "support_question"),
        ("unknown", "unknown"),
        ("", "unknown"),
    ],
)
def test_nature_normalisation(raw, expected):
    assert normalize_nature(raw) == expected
    assert expected in FEEDBACK_NATURES


def test_nature_is_a_separate_dimension():
    # Internal audit task: product type is unknown but nature is explicit.
    assert normalize_nature("internal audit") == "internal_audit"
    assert normalize_type("internal_audit") == "其他"
    assert "internal_audit" not in FEEDBACK_TYPES


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("workspace_root_validation", "agent_workspace_root"),
        ("Agent 工作区根目录", "agent_workspace_root"),
        ("崩溃 / 闪退", "crash"),
        ("连接失败", "connection_failure"),
        ("性能下降 / 卡顿", "performance_degradation"),
        ("内部审计任务", "internal_audit_task"),
        ("documentation_task", "documentation_task"),
        ("未知的新子类型", "other"),
        ("", "other"),
        (None, "other"),
    ],
)
def test_subtype_dictionary(raw, expected):
    assert normalize_subtype(raw) in SUBTYPE_LABELS
    assert normalize_subtype(raw) == expected


def test_every_subtype_has_chinese_label():
    for key in SUBTYPE_LABELS:
        label = subtype_label(key)
        assert label and label != key or key in {"other"}


def test_unknown_subtype_label_falls_back():
    assert subtype_label("something_new") == "其他"
    assert subtype_label(None) == "其他"


def test_mixed_language_input():
    assert normalize_type("这是 Feature 请求") == "其他"  # free text is not an exact alias
    assert normalize_type("Feature Request") == "功能需求"
    assert normalize_subtype("这个 workspace root 有问题") == "agent_workspace_root"
    assert normalize_subtype("导出失败") == "export_import"
