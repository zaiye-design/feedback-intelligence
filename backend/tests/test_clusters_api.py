"""API tests for Stage 3 clustering (run, review, merge/split, members, stats)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models import ClusterMembership, ClusterRun, IssueCluster
from app.services import clustering
from tests.stage3_helpers import seed_analyzed_feedback, unit


@pytest.fixture()
def dataset(db_session):
    """Seven analysed issues plus one without analysis."""

    created = {}

    def add(issue_number: int, title: str, body: str, units=None, **kwargs):
        feedback, analysis = seed_analyzed_feedback(
            db_session,
            issue_number,
            title=title,
            body=body,
            units=units or [unit(title)],
            **kwargs,
        )
        created[issue_number] = (feedback, analysis)
        return feedback, analysis

    add(
        1001,
        "无法连接本地 Ollama 服务",
        "无法连接本地 Ollama 服务，提示连接失败。",
        [unit("本地模型连接失败")],
    )
    add(
        1002,
        "Ollama 一直连不上",
        "无法连接本地 Ollama 服务，一直提示连接失败。",
        [unit("本地模型连接失败")],
    )
    add(
        1003,
        "导出 Markdown 乱码",
        "导出 Markdown 时中文乱码，无法正常阅读。",
        [unit("Markdown 导出中文乱码")],
    )
    add(
        1004,
        "Markdown 导出中文乱码",
        "导出 Markdown 时出现中文乱码，影响使用。",
        [unit("Markdown 导出中文乱码")],
    )
    add(1005, "启动白屏", "升级到 1.2.0 后启动白屏，无法进入主界面。", [unit("启动白屏")])
    add(
        1006,
        "Ollama 连接失败（重复反馈）",
        "无法连接本地 Ollama 服务，提示连接失败。",
        [unit("本地模型连接失败")],
    )
    add(
        1008,
        "界面卡顿且导出失败",
        "切换话题时明显卡顿。另外导出 Markdown 会直接报错。",
        [unit("切换话题卡顿"), unit("Markdown 导出报错")],
    )

    # Feedback without any AI analysis: must be counted as skipped, never
    # silently invented into a cluster.
    from app.models import FeedbackItem

    feedback = FeedbackItem(
        issue_key="github_issue:1007",
        issue_number=1007,
        source_type="github_issue",
        source_name="Cherry Studio",
        title="没有分析结果的反馈",
        body="这条反馈还没有运行 Stage 2 分析。",
        state="open",
        labels=[],
    )
    db_session.add(feedback)
    db_session.commit()
    created[1007] = (feedback, None)
    return created


def start_run(client, **payload):
    response = client.post("/api/clusters/runs", json=payload)
    assert response.status_code == 202, response.text
    body = response.json()
    run_id = body["run"]["id"]
    detail = client.get(f"/api/clusters/runs/{run_id}").json()
    return run_id, detail


def candidate_clusters(client, **params):
    query = {"status": "proposed", **params}
    response = client.get("/api/clusters", params=query)
    assert response.status_code == 200, response.text
    return response.json()


def find_cluster_with(db_session, issue_numbers: set[int], status: str | None = None):
    clusters = db_session.scalars(select(IssueCluster)).all()
    for cluster in clusters:
        if status and cluster.status != status:
            continue
        members = db_session.scalars(
            select(ClusterMembership).where(
                ClusterMembership.cluster_id == cluster.id,
                ClusterMembership.membership_status != "removed",
            )
        ).all()
        if issue_numbers <= {member.feedback_id for member in members}:
            return cluster
    raise AssertionError(f"cluster with feedback ids {issue_numbers} not found")


def feedback_id(db_session, issue_number: int) -> int:
    from app.models import FeedbackItem

    return db_session.scalar(select(FeedbackItem.id).where(FeedbackItem.issue_number == issue_number))


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


def test_create_run_and_read_progress(client, db_session, dataset):
    run_id, detail = start_run(client)

    assert detail["status"] == "completed"
    assert detail["algorithm"] == "tfidf_char_ngram"
    assert detail["algorithm_version"] == "stage3-v1"
    assert detail["total_items"] >= 7
    assert detail["processed_items"] == detail["total_items"]
    assert detail["candidate_count"] >= 2
    assert detail["progress"] == 1.0
    assert detail["parameters"]["threshold"] == clustering.DEFAULT_THRESHOLD
    assert detail["parameters"]["skipped_unanalyzed_feedbacks"] == 1
    assert detail["parameters"]["diagnostics"]["threshold"] == clustering.DEFAULT_THRESHOLD
    assert detail["started_at"] and detail["finished_at"]


def test_duplicate_detection_creates_exact_duplicate_cluster(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(
        db_session,
        {dataset[1001][0].id, dataset[1006][0].id},
        status="proposed",
    )

    response = client.get(f"/api/clusters/{cluster.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "proposed"
    exact_members = [
        member for member in body["members"] if member["relationship_type"] == "exact_duplicate"
    ]
    assert len(exact_members) == 2
    assert all(member["similarity_score"] == 1.0 for member in exact_members)
    assert {member["issue_number"] for member in exact_members} == {1001, 1006}
    assert "same_problem" in {member["relationship_type"] for member in body["members"]}
    # the paraphrased member is attached with an algorithmic score below 1.0
    assert all(
        member["similarity_score"] < 1.0
        for member in body["members"]
        if member["relationship_type"] == "same_problem"
    )
    # raw bodies stay traceable and untouched
    assert all(
        member["body"] == "无法连接本地 Ollama 服务，提示连接失败。" for member in exact_members
    )


def test_run_idempotency_key_reuses_existing_run(client, db_session, dataset):
    first = client.post("/api/clusters/runs", json={"idempotency_key": "demo-key"})
    assert first.status_code == 202
    second = client.post("/api/clusters/runs", json={"idempotency_key": "demo-key"})
    assert second.status_code == 202
    assert second.json()["reused"] is True
    assert second.json()["run"]["id"] == first.json()["run"]["id"]


def test_run_rejected_while_another_is_running(client, db_session):
    db_session.add(ClusterRun(status="queued", algorithm="tfidf_char_ngram", algorithm_version="stage3-v1"))
    db_session.commit()
    response = client.post("/api/clusters/runs", json={})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cluster_run_in_progress"


def test_retry_failed_run_creates_new_run(client, db_session, dataset):
    failed = ClusterRun(
        status="failed",
        algorithm="tfidf_char_ngram",
        algorithm_version="stage3-v1",
        parameters={"threshold": clustering.DEFAULT_THRESHOLD},
        error_message="boom",
    )
    db_session.add(failed)
    db_session.commit()

    response = client.post(f"/api/clusters/runs/{failed.id}/retry")
    assert response.status_code == 202
    new_run = response.json()["run"]
    assert new_run["id"] != failed.id
    assert client.get(f"/api/clusters/runs/{new_run['id']}").json()["status"] == "completed"
    assert client.get(f"/api/clusters/runs/{failed.id}").json()["status"] == "failed"


def test_empty_dataset_produces_no_candidates(client, db_session):
    _, detail = start_run(client)
    assert detail["status"] == "completed"
    assert detail["candidate_count"] == 0
    stats = client.get("/api/clusters/stats").json()
    assert stats["total_clusters"] == 0


def test_run_validation(client):
    assert client.post("/api/clusters/runs", json={"threshold": 0.99}).status_code == 422
    assert client.post("/api/clusters/runs", json={"min_cluster_size": 99}).status_code == 422
    assert client.get("/api/clusters/9999").status_code == 404


# ---------------------------------------------------------------------------
# Listing + stats
# ---------------------------------------------------------------------------


def test_candidate_list_filters_search_and_sort(client, db_session, dataset):
    start_run(client)

    listing = candidate_clusters(client, sort="size_desc")
    assert listing["pagination"]["total"] >= 2
    assert listing["items"]
    assert listing["items"][0]["member_count"] >= listing["items"][-1]["member_count"]
    assert listing["facets"]["feedback_types"]

    search = candidate_clusters(client, search="Markdown")
    assert all("markdown" in (item["name"] + item["summary"]).lower() for item in search["items"])

    types = candidate_clusters(client, feedback_type="Bug")
    assert isinstance(types["items"], list)

    assert client.get("/api/clusters", params={"sort": "bogus"}).status_code == 422
    assert client.get("/api/clusters", params={"status": "bogus"}).status_code == 422


def test_stats_come_from_database(client, db_session, dataset):
    start_run(client)
    stats = client.get("/api/clusters/stats").json()

    assert stats["proposed_clusters"] >= 2
    assert stats["confirmed_clusters"] == 0
    assert stats["issues_involved"] >= 4
    assert stats["duplicate_feedback_groups"] >= 1
    assert stats["exact_duplicate_members"] >= 2
    assert stats["last_run"]["status"] == "completed"
    assert stats["recent_runs"]
    assert {row["value"] for row in stats["status_distribution"]} == {"proposed"}


# ---------------------------------------------------------------------------
# Review
# ---------------------------------------------------------------------------


def test_confirm_and_reject_clusters(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})

    confirmed = client.post(f"/api/clusters/{cluster.id}/review", json={"action": "confirm"}).json()
    assert confirmed["status"] == "confirmed"
    assert {member["membership_status"] for member in confirmed["members"]} == {"confirmed"}

    other = client.get("/api/clusters", params={"status": "proposed"}).json()["items"][0]
    rejected = client.post(f"/api/clusters/{other['id']}/review", json={"action": "reject", "reason": "不同问题"}).json()
    assert rejected["status"] == "rejected"

    stats = client.get("/api/clusters/stats").json()
    assert stats["confirmed_clusters"] == 1
    assert stats["rejected_clusters"] == 1


def test_confirm_requires_members_and_valid_state(client, db_session):
    cluster = IssueCluster(
        name="空聚类", status="proposed", generation_method="manual", algorithm_version="stage3-v1"
    )
    db_session.add(cluster)
    db_session.commit()

    response = client.post(f"/api/clusters/{cluster.id}/review", json={"action": "confirm"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "empty_cluster"


def test_confirmed_unit_cannot_join_second_confirmed_cluster(client, db_session, dataset):
    start_run(client)
    first = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    assert client.post(f"/api/clusters/{first.id}/review", json={"action": "confirm"}).status_code == 200

    other = IssueCluster(name="人工聚类", status="proposed", generation_method="manual", algorithm_version="stage3-v1")
    db_session.add(other)
    db_session.commit()

    feedback = dataset[1001][0]
    analysis = dataset[1001][1]
    response = client.post(
        f"/api/clusters/{other.id}/members",
        json={"feedback_id": feedback.id, "analysis_id": analysis.id, "problem_unit_index": 0},
    )
    assert response.status_code == 200

    conflict = client.post(f"/api/clusters/{other.id}/review", json={"action": "confirm"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "membership_conflict"
    assert conflict.json()["error"]["details"]["conflicts"]


def test_rename_cluster_and_history(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})

    response = client.patch(
        f"/api/clusters/{cluster.id}",
        json={"name": "Ollama 连接失败（重复提交）", "summary": "同一问题被重复反馈。"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Ollama 连接失败（重复提交）"

    events = client.get(f"/api/clusters/{cluster.id}/events").json()["items"]
    assert any(event["action"] == "rename" for event in events)
    assert events[0]["after_state"]["name"] == "Ollama 连接失败（重复提交）"

    assert client.patch(f"/api/clusters/{cluster.id}", json={}).status_code == 422


# ---------------------------------------------------------------------------
# Merge / split
# ---------------------------------------------------------------------------


def test_merge_clusters_moves_members_and_archives_source(client, db_session, dataset):
    start_run(client)
    first = find_cluster_with(db_session, {dataset[1003][0].id, dataset[1004][0].id})
    target = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})

    response = client.post(
        "/api/clusters/merge",
        json={"source_ids": [first.id], "target_id": target.id, "reason": "合并测试"},
    )
    assert response.status_code == 200, response.text
    merged = response.json()
    assert {member["issue_number"] for member in merged["members"]} >= {1001, 1006, 1003, 1004}

    source = client.get(f"/api/clusters/{first.id}").json()
    assert source["status"] == "archived"
    events = client.get(f"/api/clusters/{target.id}/events").json()["items"]
    assert any(event["action"] == "merge_in" for event in events)


def test_split_cluster_moves_selected_members(client, db_session, dataset):
    start_run(client)
    source = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    detail = client.get(f"/api/clusters/{source.id}").json()
    membership_ids = [member["id"] for member in detail["members"]]
    moved = membership_ids[: len(membership_ids) - 1]

    response = client.post(
        f"/api/clusters/{source.id}/split",
        json={"membership_ids": moved, "name": "拆分出的问题"},
    )
    assert response.status_code == 200, response.text
    new_cluster = response.json()
    assert new_cluster["status"] == "proposed"
    assert new_cluster["generation_method"] == "manual_split"
    assert len(new_cluster["members"]) == len(moved)
    assert {member["id"] for member in new_cluster["members"]} == set(moved)

    remaining = client.get(f"/api/clusters/{source.id}").json()
    assert len(remaining["members"]) == 1
    assert remaining["members"][0]["id"] not in moved


def test_split_requires_remaining_member(client, db_session, dataset):
    start_run(client)
    source = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    detail = client.get(f"/api/clusters/{source.id}").json()
    ids = [member["id"] for member in detail["members"]]

    response = client.post(f"/api/clusters/{source.id}/split", json={"membership_ids": ids})
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Membership operations
# ---------------------------------------------------------------------------


def test_add_remove_and_duplicate_member(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    feedback, analysis = dataset[1005]

    added = client.post(
        f"/api/clusters/{cluster.id}/members",
        json={"feedback_id": feedback.id, "analysis_id": analysis.id, "problem_unit_index": 0},
    )
    assert added.status_code == 200, added.text
    membership = next(
        member for member in added.json()["members"] if member["issue_number"] == 1005
    )

    duplicate = client.post(
        f"/api/clusters/{cluster.id}/members",
        json={"feedback_id": feedback.id, "analysis_id": analysis.id, "problem_unit_index": 0},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_membership"

    removed = client.delete(f"/api/clusters/{cluster.id}/members/{membership['id']}")
    assert removed.status_code == 200
    assert all(member["id"] != membership["id"] for member in removed.json()["members"])

    again = client.delete(f"/api/clusters/{cluster.id}/members/{membership['id']}")
    assert again.status_code == 409


def test_add_member_requires_successful_analysis(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    feedback, _ = dataset[1007]

    response = client.post(
        f"/api/clusters/{cluster.id}/members",
        json={"feedback_id": feedback.id, "problem_unit_index": 0},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "analysis_not_found"


def test_move_member_between_clusters(client, db_session, dataset):
    start_run(client)
    source = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    target = find_cluster_with(db_session, {dataset[1003][0].id, dataset[1004][0].id})
    detail = client.get(f"/api/clusters/{source.id}").json()
    membership_id = detail["members"][0]["id"]

    response = client.post(
        f"/api/clusters/{source.id}/members/{membership_id}/move",
        json={"target_cluster_id": target.id},
    )
    assert response.status_code == 200, response.text
    assert response.json()["id"] == target.id

    events = client.get(f"/api/clusters/{target.id}/events").json()["items"]
    assert any(event["action"] == "move_in" for event in events)
    source_events = client.get(f"/api/clusters/{source.id}/events").json()["items"]
    assert any(event["action"] == "move_out" for event in source_events)


def test_events_are_ordered_and_traceable(client, db_session, dataset):
    start_run(client)
    cluster = find_cluster_with(db_session, {dataset[1001][0].id, dataset[1006][0].id})
    client.patch(f"/api/clusters/{cluster.id}", json={"name": "改名"})
    client.post(f"/api/clusters/{cluster.id}/review", json={"action": "reject", "reason": "重复"})

    events = client.get(f"/api/clusters/{cluster.id}/events").json()["items"]
    actions = [event["action"] for event in events]
    assert actions[0] == "reject"
    assert "rename" in actions
    assert all("created_at" in event for event in events)
