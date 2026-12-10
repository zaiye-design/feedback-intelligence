"""Pytest fixtures.

Tests run against a dedicated PostgreSQL database (``feedback_intelligence_release_pytest``)
created on the same isolated container. The development database is never touched.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.release_database import PYTEST_DATABASE, check_connection, checked_url  # noqa: E402

TEST_DB_NAME = PYTEST_DATABASE
test_url = checked_url(
    os.environ.get(
        "PYTEST_DATABASE_URL",
        "postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_pytest",
    ),
    (PYTEST_DATABASE,),
)
TEST_DB_URL = test_url.render_as_string(hide_password=False)
ADMIN_DB_URL = test_url.set(database="postgres")

# Must be set before app.config is imported anywhere.
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["APP_ENV"] = "test"
os.environ["STAGING_DIR"] = str(BACKEND_DIR / ".staging-test")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.llm.mock import MockProvider  # noqa: E402
from app.main import app  # noqa: E402

_default_provider_factory = None


def _recreate_test_database() -> None:
    admin = create_engine(ADMIN_DB_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        check_connection(conn, "postgres")
        conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :name AND pid <> pg_backend_pid()"
            ),
            {"name": TEST_DB_NAME},
        )
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}"'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    _recreate_test_database()
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, "head")
    yield
    engine = create_engine(TEST_DB_URL)
    engine.dispose()


@pytest.fixture()
def db_session(migrated_database):
    engine = create_engine(TEST_DB_URL)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    session = Session()
    try:
        yield session
    finally:
        session.rollback()
        session.execute(
            text(
                "TRUNCATE feedback_items, import_batches, analysis_runs,"
                " feedback_analyses, analysis_run_items, cluster_review_events,"
                " cluster_memberships, issue_clusters, cluster_runs,"
                " evaluation_events, human_evaluations, evaluation_cases,"
                " auto_evaluation_results, auto_evaluation_calibrations,"
                " auto_evaluation_runs, auto_calibration_batches,"
                " ai_provider_configs, insight_problem_members, insight_problems,"
                " insight_themes, insight_relations, insight_runs,"
                " impact_observations, priority_assessments"
                " RESTART IDENTITY CASCADE"
            )
        )
        session.commit()
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def provider_control(db_session):
    """Client whose provider factory can be swapped per test.

    Yields ``(client, set_provider)``. Background analysis tasks run in the
    TestClient thread and use the global SessionLocal, which points at the test
    database because ``DATABASE_URL`` is overridden above.
    """

    def override_get_db():
        yield db_session

    holder: dict[str, object] = {"factory": lambda: MockProvider()}

    app.dependency_overrides[get_db] = override_get_db
    app.state.provider_factory = lambda: holder["factory"]()
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client, lambda factory: holder.__setitem__("factory", factory)
    finally:
        app.dependency_overrides.clear()
        app.state.provider_factory = _default_provider_factory


@pytest.fixture()
def mock_client(provider_control):
    client, _ = provider_control
    return client


@pytest.fixture()
def session_factory(migrated_database):
    engine = create_engine(TEST_DB_URL)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    yield factory
    engine.dispose()


_ = Base
