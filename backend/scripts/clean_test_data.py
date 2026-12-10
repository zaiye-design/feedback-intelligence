"""Development helper: remove clearly-marked test data from the local database.

Usage:
    .venv/Scripts/python.exe scripts/clean_test_data.py [--dry-run]
    .venv/Scripts/python.exe scripts/clean_test_data.py --e2e-reset [--force]

Default mode deletes feedback rows imported from e2e/test fixtures
(issue numbers >= 950000) plus their batches, and drops orphan analysis runs.

``--e2e-reset`` additionally clears every analysis and clustering artifact so the
Playwright suite starts from a deterministic empty state. It refuses to run when
real feedback (issue numbers < 900000) is present unless ``--force`` is given,
because the reset also removes analysis and cluster history.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, exists, func, select  # noqa: E402

from app.config import get_settings
from app.release_database import E2E_DATABASE, RELEASE_DATABASES, check_connection, checked_url
from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    AnalysisRun,
    AnalysisRunItem,
    ClusterMembership,
    ClusterReviewEvent,
    ClusterRun,
    FeedbackAnalysis,
    FeedbackItem,
    ImportBatch,
    IssueCluster,
)

TEST_CONDITIONS = (FeedbackItem.issue_number >= 950000,)
E2E_CONDITIONS = (FeedbackItem.issue_number >= 900000,)


def _count(session, model) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def reset_e2e(session, force: bool) -> None:
    real_rows = int(
        session.scalar(
            select(func.count())
            .select_from(FeedbackItem)
            .where(FeedbackItem.issue_number < 900000)
        )
        or 0
    )
    if real_rows and not force:
        raise SystemExit(
            f"检测到 {real_rows} 条真实反馈（issue_number < 900000），"
            "E2E 重置会清空全部分析与聚类记录。确认可清空后追加 --force。"
        )
    session.execute(delete(ClusterReviewEvent))
    session.execute(delete(ClusterMembership))
    session.execute(delete(IssueCluster))
    session.execute(delete(ClusterRun))
    session.execute(delete(AnalysisRunItem))
    session.execute(delete(FeedbackAnalysis))
    session.execute(delete(AnalysisRun))
    session.execute(delete(FeedbackItem).where(*E2E_CONDITIONS))
    session.execute(delete(ImportBatch))
    session.commit()


def main(dry_run: bool = False, e2e_reset: bool = False, force: bool = False) -> None:
    allowed = (E2E_DATABASE,) if e2e_reset else RELEASE_DATABASES
    target = checked_url(get_settings().database_url, allowed)
    with SessionLocal() as session:
        check_connection(session.connection(), target.database)
        if e2e_reset:
            print(
                "e2e reset: clusters",
                _count(session, IssueCluster),
                "memberships",
                _count(session, ClusterMembership),
                "analyses",
                _count(session, FeedbackAnalysis),
                "feedback",
                _count(session, FeedbackItem),
            )
            if dry_run:
                return
            reset_e2e(session, force)
        else:
            rows = session.scalars(select(FeedbackItem).where(*TEST_CONDITIONS)).all()
            batches = session.scalars(
                select(ImportBatch).where(
                    (ImportBatch.filename.like("e2e-%"))
                    | (ImportBatch.filename.like("tmp_%"))
                    | (ImportBatch.filename.like("sample-%"))
                    | (ImportBatch.filename.like("demo-%"))
                )
            ).all()
            print(f"test feedback rows: {len(rows)}")
            print(f"test batches     : {len(batches)}")

            if dry_run:
                return

            session.execute(delete(FeedbackItem).where(*TEST_CONDITIONS))
            # 反馈删除后级联清空分析记录，这里再清理没有任何明细的任务，避免统计页残留
            session.execute(
                delete(AnalysisRun).where(
                    ~exists(select(1).where(AnalysisRunItem.run_id == AnalysisRun.id))
                )
            )
            # 测试反馈删除后，其聚类成员已级联删除；清掉没有任何成员的聚类，
            # 避免候选列表残留空组（真实聚类一定至少有一个成员）。
            session.execute(
                delete(IssueCluster).where(
                    ~exists(
                        select(1).where(ClusterMembership.cluster_id == IssueCluster.id)
                    )
                )
            )
            for batch in batches:
                session.delete(batch)
            session.commit()

        remaining_feedback = _count(session, FeedbackItem)
        remaining_batches = _count(session, ImportBatch)
        remaining_runs = _count(session, AnalysisRun)
        print(
            f"remaining feedback: {remaining_feedback}, batches: {remaining_batches}, "
            f"analysis runs: {remaining_runs}, clusters: {_count(session, IssueCluster)}"
        )


if __name__ == "__main__":
    main(
        dry_run="--dry-run" in sys.argv,
        e2e_reset="--e2e-reset" in sys.argv,
        force="--force" in sys.argv,
    )
