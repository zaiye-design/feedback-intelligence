"""Migration and schema integrity tests."""

from __future__ import annotations

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from tests.conftest import BACKEND_DIR, TEST_DB_URL


def test_alembic_at_head():
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    script = ScriptDirectory.from_config(config)
    head = script.get_current_head()

    engine = create_engine(TEST_DB_URL)
    with engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    engine.dispose()
    assert current == head == "0013_final_fix"


def test_migration_is_repeatable():
    """Running upgrade head again is a no-op and keeps the schema intact."""
    from alembic import command

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_engine(TEST_DB_URL)
    with engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
        tables = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            )
        }
    engine.dispose()
    assert current == "0013_final_fix"
    assert {
        "feedback_items",
        "import_batches",
        "analysis_runs",
        "feedback_analyses",
        "cluster_runs",
        "issue_clusters",
        "cluster_memberships",
        "cluster_review_events",
        "ai_provider_configs",
        "auto_evaluation_runs",
        "auto_evaluation_results",
        "auto_calibration_batches",
        "auto_evaluation_calibrations",
        "insight_runs",
        "insight_problems",
        "insight_problem_members",
        "insight_themes",
        "insight_relations",
    } <= tables


def test_expected_tables_and_columns():
    engine = create_engine(TEST_DB_URL)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {
        "feedback_items",
        "import_batches",
        "analysis_runs",
        "feedback_analyses",
        "analysis_run_items",
        "cluster_runs",
        "issue_clusters",
        "cluster_memberships",
        "cluster_review_events",
        "ai_provider_configs",
        "auto_evaluation_runs",
        "auto_evaluation_results",
        "auto_calibration_batches",
        "auto_evaluation_calibrations",
        "alembic_version",
    } <= tables

    auto_columns = {c["name"] for c in inspector.get_columns("auto_evaluation_results")}
    assert {"run_id", "analysis_id", "dimensions", "rule_findings", "needs_human_review"} <= auto_columns

    calibration_columns = {
        c["name"] for c in inspector.get_columns("auto_evaluation_calibrations")
    }
    assert {
        "result_id",
        "method_version",
        "dimensions",
        "evaluability",
        "reason_codes",
        "evidence_metrics",
        "subtype_normalized",
    } <= calibration_columns

    batch_columns = {c["name"] for c in inspector.get_columns("auto_calibration_batches")}
    assert {"superseded_by_batch_id", "error_message", "method_version"} <= batch_columns

    priority_columns = {c["name"] for c in inspector.get_columns("priority_assessments")}
    assert {
        "priority_level",
        "priority_level_high",
        "priority_tentative",
        "score",
        "score_low",
        "score_high",
        "dimensions",
        "rationale",
        "missing_dimensions",
    } <= priority_columns
    run_insight_columns = {c["name"] for c in inspector.get_columns("insight_runs")}
    assert {"superseded_by_run_id", "method_version", "totals"} <= run_insight_columns

    columns = {c["name"] for c in inspector.get_columns("feedback_items")}
    for column in (
        "id",
        "issue_key",
        "issue_number",
        "title",
        "body",
        "state",
        "author",
        "url",
        "labels",
        "comment_count",
        "raw_payload",
        "issue_created_at",
        "issue_updated_at",
        "created_at",
        "updated_at",
        "import_batch_id",
    ):
        assert column in columns

    batch_columns = {c["name"] for c in inspector.get_columns("import_batches")}
    for column in (
        "id",
        "filename",
        "status",
        "total_rows",
        "imported_count",
        "skipped_count",
        "failed_count",
        "errors",
        "created_at",
        "completed_at",
    ):
        assert column in batch_columns

    run_columns = {c["name"] for c in inspector.get_columns("analysis_runs")}
    for column in (
        "id",
        "status",
        "total_count",
        "completed_count",
        "failed_count",
        "provider",
        "model",
        "started_at",
        "finished_at",
        "created_at",
    ):
        assert column in run_columns

    analysis_columns = {c["name"] for c in inspector.get_columns("feedback_analyses")}
    for column in (
        "id",
        "feedback_id",
        "analysis_run_id",
        "prompt_version",
        "model",
        "analysis_status",
        "feedback_type",
        "structured_result",
        "raw_model_output",
        "evidence_validation_status",
        "review_status",
        "reviewed_result",
        "error_message",
        "created_at",
        "updated_at",
    ):
        assert column in analysis_columns

    item_columns = {c["name"] for c in inspector.get_columns("analysis_run_items")}
    for column in ("id", "run_id", "feedback_id", "analysis_id", "status", "attempts"):
        assert column in item_columns

    run_indexes = {c["name"] for c in inspector.get_indexes("feedback_analyses")}
    assert "ix_feedback_analyses_feedback_created" in run_indexes

    cluster_run_columns = {c["name"] for c in inspector.get_columns("cluster_runs")}
    for column in (
        "id",
        "status",
        "total_items",
        "processed_items",
        "candidate_count",
        "algorithm",
        "algorithm_version",
        "parameters",
        "error_message",
        "idempotency_key",
        "created_at",
        "started_at",
        "finished_at",
    ):
        assert column in cluster_run_columns

    cluster_columns = {c["name"] for c in inspector.get_columns("issue_clusters")}
    for column in (
        "id",
        "name",
        "summary",
        "status",
        "generation_method",
        "algorithm_version",
        "cluster_run_id",
        "feedback_type",
        "member_count",
        "feedback_count",
        "avg_similarity",
        "doubts",
        "created_at",
        "updated_at",
    ):
        assert column in cluster_columns

    ai_config_columns = {c["name"] for c in inspector.get_columns("ai_provider_configs")}
    for column in (
        "id",
        "provider",
        "base_url",
        "model",
        "encrypted_api_key",
        "key_scheme",
        "key_masked",
        "timeout_seconds",
        "max_retries",
        "is_enabled",
        "last_test_ok",
        "last_test_at",
        "created_at",
        "updated_at",
    ):
        assert column in ai_config_columns

    membership_columns = {c["name"] for c in inspector.get_columns("cluster_memberships")}
    for column in (
        "id",
        "cluster_id",
        "feedback_id",
        "analysis_id",
        "problem_unit_index",
        "similarity_score",
        "relationship_type",
        "membership_status",
        "evidence",
        "unit_snapshot",
        "created_at",
        "updated_at",
    ):
        assert column in membership_columns

    event_columns = {c["name"] for c in inspector.get_columns("cluster_review_events")}
    for column in (
        "id",
        "cluster_id",
        "action",
        "before_state",
        "after_state",
        "reason",
        "created_at",
    ):
        assert column in event_columns

    with engine.connect() as conn:
        cluster_indexes = {
            row[0]
            for row in conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE tablename = 'cluster_memberships'")
            )
        }
    assert "ix_cluster_memberships_cluster" in cluster_indexes
    assert "ix_cluster_memberships_feedback" in cluster_indexes
    assert "uq_confirmed_membership_unit" in cluster_indexes
    engine.dispose()


