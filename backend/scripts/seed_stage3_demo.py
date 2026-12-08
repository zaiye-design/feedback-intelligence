"""Load the Stage 3 demo dataset: import CSV, run mock AI analysis, run clustering.

Usage:
    backend/.venv/Scripts/python.exe scripts/seed_stage3_demo.py

The dataset is explicitly labelled test data (issues 96xxxx). It exists only to
exercise the clustering pipeline; it must never be reported as real feedback.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8103/api"
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "frontend" / "e2e" / "fixtures" / "e2e-stage3.csv"


def poll_run(client: httpx.Client, run_id: int, path: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        response = client.get(f"{BASE}/{path}/{run_id}")
        response.raise_for_status()
        run = response.json()
        if run["status"] not in {"queued", "running"}:
            return run
        time.sleep(0.4)
    raise TimeoutError(f"run {run_id} did not finish")


def main() -> int:
    if not FIXTURE.exists():
        print(f"missing fixture: {FIXTURE}", file=sys.stderr)
        return 1

    with httpx.Client(timeout=30) as client:
        with FIXTURE.open("rb") as handle:
            preview = client.post(
                f"{BASE}/import/preview",
                files={"file": (FIXTURE.name, handle, "text/csv")},
                data={"source_name": "Cherry Studio"},
            )
        preview.raise_for_status()
        data = preview.json()
        print(
            f"preview: total={data['summary']['total_rows']} valid={data['summary']['valid_rows']} "
            f"dups={data['summary']['duplicate_in_database']}"
        )
        if data["summary"]["valid_rows"] == 0:
            print("already imported, continuing with existing rows")
        else:
            commit = client.post(
                f"{BASE}/import/commit",
                json={
                    "preview_id": data["preview_id"],
                    "skip_invalid": True,
                    "skip_duplicates": True,
                },
            )
            commit.raise_for_status()
            print("commit:", commit.json()["message"])

        listing = client.get(f"{BASE}/feedback", params={"page_size": 50}).json()
        ids = [item["id"] for item in listing["items"]]
        print(f"feedback ids: {ids}")

        run = client.post(
            f"{BASE}/analysis/runs",
            json={"feedback_ids": ids, "skip_analyzed": False},
        )
        if run.status_code == 409:
            print("analysis already running:", run.json())
        else:
            run.raise_for_status()
            analysis_run = poll_run(client, run.json()["id"], "analysis/runs")
            print(
                f"analysis run {analysis_run['id']}: {analysis_run['status']} "
                f"ok={analysis_run['completed_count']} failed={analysis_run['failed_count']}"
            )

        cluster = client.post(
            f"{BASE}/clusters/runs",
            json={"threshold": 0.62, "min_cluster_size": 2, "archive_existing": True},
        )
        cluster.raise_for_status()
        cluster_run = poll_run(client, cluster.json()["run"]["id"], "clusters/runs")
        print(
            f"cluster run {cluster_run['id']}: {cluster_run['status']} "
            f"items={cluster_run['processed_items']} candidates={cluster_run['candidate_count']}"
        )
        params = cluster_run["parameters"] or {}
        print("diagnostics:", params.get("diagnostics"))

        clusters = client.get(f"{BASE}/clusters", params={"page_size": 50}).json()
        for item in clusters["items"]:
            issues = ", ".join(f"#{issue['issue_number']}" for issue in item["sample_issues"])
            print(
                f"  [{item['status']}] #{item['id']} {item['name']} "
                f"members={item['member_count']} avg={item['avg_similarity']} issues={issues}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
