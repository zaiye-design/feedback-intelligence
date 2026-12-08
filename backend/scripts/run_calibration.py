"""Run the Stage 3.11 offline calibration batch (no model calls).

Usage:
    backend/.venv/Scripts/python.exe backend/scripts/run_calibration.py [--force]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.services.auto_calibration import batch_stats, create_batch  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="rebuild the batch for this method version")
    args = parser.parse_args()

    with SessionLocal() as db:
        batch, reused = create_batch(db, force=args.force)
        stats = batch_stats(db)

    print(f"batch #{batch.id} method={batch.method_version} reused={reused}")
    print(
        f"total={batch.total_count} evaluable={batch.evaluable_count} "
        f"partial={batch.partial_count} not_evaluable={batch.not_evaluable_count} "
        f"needs_review={batch.needs_review_count} changed={batch.changed_count}"
    )
    print(f"reason_codes={stats['reason_codes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
