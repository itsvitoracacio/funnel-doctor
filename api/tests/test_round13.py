"""Round 13 (S2): GET /api/opportunities and the seeded replay without auto-resolve."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.data.weekly import weekly_rows
from app.main import app
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, tick_days

LAST = eod(2026, 10, 8)


@pytest.fixture(scope="module")
def world():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 8, 1), eod(2026, 9, 30))
    conn.execute("UPDATE sim_state SET frontier = %s", (eod(2026, 9, 30),))
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def get(at=None):
    r = TestClient(app).get("/api/opportunities", params={"as_of": at.isoformat()} if at else {})
    assert r.status_code == 200
    return r.json()


def test_closed_weeks_match_the_weekly_reports_work_logged(world):
    """Same definition as the weekly `work_logged`, except that an input whose window is still open is not counted
    yet (its status may still move): the last two weeks can only be lower."""
    at = eod(2026, 9, 30)
    body = get(at)
    work = {r.week_start.date().isoformat(): r.work_logged for r in weekly_rows(world, at)}
    got = {w["week_start"][:10]: w["count"] for w in body["weeks"]}
    assert set(got) == set(work) and sum(got.values()) == body["total"] > 0
    closed = [k for k in work if k <= "2026-09-14"]
    assert closed and all(got[k] == work[k] for k in closed)
    assert all(got[k] <= work[k] for k in work)


def test_samples_are_the_earliest_five_of_their_week(world):
    for w in get(eod(2026, 9, 30))["weeks"]:
        assert len(w["sample_items"]) == min(5, w["count"])
        ts = [s["timestamp"] for s in w["sample_items"]]
        assert ts == sorted(ts)


def test_samples_had_activity_in_the_window_and_no_status_change(world):
    for w in get(eod(2026, 9, 30))["weeks"]:
        for s in w["sample_items"]:
            assert s["steps"]["sales_activity"] == "ok" and s["steps"]["status_updated"] == "failed"
            assert s["outcome"] == "unworked" and s["mql_id"]


def test_an_input_still_inside_its_window_is_not_an_opportunity(world):
    # the status may still move: only inputs whose window is over are counted
    late = get(eod(2026, 9, 30))["total"]
    early = get(eod(2026, 8, 20))["total"]
    assert 0 <= early < late
    assert datetime.fromisoformat(get(eod(2026, 9, 30))["weeks"][0]["week_start"]) < datetime(
        2026, 4, 20, tzinfo=UTC
    )


def test_it_is_not_an_incident_and_sends_no_alert(world):
    assert not world.execute(
        "SELECT 1 FROM alert_deliveries WHERE kind NOT IN ('opened','sla_breach')"
    ).fetchall()
    assert not world.execute(
        "SELECT 1 FROM incident_findings f JOIN incidents i USING (incident_id)"
        " WHERE i.cause_id = 'generic:status_updated'"
    ).fetchall()
