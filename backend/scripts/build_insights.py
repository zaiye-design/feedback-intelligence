import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal
from app.services import insights

with SessionLocal() as db:
    run, reused = insights.generate(db, force=True)
    print("run", run.id, "reused", reused, "sample", run.sample_size)
    print(json.dumps(run.totals, ensure_ascii=False, indent=2))
    for problem in insights.report_payload(db, run)["problems"]:
        print(
            problem["rank"],
            problem["tier"],
            problem["score"],
            problem["issue_count"],
            problem["status"],
            problem["module"],
            problem["name"][:50],
        )
