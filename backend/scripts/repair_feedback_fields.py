"""Repair missing Stage 1 fields for already-imported feedback rows.

The 300-row Cherry Studio CSV uses source headers such as ``body_original`` /
``author_login`` / ``comments_count`` / ``created_at_utc``.  An earlier importer
version did not recognise those aliases: it stored the complete original row in
``raw_payload`` but wrote empty body / author / dates and 0 comments into the
typed columns.  The importer aliases are fixed for future imports; this script
backfills the affected rows from the already-stored ``raw_payload`` (verbatim
copy of the original CSV row).

Safety rules:
  * only fills a column when the current value is empty / null / 0;
  * never overwrites a non-empty value;
  * never deletes rows, batches, analyses or clusters;
  * idempotent: running twice reports 0 changes on the second run;
  * dry-run by default, pass ``--apply`` to commit.

Usage:
    .venv/Scripts/python.exe scripts/repair_feedback_fields.py
    .venv/Scripts/python.exe scripts/repair_feedback_fields.py --apply
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import FeedbackItem  # noqa: E402
from app.services.csv_import import (  # noqa: E402
    parse_comment_count,
    parse_datetime,
    parse_labels,
    parse_state,
)

FIELD_ORDER = ("body", "author", "comment_count", "issue_created_at", "issue_updated_at", "title", "labels", "state")


def _text(payload: dict, *keys: str) -> str:
    for key in keys:
        value = payload.get(key)
        if value is None:
            continue
        text = str(value)
        if text.strip():
            return text
    return ""


def repair_row(row: FeedbackItem) -> dict[str, object]:
    """Return the fields that should be filled for this row (empty if complete)."""
    payload = row.raw_payload or {}
    updates: dict[str, object] = {}

    if not (row.body or "").strip():
        body = _text(payload, "body_original", "body", "body_text")
        if body:
            updates["body"] = body

    if not (row.author or "").strip():
        author = _text(payload, "author_login", "author", "login", "user_login")
        if author:
            updates["author"] = author

    if not row.comment_count:
        raw = _text(payload, "comments_count", "comment_count", "comments")
        if raw:
            value, _ = parse_comment_count(raw)
            if value:
                updates["comment_count"] = value

    if row.issue_created_at is None:
        raw = _text(payload, "created_at_utc", "created_at", "created")
        if raw:
            value, _ = parse_datetime(raw)
            if value:
                updates["issue_created_at"] = value

    if row.issue_updated_at is None:
        raw = _text(payload, "updated_at_utc", "updated_at", "updated")
        if raw:
            value, _ = parse_datetime(raw)
            if value:
                updates["issue_updated_at"] = value

    if not (row.title or "").strip():
        title = _text(payload, "title")
        if title:
            updates["title"] = title

    if not row.labels:
        raw = _text(payload, "labels")
        if raw:
            labels = parse_labels(raw)
            if labels:
                updates["labels"] = labels

    if (row.state or "") in ("", "unknown"):
        raw = _text(payload, "state")
        if raw:
            parsed = parse_state(raw)
            if parsed:
                updates["state"] = parsed

    return updates


def main(apply: bool = False) -> None:
    counts: Counter[str] = Counter()
    touched = 0
    with SessionLocal() as session:  # type: Session
        rows = session.scalars(select(FeedbackItem).order_by(FeedbackItem.id)).all()
        for row in rows:
            updates = repair_row(row)
            if not updates:
                continue
            touched += 1
            for field, value in updates.items():
                setattr(row, field, value)
                counts[field] += 1
            if apply:
                session.flush()
        if apply:
            session.commit()

    mode = "APPLIED" if apply else "DRY-RUN"
    print(f"[{mode}] feedback rows scanned: {len(rows)}, rows needing repair: {touched}")
    for field in FIELD_ORDER:
        print(f"  {field:<18} filled: {counts.get(field, 0)}")
    if not apply and touched:
        print("未写入数据库。确认后执行：python scripts/repair_feedback_fields.py --apply")


if __name__ == "__main__":
    main("--apply" in sys.argv)
