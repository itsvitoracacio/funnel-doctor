"""Round 9: a finding that arrives after a person resolved the incident opens a prevention_breach."""

import pytest
from fastapi.testclient import TestClient

from app.engine import read
from app.main import app
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, tick_days


def _of(conn, cause):
    return conn.execute(
        "SELECT * FROM incidents WHERE cause_id = %s ORDER BY incident_id", (cause,)
    ).fetchall()


@pytest.fixture(scope="module")
def breach():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 8, 1), eod(2026, 9, 9))
    base = conn.execute("SELECT incident_id FROM incidents WHERE cause_id = '3a'").fetchone()["incident_id"]
    conn.execute("UPDATE sim_state SET frontier = %s", (eod(2026, 9, 9),))
    app.dependency_overrides[CONN.dependency] = lambda: conn
    done = TestClient(app).post(f"/api/incidents/{base}/resolve", json={"actor": "Maria"}).json()
    assert done["monitoring_until"] == "2026-10-09T23:59:59Z"  # a person's resolve starts the 30 days
    before = conn.execute(
        "SELECT count(*) n FROM incident_findings WHERE incident_id = %s", (base,)
    ).fetchone()["n"]
    tick_days(conn, eod(2026, 9, 10), eod(2026, 9, 30))
    yield conn, base, before
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def test_a_finding_after_a_person_resolved_it_opens_a_prevention_breach(breach):
    conn, base, before = breach
    rows = _of(conn, "3a")
    assert [r["incident_id"] for r in rows] == [base, rows[1]["incident_id"]] and len(rows) == 2
    b = rows[1]
    assert b["kind"] == "prevention_breach" and b["check_id"] is None and b["incident_id"] > base
    assert b["entity_key"] == "#mql-emea" and b["title"].startswith("Prevention breach: Alerts to #mql-emea")
    ev = conn.execute(
        "SELECT detail FROM incident_events WHERE incident_id = %s AND kind = 'detected'", (b["incident_id"],)
    ).fetchone()["detail"]
    assert ev["breach_of"] == base
    n_base = conn.execute(
        "SELECT count(*) n FROM incident_findings WHERE incident_id = %s", (base,)
    ).fetchone()["n"]
    assert n_base == before  # the resolved incident takes nothing more
    n_b = conn.execute(
        "SELECT count(*) n FROM incident_findings WHERE incident_id = %s", (b["incident_id"],)
    ).fetchone()["n"]
    assert n_b == 61 - before  # every later finding trickles into the one breach incident


def test_breach_reads_as_a_breach_through_the_api(breach):
    conn, base, _ = breach
    b = _of(conn, "3a")[1]["incident_id"]
    d = read.incident_detail(conn, b, eod(2026, 9, 30))
    assert d.kind == "prevention_breach" and d.check_id is None and d.status == "open"
