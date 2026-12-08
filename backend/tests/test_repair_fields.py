"""Regression tests for the raw_payload field repair helper.

The repair script backfills typed columns for rows imported before the source
header aliases were supported.  It must never overwrite values that are already
present and it must be idempotent.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from app.models import FeedbackItem

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "repair_feedback_fields.py"
_spec = importlib.util.spec_from_file_location("repair_feedback_fields", _SCRIPT)
assert _spec and _spec.loader
repair = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = repair
_spec.loader.exec_module(repair)


def make_row(payload: dict, **overrides) -> FeedbackItem:
    values = dict(
        issue_key="github_issue:900201",
        issue_number=900201,
        source_type="github_issue",
        source_name="Cherry Studio",
        title="标题",
        body="",
        state="open",
        author=None,
        url="https://example.com/900201",
        labels=[],
        comment_count=0,
        raw_payload=payload,
    )
    values.update(overrides)
    return FeedbackItem(**values)


def test_repair_fills_only_missing_fields():
    row = make_row(
        {
            "body_original": "真实正文内容",
            "author_login": "octocat",
            "comments_count": "12",
            "created_at_utc": "2026-11-29T09:18:35Z",
            "updated_at_utc": "2026-11-29T10:00:00Z",
        }
    )
    updates = repair.repair_row(row)
    assert updates["body"] == "真实正文内容"
    assert updates["author"] == "octocat"
    assert updates["comment_count"] == 12
    assert updates["issue_created_at"] is not None
    assert updates["issue_updated_at"] is not None


def test_repair_never_overwrites_existing_values():
    row = make_row(
        {
            "body_original": "CSV 正文",
            "author_login": "csv-author",
            "comments_count": "99",
        },
        body="数据库中已有正文",
        author="db-author",
        comment_count=3,
    )
    updates = repair.repair_row(row)
    assert "body" not in updates
    assert "author" not in updates
    assert "comment_count" not in updates


def test_repair_is_idempotent_after_apply():
    row = make_row({"body_original": "正文", "author_login": "a", "comments_count": "2"})
    updates = repair.repair_row(row)
    for field, value in updates.items():
        setattr(row, field, value)
    assert repair.repair_row(row) == {}


def test_repair_keeps_zero_comments_and_empty_payload():
    assert repair.repair_row(make_row({"comments_count": "0"})) == {}
    assert repair.repair_row(make_row({})) == {}
