"""Trigger a real automatic-evaluation batch and poll until it finishes."""

from __future__ import annotations

import json
import sys
import time

import httpx

BASE = "http://127.0.0.1:8103/api"


def main() -> int:
    with httpx.Client(timeout=60) as client:
        started = client.post(f"{BASE}/auto-evaluations/runs", json={})
        if started.status_code != 202:
            print("create failed", started.status_code, started.text)
            return 1
        run = started.json()
        print(json.dumps({k: run[k] for k in ("id", "status", "total_count", "judge_model")}, ensure_ascii=False))
        run_id = run["id"]
        deadline = time.time() + 60 * 30
        while time.time() < deadline:
            time.sleep(5)
            detail = client.get(f"{BASE}/auto-evaluations/runs/{run_id}").json()
            print(
                f"status={detail['status']} completed={detail['completed_count']} "
                f"failed={detail['failed_count']} tokens={detail['total_tokens']}",
                flush=True,
            )
            if detail["status"] not in ("queued", "running"):
                print(json.dumps(detail, ensure_ascii=False, indent=2)[:4000])
                return 0 if detail["status"] == "completed" else 2
    print("timeout")
    return 3


if __name__ == "__main__":
    sys.exit(main())
