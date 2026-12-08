from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

BASE = "http://127.0.0.1:8103/api"
CSV = Path(__file__).resolve().parents[2] / "frontend/e2e/fixtures/e2e-feedback.csv"

client = httpx.Client(base_url=BASE, timeout=60.0)

print("health:", client.get("/health").json())

with CSV.open("rb") as handle:
    preview = client.post(
        "/import/preview",
        files={"file": (CSV.name, handle, "text/csv")},
        data={"source_name": "Cherry Studio"},
    )
preview.raise_for_status()
preview_body = preview.json()
print("preview:", preview_body["summary"])
assert preview_body["summary"]["valid_rows"] == 8, preview_body["summary"]

commit = client.post(
    "/import/commit",
    json={
        "preview_id": preview_body["preview_id"],
        "source_name": "Cherry Studio",
        "skip_invalid": True,
        "skip_duplicates": True,
    },
)
commit.raise_for_status()
print("commit:", commit.json()["imported"], commit.json()["skipped"], commit.json()["failed"])

items = client.get("/feedback", params={"page_size": 100}).json()["items"]
ids = [item["id"] for item in items][:4]
print("feedback ids:", ids)

run = client.post("/analysis/runs", json={"feedback_ids": ids})
run.raise_for_status()
run_body = run.json()
print("run created:", run_body["id"], run_body["status"], run_body["total_count"])

run_id = run_body["id"]
for _ in range(40):
    detail = client.get(f"/analysis/runs/{run_id}").json()
    if detail["status"] not in {"queued", "running"}:
        break
    time.sleep(0.5)
print("run finished:", detail["status"], detail["completed_count"], detail["failed_count"], "progress", detail["progress"])

latest = client.get(f"/feedback/{ids[0]}/analysis").json()
print("latest analysis:", latest["id"], latest["feedback_type"], latest["evidence_validation_status"], latest["review_status"])
print("core:", latest["core_problem"])
print("units:", len(latest["effective_result"]["problem_units"]), "quotes:", len(latest["effective_result"]["evidence_quotes"]))
print("root causes:", [c["category"] for c in latest["effective_result"]["root_causes"]])

modify = client.post(
    f"/analyses/{latest['id']}/review",
    json={"action": "modify", "note": "人工复核：修正核心问题表述", "reviewed_result": {**latest["effective_result"], "core_problem": latest["core_problem"] + "（人工修正）"}},
)
modify.raise_for_status()
print("review modify:", modify.json()["review_status"], "| effective core:", modify.json()["effective_result"]["core_problem"])

reject_target = client.get("/feedback", params={"page_size": 100}).json()["items"][1]["id"]
run2 = client.post(f"/feedback/{reject_target}/analyze").json()
time.sleep(1.0)
print("second run:", run2["id"])
print("history:", [row["id"] for row in client.get(f"/feedback/{reject_target}/analyses").json()["items"]])

stats = client.get("/stats/overview").json()
print("stats analyzed/pending/failed:", stats["analyzed_feedback"], stats["pending_review"], stats["failed_analyses"])
print("analysis filter:", client.get("/feedback", params={"analysis_status": "pending"}).json()["pagination"]["total"])