def test_unique_issue_constraint():
    engine = create_engine(TEST_DB_URL)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE feedback_items, import_batches RESTART IDENTITY CASCADE"))
        conn.execute(
            text(
                "INSERT INTO feedback_items (issue_key, issue_number, title, state, labels, raw_payload)"
                " VALUES ('github_issue:990001', 990001, 't', 'open', '[]', '{}')"
            )
        )

    raised = False
    with engine.connect() as conn:
        try:
            with conn.begin_nested():
                conn.execute(
                    text(
                        "INSERT INTO feedback_items (issue_key, issue_number, title, state, labels, raw_payload)"
                        " VALUES ('github_issue:990001', 990001, 't2', 'open', '[]', '{}')"
                    )
                )
        except Exception:  # noqa: BLE001 - expected unique violation
            raised = True
    assert raised is True

    with engine.begin() as conn:
        conn.execute(text("TRUNCATE feedback_items, import_batches RESTART IDENTITY CASCADE"))
    engine.dispose()


def test_pg_trgm_extension_and_indexes():
    engine = create_engine(TEST_DB_URL)
    with engine.connect() as conn:
        ext = conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'pg_trgm'")).scalar()
        assert ext == "pg_trgm"
        indexes = {
            row[0]
            for row in conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE tablename = 'feedback_items'")
            )
        }
    engine.dispose()
    assert "ix_feedback_items_title_trgm" in indexes
    assert "ix_feedback_items_labels_gin" in indexes
