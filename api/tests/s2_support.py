"""Helpers for the detection tests. They need the local database (scripts/db.sh setup); without it they skip."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg.rows import dict_row

from app.config import get_settings


def eod(y: int, m: int, d: int) -> datetime:
    """The daily check of a day runs at its last second, so 'as_of 2026-08-07' sees everything that day."""
    return datetime(y, m, d, 23, 59, 59, tzinfo=UTC)


def connect():
    url = get_settings().database_url
    if not url:
        pytest.skip("DATABASE_URL not set: detection tests need the local database")
    try:
        conn = psycopg.connect(url, row_factory=dict_row, options="-c timezone=UTC", connect_timeout=3)
        conn.execute("SELECT 1 FROM rc.flags LIMIT 1")
        conn.execute("SELECT 1 FROM incidents LIMIT 1")
    except psycopg.Error as e:
        pytest.skip(f"database not ready (scripts/db.sh setup): {e}")
    return conn


def empty_state(conn) -> None:
    """Inside the test's transaction, so the rollback at teardown restores the real tables."""
    conn.execute(
        "TRUNCATE incident_events, alert_deliveries, diagnoses, incident_findings, incidents, proposals, checks "
        "RESTART IDENTITY CASCADE"
    )


def tick_days(conn, start: datetime, end: datetime, *, deliver: bool = False):
    d, n = start, 0
    while d <= end:
        from app.engine.runner import run_tick

        run_tick(conn, d, deliver=deliver, commit=False)
        d += timedelta(days=1)
        n += 1
    return n


def rc_items_by_cause(conn, traces) -> dict[str, set[str]]:
    """The EDA oracle (rc.flag_long) with MQL ids mapped to the input that created them."""
    by_mql = {t.item.mql.mql_id: i for i, t in traces.items() if t.item.mql}
    out: dict[str, set[str]] = {}
    for r in conn.execute("SELECT item_id, cause FROM rc.flag_long"):
        out.setdefault(r["cause"], set()).add(by_mql.get(r["item_id"], r["item_id"]))
    return out


def iid(conn, cause_id: str, entity_key: str) -> str:
    """Incident ids are numbers in opening order, so tests look them up by what they are about."""
    row = conn.execute(
        "SELECT incident_id FROM incidents WHERE cause_id = %s AND %s = ANY(string_to_array(entity_key, ', '))"
        " ORDER BY opened_at, incident_id",
        (cause_id, entity_key),
    ).fetchone()
    assert row, f"no incident for {cause_id} / {entity_key}"
    return row["incident_id"]
