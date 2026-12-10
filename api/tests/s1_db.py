"""Shared helpers for the S1 database tests. Tests skip when no local database with the source tables is reachable."""

from datetime import UTC, datetime

import psycopg
import pytest
from psycopg.rows import dict_row

from app.config import get_settings


def utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def _connect() -> psycopg.Connection:
    url = get_settings().database_url
    if not url:
        pytest.skip("DATABASE_URL not set")
    try:
        conn = psycopg.connect(url, row_factory=dict_row, options="-c timezone=UTC", connect_timeout=3)
        conn.execute("SELECT 1 FROM mql_events LIMIT 1")
        conn.execute("SELECT 1 FROM sim_state LIMIT 1")
        conn.execute("SELECT rc.add_bdays(now(), 5)")  # the oracle schema: scripts/db.sh oracle
        conn.commit()
    except psycopg.Error as e:
        pytest.skip(f"database not ready ({type(e).__name__}); run scripts/db.sh setup")
    return conn


@pytest.fixture
def conn():
    c = _connect()
    yield c
    c.rollback()
    c.close()


@pytest.fixture
def clock_conn():
    """A connection for tests that move the clock. Only against a local database: they wipe derived tables."""
    if get_settings().app_env != "local":
        pytest.skip("clock tests wipe derived tables; local database only")
    c = _connect()
    from app import sim

    sim.reset(c)
    yield c
    sim.reset(c)
    c.close()
