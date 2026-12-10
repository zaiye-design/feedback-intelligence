#!/bin/sh
# Executed by PostgreSQL only when initializing the release volume.
set -eu
target=$(psql -XAt --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -c "SELECT current_setting('cluster_name') || '/' || current_database()")
[ "$target" = "feedback_intelligence_release/feedback_intelligence_release_dev" ] || exit 1
createdb --username "$POSTGRES_USER" feedback_intelligence_release_e2e
