"""CSV import tests: parsing, validation, dedupe, transactions and batches."""

from __future__ import annotations

from sqlalchemy import func, select

from app.models import FeedbackItem, ImportBatch
from tests.csv_fixtures import HEADERS, make_csv, upload, valid_rows


def commit(client, preview_id: str, **overrides):
    payload = {
        "preview_id": preview_id,
        "skip_invalid": True,
        "skip_duplicates": True,
        **overrides,
    }
    return client.post("/api/import/commit", json=payload)


def test_preview_detects_columns_and_rows(client):
    response = upload(client, make_csv(valid_rows()))
    assert response.status_code == 200
    body = response.json()
    assert body["encoding"] == "utf-8-sig"
    assert body["missing_required"] == []
    assert body["summary"]["total_rows"] == 3
    assert body["summary"]["valid_rows"] == 3
    assert body["summary"]["invalid_rows"] == 0
    mapping = {c["key"]: c["header"] for c in body["columns"]}
    assert mapping["issue_number"] == "Issue编号"
    assert mapping["title"] == "标题"
    assert mapping["body"] == "正文"
    assert body["can_commit"] is True
    assert len(body["rows"]) == 3


def test_commit_imports_rows_and_records_batch(client, db_session):
    preview = upload(client, make_csv(valid_rows())).json()
    response = commit(client, preview["preview_id"])
    assert response.status_code == 200
    body = response.json()
    assert body["imported"] == 3
    assert body["skipped"] == 0
    assert body["failed"] == 0
    assert body["batch"]["status"] == "completed"

    assert db_session.scalar(select(func.count()).select_from(FeedbackItem)) == 3
    assert db_session.scalar(select(func.count()).select_from(ImportBatch)) == 1

    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900001))
    assert item is not None
    assert item.title == "无法连接 Ollama 服务"
    assert item.body and "ECONNREFUSED" in item.body
    assert item.labels == ["bug", "连接"]
    assert item.comment_count == 3
    assert item.state == "open"
    assert item.url.endswith("/900001")
    assert item.issue_created_at is not None
    assert item.raw_payload["标题"] == "无法连接 Ollama 服务"


def test_reimport_is_idempotent(client, db_session):
    data = make_csv(valid_rows())
    first = commit(client, upload(client, data).json()["preview_id"])
    assert first.json()["imported"] == 3

    second_preview = upload(client, data).json()
    assert second_preview["summary"]["duplicate_in_database"] == 3
    assert second_preview["summary"]["valid_rows"] == 0
    assert second_preview["can_commit"] is False

    second = commit(client, second_preview["preview_id"])
    assert second.status_code == 200
    assert second.json()["imported"] == 0
    assert second.json()["skipped"] == 3
    assert db_session.scalar(select(func.count()).select_from(FeedbackItem)) == 3


def test_duplicate_within_file_keeps_first(client, db_session):
    rows = valid_rows()
    rows.append(list(rows[0]))
    preview = upload(client, make_csv(rows)).json()
    assert preview["summary"]["duplicate_in_file"] == 1

    result = commit(client, preview["preview_id"]).json()
    assert result["imported"] == 3
    assert result["skipped"] == 1
    assert db_session.scalar(select(func.count()).select_from(FeedbackItem)) == 3


def test_invalid_rows_are_reported_and_skipped(client, db_session):
    rows = [
        ["", "缺少编号", "正文", "open", "a", "", "0", "2024-01-01", "", ""],
        ["900010", "", "缺少标题", "open", "b", "", "0", "2024-01-01", "", ""],
        ["abc", "编号非法", "正文", "open", "c", "", "0", "2024-01-01", "", ""],
        ["900011", "日期异常", "正文", "open", "d", "", "0", "not-a-date", "", ""],
        ["900012", "正常行", "", "closed", "e", "", "", "", "", ""],
    ]
    preview = upload(client, make_csv(rows)).json()
    assert preview["summary"]["invalid_rows"] == 3
    assert preview["summary"]["valid_rows"] == 2
    assert {e["row_number"] for e in preview["errors"]} == {2, 3, 4}

    result = commit(client, preview["preview_id"]).json()
    assert result["imported"] == 2
    assert result["failed"] == 3
    assert result["batch"]["failed_count"] == 3

    date_row = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900011))
    assert date_row is not None
    assert date_row.issue_created_at is None
    assert db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900012)).body is None


def test_abort_when_invalid_rows_and_skip_invalid_false(client, db_session):
    rows = [["", "坏行", "", "", "", "", "", "", "", ""]]
    preview = upload(client, make_csv(rows)).json()
    response = commit(client, preview["preview_id"], skip_invalid=False)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_rows_present"
    assert db_session.scalar(select(func.count()).select_from(FeedbackItem)) == 0
    assert db_session.scalar(select(func.count()).select_from(ImportBatch)) == 0


def test_missing_required_column_blocks_commit(client):
    headers = ["标题", "正文"]
    data = make_csv([["只有标题", "正文"]], headers=headers)
    preview = upload(client, data).json()
    assert "issue_number" in preview["missing_required"]
    assert preview["can_commit"] is False

    response = commit(client, preview["preview_id"])
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "missing_required_columns"


def test_gbk_encoded_file_is_supported(client, db_session):
    data = make_csv(valid_rows(), encoding="gb18030")
    preview = upload(client, data).json()
    assert preview["encoding"] == "gb18030"
    assert preview["summary"]["valid_rows"] == 3
    result = commit(client, preview["preview_id"]).json()
    assert result["imported"] == 3
    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900003))
    assert item.title == "已关闭的旧问题"


