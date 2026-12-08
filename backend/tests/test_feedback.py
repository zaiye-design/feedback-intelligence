"""Feedback list, filtering, detail and statistics tests."""

from __future__ import annotations

from sqlalchemy import select

from app.models import FeedbackItem
from tests.csv_fixtures import make_csv, upload, valid_rows


def seed(client, rows=None):
    preview = upload(client, make_csv(rows or valid_rows())).json()
    response = client.post("/api/import/commit", json={"preview_id": preview["preview_id"]})
    assert response.status_code == 200
    return response.json()


def test_list_pagination(client):
    seed(client)
    page1 = client.get("/api/feedback", params={"page": 1, "page_size": 2}).json()
    assert page1["pagination"]["total"] == 3
    assert page1["pagination"]["total_pages"] == 2
    assert len(page1["items"]) == 2

    page2 = client.get("/api/feedback", params={"page": 2, "page_size": 2}).json()
    assert len(page2["items"]) == 1
    assert {i["id"] for i in page1["items"]} & {i["id"] for i in page2["items"]} == set()


def test_title_and_body_search(client):
    seed(client)
    by_title = client.get("/api/feedback", params={"title": "Ollama"}).json()
    assert by_title["pagination"]["total"] == 1
    assert by_title["items"][0]["issue_number"] == 900001

    by_body = client.get("/api/feedback", params={"body": "ECONNREFUSED"}).json()
    assert by_body["pagination"]["total"] == 1

    by_keyword = client.get("/api/feedback", params={"keyword": "dark"}).json()
    assert by_keyword["pagination"]["total"] == 1

    none_found = client.get("/api/feedback", params={"title": "不存在的标题"}).json()
    assert none_found["pagination"]["total"] == 0


def test_state_and_source_filters(client):
    seed(client)
    opened = client.get("/api/feedback", params={"state": "open"}).json()
    assert opened["pagination"]["total"] == 2

    closed = client.get("/api/feedback", params={"state": "closed"}).json()
    assert closed["pagination"]["total"] == 1

    by_source = client.get("/api/feedback", params={"source": "Cherry Studio"}).json()
    assert by_source["pagination"]["total"] == 3

    missing = client.get("/api/feedback", params={"source": "Other"}).json()
    assert missing["pagination"]["total"] == 0


def test_label_filter(client):
    seed(client)
    bug = client.get("/api/feedback", params={"label": "bug"}).json()
    assert bug["pagination"]["total"] == 1

    two_any = client.get("/api/feedback", params={"label": "bug,ui"}).json()
    assert two_any["pagination"]["total"] == 2

    two_all = client.get("/api/feedback", params={"label": "bug,ui", "label_mode": "all"}).json()
    assert two_all["pagination"]["total"] == 0


def test_facets(client):
    seed(client)
    facets = client.get("/api/feedback").json()["facets"]
    states = {f["value"]: f["count"] for f in facets["states"]}
    assert states == {"open": 2, "closed": 1}
    labels = {f["value"] for f in facets["labels"]}
    assert {"bug", "enhancement", "ui", "连接"} <= labels


def test_detail_and_raw_payload(client):
    seed(client)
    listing = client.get("/api/feedback", params={"title": "Ollama"}).json()
    item_id = listing["items"][0]["id"]
    detail = client.get(f"/api/feedback/{item_id}").json()
    assert detail["issue_number"] == 900001
    assert detail["body"].startswith("配置本地 Ollama")
    assert detail["raw_payload"]["作者"] == "alice"
    assert detail["url"].startswith("https://github.com/")
    assert detail["comment_count"] == 3


def test_stats_overview(client):
    seed(client)
    stats = client.get("/api/stats/overview").json()
    assert stats["total_feedback"] == 3
    assert stats["imported_total"] == 3
    assert stats["open_issues"] == 2
    assert stats["closed_issues"] == 1
    assert stats["other_issues"] == 0
    assert stats["source_count"] == 1
    assert stats["by_source"][0] == {"source": "Cherry Studio", "count": 3}
    assert stats["label_total"] == 4
    assert stats["has_data"] is True
    assert len(stats["recent_feedback"]) == 3
    assert len(stats["recent_imports"]) == 1


def test_stats_empty_state(client):
    stats = client.get("/api/stats/overview").json()
    assert stats["total_feedback"] == 0
    assert stats["has_data"] is False
    assert stats["by_source"] == []
    assert stats["recent_feedback"] == []
    assert stats["recent_imports"] == []


def test_data_persists_in_new_connection(client, session_factory):
    seed(client)
    new_session = session_factory()
    try:
        count = len(new_session.scalars(select(FeedbackItem)).all())
    finally:
        new_session.close()
    assert count == 3


def test_sort_by_comments(client):
    seed(client)
    items = client.get("/api/feedback", params={"sort": "comments_desc"}).json()["items"]
    assert items[0]["comment_count"] == 3
