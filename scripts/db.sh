#!/usr/bin/env bash
# Database helper. Works against local Postgres and Neon (anything psql can reach).
#
#   scripts/db.sh create <name>        create a local database (local dev only)
#   scripts/db.sh load <url>           (re)load the source tables from packet/ (DROPS and recreates them)
#   scripts/db.sh migrate <url>        apply api/migrations/*.sql (idempotent; app-state tables, never dropped by `load`)
#   scripts/db.sh oracle <url>         load the EDA views (schema rc) used as a regression oracle for the detection rules
#   scripts/db.sh reset-state <url>    empty the simulation output (incidents, deliveries, ...; heartbeats stay) and set the frontier to sim_start
#   scripts/db.sh setup <url>          load + migrate + oracle
#
# <url> is a Postgres URL, e.g. postgresql://localhost/funnel_doctor_dev
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cmd="${1:-}"; arg="${2:-}"
need() { [ -n "$arg" ] || { echo "usage: $0 $cmd <arg>" >&2; exit 2; }; }
P() { psql "$arg" -v ON_ERROR_STOP=1 -q "$@"; }

case "$cmd" in
  create)
    need; psql -d postgres -tc "SELECT 1 FROM pg_database WHERE datname='$arg'" | grep -q 1 || createdb "$arg"
    echo "created (or already there): $arg  ->  postgresql://localhost/$arg" ;;
  load)
    need
    P -f "$ROOT/db/schema.sql"
    for t in accounts contacts form_submissions mql_events mql_status_history routing_log notifications_log \
             ad_activity campaigns opportunities team territory_changes marketing_ops_changelog weekly_report; do
      P -c "\copy $t FROM '$ROOT/packet/$t.csv' WITH (FORMAT csv, HEADER true, NULL '')"
    done
    P -f "$ROOT/db/constraints.sql"
    P -f "$ROOT/db/comments.sql"
    echo "source tables loaded" ;;
  migrate)
    need
    for f in "$ROOT"/api/migrations/*.sql; do echo "applying $(basename "$f")"; P -f "$f"; done ;;
  oracle)
    need; P -f "$ROOT/db/root_causes.sql" >/dev/null; echo "rc.* views loaded" ;;
  reset-state)
    need
    P -c "TRUNCATE incident_events, alert_deliveries, diagnoses, incident_findings, incidents, proposals, checks RESTART IDENTITY CASCADE;
          UPDATE sim_state SET frontier = sim_start, updated_at = now();" ;;
  setup)
    need; "$0" load "$arg"; "$0" migrate "$arg"; "$0" oracle "$arg" ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
