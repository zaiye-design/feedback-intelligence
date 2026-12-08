"""CSV parsing, validation, preview and transactional import.

The importer is deliberately defensive: real-world spreadsheets exported from
Google Sheets contain BOMs, mixed date formats, empty labels and duplicate
issues. Nothing is dropped silently — every rejected or adjusted row is
reported back to the caller with a row number and a reason.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import sys
import uuid
import csv
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import ApiError
from app.models import FeedbackItem, ImportBatch
from app.schemas import (
    CommitResponse,
    ImportBatchDetail,
    ImportColumn,
    PreviewResponse,
    PreviewRow,
    PreviewSummary,
    RowIssue,
)

settings = get_settings()

# ---------------------------------------------------------------------------
# Column detection
# ---------------------------------------------------------------------------

FIELD_ORDER = [
    "issue_number",
    "title",
    "body",
    "state",
    "author",
    "labels",
    "comment_count",
    "created_at",
    "updated_at",
    "url",
    "repository",
    "source_name",
]

REQUIRED_FIELDS = ("issue_number", "title")

COLUMN_ALIASES: dict[str, set[str]] = {
    "issue_number": {
        "issue编号",
        "issue 编号",
        "issue号",
        "issue_number",
        "issue number",
        "issue",
        "编号",
        "序号",
        "number",
        "no.",
        "no",
    },
    "title": {"标题", "title", "issue标题", "主题", "subject"},
    "body": {
        "正文",
        "内容",
        "描述",
        "body",
        "content",
        "description",
        "issue正文",
        "详情",
        "body_original",
        "body_orig",
        "body_text",
        "原文",
        "正文原文",
        "issue正文原文",
    },
    "state": {"状态", "state", "status", "issue状态", "open/closed"},
    "author": {
        "作者",
        "author",
        "user",
        "username",
        "用户",
        "创建者",
        "提交人",
        "author_login",
        "login",
        "user_login",
        "作者登录名",
    },
    "labels": {"标签", "labels", "label", "tags", "tag", "分类"},
    "comment_count": {
        "评论数",
        "评论数量",
        "comments",
        "comment_count",
        "comment count",
        "comment",
        "评论",
        "回复数",
        "comments_count",
        "comment_total",
        "comments_total",
        "评论总数",
    },
    "created_at": {
        "创建时间",
        "created_at",
        "created",
        "created at",
        "创建日期",
        "提交时间",
        "日期",
        "created_at_utc",
        "created_utc",
        "创建时间(utc)",
        "创建时间（utc）",
    },
    "updated_at": {
        "更新时间",
        "updated_at",
        "updated",
        "updated at",
        "更新日期",
        "最近更新",
        "updated_at_utc",
        "updated_utc",
        "更新时间(utc)",
        "更新时间（utc）",
    },
    "url": {"链接", "url", "github链接", "html_url", "html url", "地址", "issue链接", "原文链接"},
    "repository": {"仓库", "repository", "repo", "所属仓库"},
    "source_name": {"来源", "来源类型", "source", "source_name", "数据来源"},
}

FIELD_LABELS: dict[str, str] = {
    "issue_number": "Issue 编号",
    "title": "标题",
    "body": "正文",
    "state": "状态",
    "author": "作者",
    "labels": "标签",
    "comment_count": "评论数",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "url": "链接",
    "repository": "仓库",
    "source_name": "来源",
}

ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "utf-16")

_TAG_SPLIT_RE = re.compile(r"[,，;；|、\n]+")
_DATE_KEYS = ("created_at", "updated_at")


def _norm_header(value: Any) -> str:
    text = str(value or "")
    text = text.replace("\ufeff", "").strip().lower()
    text = text.replace("\u3000", " ")
    return re.sub(r"\s+", " ", text)


def _norm_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value)


def _detect_encoding(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    for enc in ("utf-8", "gb18030"):
        try:
            data.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def read_dataframe(data: bytes) -> tuple[pd.DataFrame, str, str]:
    """Decode and parse the CSV, returning (frame, encoding, delimiter).

    Tries the detected encoding first, then GB18030 (common for files exported
    from Chinese Excel). The delimiter that yields the most columns wins.
    """
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

    detected = _detect_encoding(data)
    encodings: list[str] = []
    for enc in (detected, "gb18030", "utf-16"):
        if enc not in encodings:
            encodings.append(enc)

    best: tuple[int, pd.DataFrame, str, str] | None = None
    first_error: Exception | None = None
    for encoding in encodings:
        for sep in (",", "\t", ";"):
            try:
                frame = pd.read_csv(
                    io.BytesIO(data),
                    encoding=encoding,
                    sep=sep,
                    dtype=str,
                    keep_default_na=False,
                    na_filter=False,
                    engine="python",
                    skip_blank_lines=True,
                )
            except Exception as exc:  # noqa: BLE001 - try the next combination
                if first_error is None:
                    first_error = exc
                continue
            columns = len(frame.columns)
            if best is None or columns > best[0]:
                best = (columns, frame, encoding, sep)
            if columns >= 3:
                break
        if best is not None and best[0] >= 3:
            break

    if best is None or best[0] == 0:
        raise ApiError(
            "csv_parse_failed",
            "CSV 文件解析失败，请确认文件为逗号分隔的文本文件并包含表头",
            status_code=422,
            details=str(first_error) if first_error else None,
        )
    return best[1], best[2], best[3]


def detect_columns(headers: list[Any]) -> tuple[dict[str, str], list[str]]:
    """Map canonical field -> actual header, and list unknown headers."""
    mapping: dict[str, str] = {}
    used_headers: set[str] = set()
    for field_name in FIELD_ORDER:
        for header in headers:
            key = _norm_header(header)
            if header in used_headers:
                continue
            if key in COLUMN_ALIASES[field_name]:
                mapping[field_name] = header
                used_headers.add(header)
                break
    unknown = [str(h) for h in headers if h not in used_headers]
    return mapping, unknown


# ---------------------------------------------------------------------------
# Value parsing
# ---------------------------------------------------------------------------


def parse_issue_number(raw: str) -> int | None:
    text = raw.strip().lstrip("#").strip()
    if not text:
        return None
    if re.fullmatch(r"\d+", text):
        return int(text)
    try:
        number = float(text)
        if number.is_integer():
            return int(number)
    except ValueError:
        pass
    match = re.search(r"(\d+)", text)
    return int(match.group(1)) if match else None


def parse_state(raw: str) -> str:
    text = raw.strip().lower()
    if not text:
        return "unknown"
    if text in {"open", "opened", "开启", "打开", "未关闭", "进行中"}:
        return "open"
    if text in {"closed", "close", "关闭", "已关闭", "已完成", "resolved"}:
        return "closed"
    return text[:16]


def parse_labels(raw: str) -> list[str]:
    text = raw.strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                values = [str(v).strip() for v in parsed]
                return _dedupe([v for v in values if v])
        except json.JSONDecodeError:
            text = text[1:-1]
    parts = _TAG_SPLIT_RE.split(text)
    return _dedupe([p.strip().strip("\"'") for p in parts if p.strip()])


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def parse_comment_count(raw: str) -> tuple[int, str | None]:
    text = raw.strip()
    if not text:
        return 0, None
    if re.fullmatch(r"\d+", text):
        return int(text), None
    try:
        number = float(text)
        if number >= 0:
            return int(number), "评论数不是整数，已取整"
    except ValueError:
        pass
    return 0, f"评论数“{text}”无法识别，已按 0 处理"


def parse_datetime(raw: str) -> tuple[datetime | None, str | None]:
    text = raw.strip()
    if not text:
        return None, None
    if re.fullmatch(r"\d{10}", text):
        return datetime.fromtimestamp(int(text), tz=timezone.utc), None
    if re.fullmatch(r"\d{13}", text):
        return datetime.fromtimestamp(int(text) / 1000, tz=timezone.utc), None
    # Excel serial date (1900 date system)
    if re.fullmatch(r"\d{5}(\.\d+)?", text):
        serial = float(text)
        if 20000 <= serial <= 60000:
            base = datetime(1899, 12, 30, tzinfo=timezone.utc)
            return base + timedelta(days=serial), "日期为 Excel 序列号，已自动换算"
    try:
        from dateutil import parser as date_parser

        parsed = date_parser.parse(text, fuzzy=False)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed, None
    except (ValueError, OverflowError):
        return None, f"日期“{text}”格式无法识别，已留空"


def _clean_url(raw: str) -> tuple[str | None, str | None]:
    text = raw.strip()
    if not text:
        return None, None
    if text.startswith(("http://", "https://")):
        return text, None
    return None, f"链接“{text[:80]}”不是有效 URL，已留空"


# ---------------------------------------------------------------------------
# Parsed row
# ---------------------------------------------------------------------------


@dataclass
class ParsedRow:
    row_number: int
    raw: dict[str, str]
    issue_number: int | None = None
    title: str = ""
    body: str | None = None
    state: str = "unknown"
    author: str | None = None
    labels: list[str] = field(default_factory=list)
    comment_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    url: str | None = None
    repository: str | None = None
    source_name: str | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    status: str = "valid"

    @property
    def issue_key(self) -> str | None:
        if self.issue_number is None:
            return None
        return f"github_issue:{self.issue_number}"


@dataclass
class ParsedCsv:
    rows: list[ParsedRow]
    columns: dict[str, str]
    unknown_headers: list[str]
    encoding: str
    delimiter: str
    missing_required: list[str]
    total_rows: int

    @property
    def valid_rows(self) -> list[ParsedRow]:
        return [r for r in self.rows if r.status == "valid"]

    @property
    def invalid_rows(self) -> list[ParsedRow]:
        return [r for r in self.rows if r.status == "invalid"]

    @property
    def duplicate_rows(self) -> list[ParsedRow]:
        return [r for r in self.rows if r.status == "duplicate"]


def parse_rows(frame: pd.DataFrame, mapping: dict[str, str]) -> list[ParsedRow]:
    rows: list[ParsedRow] = []
    columns = list(frame.columns)

    for index, record in enumerate(frame.to_dict(orient="records"), start=2):
        raw = {str(k): _norm_cell(v) for k, v in record.items()}

        def cell(field_name: str) -> str:
            header = mapping.get(field_name)
            return _norm_cell(raw.get(header, "")) if header is not None else ""

        row = ParsedRow(row_number=index, raw=raw)

        number_raw = cell("issue_number")
        if not number_raw.strip():
            row.errors.append("缺少 Issue 编号")
        else:
            row.issue_number = parse_issue_number(number_raw)
            if row.issue_number is None or row.issue_number <= 0:
                row.errors.append(f"Issue 编号“{number_raw[:40]}”不是有效数字")

        row.title = cell("title").strip()
        if not row.title:
            row.errors.append("缺少标题")

        body_value = cell("body")
        row.body = body_value if body_value.strip() else None
        if row.body and len(row.body) > settings.max_body_chars:
            row.warnings.append(
                f"正文超长（{len(row.body)} 字符），已完整保存原文"
            )

        row.state = parse_state(cell("state"))
        row.author = cell("author").strip() or None

        row.labels = parse_labels(cell("labels"))
        if mapping.get("labels") and not cell("labels").strip():
            row.warnings.append("标签为空")

        count, warning = parse_comment_count(cell("comment_count"))
        row.comment_count = count
        if warning:
            row.warnings.append(warning)

        for key in _DATE_KEYS:
            parsed, warn = parse_datetime(cell(key))
            setattr(row, key, parsed)
            if warn:
                row.warnings.append(f"{FIELD_LABELS[key]}：{warn}")

        row.url, url_warning = _clean_url(cell("url"))
        if url_warning:
            row.warnings.append(url_warning)

        row.repository = cell("repository").strip() or None
        row.source_name = cell("source_name").strip() or None

        if row.errors:
            row.status = "invalid"
        rows.append(row)

    # Reject rows that carry no data at all (trailing empty lines, separators).
    rows = [r for r in rows if any(v.strip() for v in r.raw.values())]
    for order, row in enumerate(rows, start=2):
        row.row_number = order
    _ = columns
    return rows


def mark_duplicates(rows: list[ParsedRow], existing_keys: set[str]) -> None:
    seen: set[str] = set()
    for row in rows:
        if row.status == "invalid":
            continue
        key = row.issue_key
        if key is None:
            continue
        if key in seen:
            row.status = "duplicate"
            row.warnings.append("文件内重复的 Issue 编号，仅导入第一条")
        elif key in existing_keys:
            row.status = "duplicate"
            row.warnings.append("数据库中已存在该 Issue，将跳过")
        else:
            seen.add(key)


# ---------------------------------------------------------------------------
# Staging (preview -> commit hand-off)
# ---------------------------------------------------------------------------


def _staging_paths(preview_id: str) -> tuple[Path, Path]:
    if not re.fullmatch(r"[0-9a-f]{32}", preview_id):
        raise ApiError("invalid_preview_id", "预览标识无效，请重新上传文件", 400)
    base = settings.staging_dir
    return base / f"{preview_id}.csv", base / f"{preview_id}.json"


def cleanup_staging() -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.staging_ttl_minutes)
    for path in settings.staging_dir.glob("*.json"):
        try:
            if datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc) < cutoff:
                path.unlink(missing_ok=True)
                path.with_suffix(".csv").unlink(missing_ok=True)
        except OSError:
            continue


def _load_db_keys(db: Session, rows: list[ParsedRow]) -> set[str]:
    keys = [r.issue_key for r in rows if r.issue_key and r.status != "invalid"]
    if not keys:
        return set()
    found: set[str] = set()
    unique_keys = list(dict.fromkeys(keys))
    for start in range(0, len(unique_keys), 5000):
        chunk = unique_keys[start : start + 5000]
        result = db.execute(
            select(FeedbackItem.issue_key).where(FeedbackItem.issue_key.in_(chunk))
        )
        found.update(result.scalars().all())
    return found


def build_preview(db: Session, data: bytes, filename: str, source_name: str | None) -> PreviewResponse:
    cleanup_staging()
    frame, encoding, delimiter = read_dataframe(data)
    if frame.shape[1] == 0:
        raise ApiError("csv_empty", "CSV 文件没有可识别的列", 422)

    headers = list(frame.columns)
    mapping, unknown = detect_columns(headers)
    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    rows = parse_rows(frame, mapping)
    if not rows:
        raise ApiError("csv_no_rows", "CSV 文件没有数据行", 422)
    mark_duplicates(rows, _load_db_keys(db, rows))

    preview_id = uuid.uuid4().hex
    csv_path, meta_path = _staging_paths(preview_id)
    checksum = hashlib.sha256(data).hexdigest()
    csv_path.write_bytes(data)
    meta = {
        "preview_id": preview_id,
        "filename": filename,
        "size": len(data),
        "checksum": checksum,
        "encoding": encoding,
        "delimiter": delimiter,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_name": source_name or settings.default_source_name,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")

    errors = [
        RowIssue(row_number=r.row_number, issue_number=r.issue_number, messages=r.errors)
        for r in rows
        if r.errors
    ]
    warnings = [
        RowIssue(row_number=r.row_number, issue_number=r.issue_number, messages=r.warnings)
        for r in rows
        if r.warnings
    ]

    summary = PreviewSummary(
        total_rows=len(rows),
        valid_rows=len([r for r in rows if r.status == "valid"]),
        invalid_rows=len([r for r in rows if r.status == "invalid"]),
        duplicate_rows=len([r for r in rows if r.status == "duplicate"]),
        duplicate_in_file=len(
            [r for r in rows if r.status == "duplicate" and "文件内重复" in " ".join(r.warnings)]
        ),
        duplicate_in_database=len(
            [r for r in rows if r.status == "duplicate" and "数据库中已存在" in " ".join(r.warnings)]
        ),
        warning_rows=len([r for r in rows if r.warnings]),
    )

    preview_rows = [
        PreviewRow(
            row_number=r.row_number,
            status=r.status,  # type: ignore[arg-type]
            issue_number=r.issue_number,
            title=r.title or "（无标题）",
            state=r.state,
            author=r.author,
            labels=r.labels,
            comment_count=r.comment_count,
            created_at=r.created_at,
            body_length=len(r.body or ""),
            errors=r.errors,
            warnings=r.warnings,
        )
        for r in rows[: settings.preview_row_limit]
    ]

    columns = [
        ImportColumn(key=field_name, header=mapping.get(field_name), required=field_name in REQUIRED_FIELDS)
        for field_name in FIELD_ORDER
    ]

    return PreviewResponse(
        preview_id=preview_id,
        filename=filename,
        encoding=encoding,
        delimiter=delimiter,
        file_size=len(data),
        file_checksum=checksum,
        columns=columns,
        missing_required=missing,
        unknown_headers=unknown,
        summary=summary,
        rows=preview_rows,
        errors=errors[:200],
        warnings=warnings[:200],
        can_commit=not missing and summary.valid_rows > 0,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.staging_ttl_minutes),
        detected_source=source_name or settings.default_source_name,
    )


# ---------------------------------------------------------------------------
# Commit
# ---------------------------------------------------------------------------


def _batch_detail(batch: ImportBatch) -> ImportBatchDetail:
    return ImportBatchDetail.model_validate(batch)


def commit_import(
    db: Session,
    preview_id: str,
    source_name: str | None,
    skip_invalid: bool,
    skip_duplicates: bool,
) -> CommitResponse:
    csv_path, meta_path = _staging_paths(preview_id)
    if not csv_path.exists() or not meta_path.exists():
        raise ApiError("preview_expired", "预览已过期或不存在，请重新上传文件", 410)

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    data = csv_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != meta.get("checksum"):
        raise ApiError("preview_corrupted", "暂存文件校验失败，请重新上传", 409)

    frame, encoding, delimiter = read_dataframe(data)
    mapping, _unknown = detect_columns(list(frame.columns))
    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    if missing:
        raise ApiError(
            "missing_required_columns",
            "缺少必需字段，无法导入",
            422,
            [FIELD_LABELS[f] for f in missing],
        )

    rows = parse_rows(frame, mapping)
    if not rows:
        raise ApiError("csv_no_rows", "CSV 文件没有数据行", 422)
    mark_duplicates(rows, _load_db_keys(db, rows))

    invalid = [r for r in rows if r.status == "invalid"]
    duplicates = [r for r in rows if r.status == "duplicate"]
    to_import = [r for r in rows if r.status == "valid"]

    if invalid and not skip_invalid:
        raise ApiError(
            "invalid_rows_present",
            f"存在 {len(invalid)} 条异常数据，已按设置中止导入",
            409,
            {"invalid_rows": [r.row_number for r in invalid][:100]},
        )
    if duplicates and not skip_duplicates:
        raise ApiError(
            "duplicates_present",
            f"存在 {len(duplicates)} 条重复数据，已按设置中止导入",
            409,
            {"duplicate_rows": [r.row_number for r in duplicates][:100]},
        )

    default_source = source_name or meta.get("source_name") or settings.default_source_name
    batch = ImportBatch(
        filename=meta.get("filename") or "upload.csv",
        file_size=int(meta.get("size") or len(data)),
        file_checksum=meta.get("checksum"),
        source_name=default_source,
        status="processing",
        total_rows=len(rows),
    )
    db.add(batch)
    db.flush()

    inserted = 0
    try:
        for start in range(0, len(to_import), 500):
            chunk = to_import[start : start + 500]
            payload = [
                {
                    "issue_key": r.issue_key,
                    "issue_number": r.issue_number,
                    "source_type": "github_issue",
                    "source_name": r.source_name or default_source,
                    "repository": r.repository,
                    "title": r.title,
                    "body": r.body,
                    "state": r.state,
                    "author": r.author,
                    "url": r.url,
                    "labels": r.labels,
                    "comment_count": r.comment_count,
                    "issue_created_at": r.created_at,
                    "issue_updated_at": r.updated_at,
                    "raw_payload": r.raw,
                    "import_batch_id": batch.id,
                }
                for r in chunk
            ]
            statement = (
                pg_insert(FeedbackItem)
                .values(payload)
                .on_conflict_do_nothing(index_elements=["issue_key"])
                .returning(FeedbackItem.id)
            )
            inserted += len(db.execute(statement).fetchall())

        failed = len(invalid)
        skipped = len(duplicates) + (len(to_import) - inserted)
        batch.status = "completed"
        batch.imported_count = inserted
        batch.skipped_count = skipped
        batch.failed_count = failed
        batch.duplicate_count = len(duplicates)
        batch.warning_count = len([r for r in rows if r.warnings])
        batch.errors = [
            {"row": r.row_number, "issue_number": r.issue_number, "messages": r.errors}
            for r in invalid
        ][:500]
        batch.completed_at = datetime.now(timezone.utc)
        db.commit()
    except Exception:
        db.rollback()
        _record_failed_batch(meta, default_source, len(rows), len(invalid))
        raise

    csv_path.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)

    _ = (encoding, delimiter)
    message = (
        f"导入完成：新增 {inserted} 条，跳过 {skipped} 条，失败 {failed} 条。"
        if inserted
        else f"没有新增数据：跳过 {skipped} 条，失败 {failed} 条。"
    )
    return CommitResponse(
        batch=_batch_detail(batch),
        imported=inserted,
        skipped=skipped,
        failed=failed,
        message=message,
    )


def _record_failed_batch(
    meta: dict[str, Any], source_name: str, total_rows: int, failed_rows: int
) -> None:
    """Persist a failed batch in its own transaction after a rollback."""
    from app.db import SessionLocal

    session = SessionLocal()
    try:
        batch = ImportBatch(
            filename=meta.get("filename") or "upload.csv",
            file_size=int(meta.get("size") or 0),
            file_checksum=meta.get("checksum"),
            source_name=source_name,
            status="failed",
            total_rows=total_rows,
            imported_count=0,
            skipped_count=0,
            failed_count=failed_rows,
            errors=[{"message": "导入过程中发生异常，事务已回滚"}],
            completed_at=datetime.now(timezone.utc),
        )
        session.add(batch)
        session.commit()
    except Exception:  # pragma: no cover - never mask the original error
        session.rollback()
    finally:
        session.close()