def test_utf8_without_bom(client):
    preview = upload(client, make_csv(valid_rows(), encoding="utf-8")).json()
    assert preview["summary"]["valid_rows"] == 3


def test_header_aliases_english(client, db_session):
    headers = ["Number", "Title", "Body", "State", "Author", "Labels", "Comments", "Created", "Updated", "URL"]
    rows = [
        [
            "#900020",
            "English column test",
            "Body text",
            "CLOSED",
            "dave",
            "question, help",
            "2",
            "2024-06-01T08:00:00Z",
            "2024-06-02T08:00:00Z",
            "https://github.com/CherryHQ/cherry-studio/issues/900020",
        ]
    ]
    preview = upload(client, make_csv(rows, headers=headers)).json()
    assert preview["missing_required"] == []
    result = commit(client, preview["preview_id"]).json()
    assert result["imported"] == 1
    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900020))
    assert item.state == "closed"
    assert item.labels == ["question", "help"]
    assert item.issue_created_at.tzinfo is not None


def test_edge_cases_long_body_and_empty_fields(client, db_session):
    long_body = "长" * 250_000
    rows = [
        ["900030", "超长正文", long_body, "open", "", "", "", "", "", ""],
        ["900031", "空字段", "", "", "", "", "", "", "", ""],
    ]
    preview = upload(client, make_csv(rows)).json()
    warning_rows = {w["row_number"] for w in preview["warnings"]}
    assert 2 in warning_rows
    result = commit(client, preview["preview_id"]).json()
    assert result["imported"] == 2

    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900030))
    assert len(item.body) == 250_000
    empty = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900031))
    assert empty.body is None
    assert empty.labels == []
    assert empty.comment_count == 0
    assert empty.state == "unknown"


def test_excel_serial_date_and_bad_comment_count(client, db_session):
    rows = [
        ["900040", "Excel 日期", "正文", "open", "x", "", "many", "45292", "", ""],
    ]
    preview = upload(client, make_csv(rows)).json()
    assert preview["summary"]["valid_rows"] == 1
    commit(client, preview["preview_id"])
    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900040))
    assert item.comment_count == 0
    assert item.issue_created_at is not None
    assert item.issue_created_at.year == 2024


def test_unknown_headers_are_reported(client):
    headers = HEADERS + ["多余字段"]
    rows = valid_rows()
    preview = upload(client, make_csv(rows, headers=headers)).json()
    assert "多余字段" in preview["unknown_headers"]


def test_rejects_non_csv_file(client):
    response = client.post(
        "/api/import/preview",
        files={"file": ("data.json", b'{"a":1}', "application/json")},
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_file_type"


def test_rejects_empty_file(client):
    response = client.post("/api/import/preview", files={"file": ("empty.csv", b"", "text/csv")})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "empty_file"


def test_unknown_preview_id_returns_gone(client):
    response = commit(client, "0" * 32)
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "preview_expired"


def test_batch_history(client):
    for _ in range(2):
        preview = upload(client, make_csv(valid_rows())).json()
        commit(client, preview["preview_id"])

    response = client.get("/api/import/batches", params={"page": 1, "page_size": 10})
    assert response.status_code == 200
    body = response.json()
    assert body["pagination"]["total"] == 2
    assert body["items"][0]["imported_count"] in (0, 3)

    detail = client.get(f"/api/import/batches/{body['items'][0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["filename"] == "feedback.csv"


def test_import_health(client):
    response = client.get("/api/import/health")
    assert response.status_code == 200
    assert response.json()["staging_writable"] is True


def test_source_headers_body_author_comments_dates_are_mapped(client, db_session):
    """The real Cherry Studio export uses body_original / author_login / ... headers."""
    headers = [
        "Issue编号",
        "标题",
        "body_original",
        "author_login",
        "comments_count",
        "created_at_utc",
        "updated_at_utc",
        "labels",
        "state",
        "url",
    ]
    rows = [
        [
            "900101",
            "导出失败",
            "点击导出后应用直接报错，日志里出现 ECONNRESET。",
            "reporter-a",
            "7",
            "2026-11-29T09:18:35Z",
            "2026-11-29T11:42:25Z",
            "bug, provider",
            "open",
            "https://github.com/CherryHQ/cherry-studio/issues/900101",
        ],
        [
            "900102",
            "无评论的问题",
            "界面在切换主题时闪烁。",
            "reporter-b",
            "",
            "2026-11-30T01:02:03Z",
            "2026-11-30T02:03:04Z",
            "",
            "closed",
            "https://github.com/CherryHQ/cherry-studio/issues/900102",
        ],
    ]
    preview = upload(client, make_csv(rows, headers=headers)).json()
    mapping = {c["key"]: c["header"] for c in preview["columns"]}
    assert mapping["body"] == "body_original"
    assert mapping["author"] == "author_login"
    assert mapping["comment_count"] == "comments_count"
    assert mapping["created_at"] == "created_at_utc"

    assert commit(client, preview["preview_id"]).status_code == 200
    item = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900101))
    assert item.body and "ECONNRESET" in item.body
    assert item.author == "reporter-a"
    assert item.comment_count == 7
    assert item.issue_created_at is not None
    assert item.issue_updated_at is not None
    assert item.raw_payload["body_original"] == "点击导出后应用直接报错，日志里出现 ECONNRESET。"
    other = db_session.scalar(select(FeedbackItem).where(FeedbackItem.issue_number == 900102))
    assert other.comment_count == 0
    assert other.author == "reporter-b"
