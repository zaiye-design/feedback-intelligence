"""Validate the target of release-only database maintenance before writing."""
from sqlalchemy import text
from sqlalchemy.engine import Connection, URL, make_url

CLUSTER = "feedback_intelligence_release"
DEV_DATABASE = "feedback_intelligence_release_dev"
PYTEST_DATABASE = "feedback_intelligence_release_pytest"
E2E_DATABASE = "feedback_intelligence_release_e2e"
RELEASE_DATABASES = (DEV_DATABASE, PYTEST_DATABASE, E2E_DATABASE)


def checked_url(value: str, allowed: tuple[str, ...]) -> URL:
    url = make_url(value)
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg2"}
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or url.port in (None, 5434)
        or url.database not in allowed
        or url.query
    ):
        raise ValueError("Refusing database maintenance: expected a local release database URL")
    return url


def check_connection(connection: Connection, database: str) -> None:
    target = connection.execute(text("SELECT current_setting('cluster_name'), current_database()")).one()
    if tuple(target) != (CLUSTER, database):
        raise RuntimeError("Refusing database maintenance: unexpected PostgreSQL cluster or database")
