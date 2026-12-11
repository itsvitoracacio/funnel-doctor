"""Round 6, Tier 1: severity by value and priority, numbered incidents, actors, monitoring status."""

import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.engine import read
from app.engine.severity import severity_for
from app.main import app
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, iid, tick_days

END = eod(2026, 9, 30)


@pytest.mark.parametrize(
    "value,p1,expected",
    [
        (0, False, "medium"),
        (249_999, False, "medium"),
        (250_000, False, "high"),
        (0, True, "high"),
        (499_999, True, "high"),
        (500_000, False, "critical"),
        (500_000, True, "critical"),
        (2_080_000, False, "critical"),
    ],
)
def test_severity_is_value_and_priority_only(value, p1, expected):
    assert severity_for(value, p1) == expected


@pytest.fixture
def world():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 8, 1), END)
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def test_ids_are_one_numbered_sequence_in_opening_order(world):
    rows = world.execute("SELECT incident_id, opened_at FROM incidents ORDER BY incident_id").fetchall()
    assert rows and all(re.fullmatch(r"INC-\d{3}", r["incident_id"]) for r in rows)
    assert [r["incident_id"] for r in rows] == [f"INC-{n:03d}" for n in range(1, len(rows) + 1)]
    opened = [r["opened_at"] for r in rows]
    assert opened == sorted(opened)


def test_ids_are_stable_across_reruns(world):
    def mapping():
        return world.execute(
            "SELECT incident_id, cause_id, entity_key, opened_at FROM incidents ORDER BY incident_id"
        ).fetchall()

    first = mapping()
    empty_state(world)
    tick_days(world, eod(2026, 8, 1), END)
    assert mapping() == first


def test_severity_in_the_database_follows_value_and_priority(world):
    for i in read.list_incidents(world, END):
        if i.value_at_stake_usd >= 500_000:
            assert i.severity == "critical"
        else:
            assert i.severity in ("high", "medium")
            if i.value_at_stake_usd >= 250_000:
                assert i.severity == "high"
    demo = read.incident_detail(world, iid(world, "1a", "frm_demo_v2"), END)
    assert demo.severity == "critical"  # 28+ items at $34k each


def test_actor_is_stored_and_shown_from_the_moment_it_happened(world):
    world.execute("UPDATE sim_state SET frontier = %s", (END,))
    client = TestClient(app)
    i = iid(world, "2b", "AD-NA-02")
    a = client.post(f"/api/incidents/{i}/acknowledge", json={"actor": "Maria"}).json()
    assert a["acknowledged_by"] == "Maria"
    assert next(e for e in a["timeline"] if e["kind"] == "acknowledged")["detail"]["actor"] == "Maria"
    before = client.get(f"/api/incidents/{i}", params={"as_of": "2026-09-05T00:00:00Z"}).json()
    assert before["acknowledged_by"] is None and before["resolved_by"] is None
    r = client.post(f"/api/incidents/{i}/resolve", json={"note": "done"}).json()  # no actor typed
    assert r["resolved_by"] == "unknown"
    assert next(e for e in r["timeline"] if e["kind"] == "resolved")["detail"]["actor"] == "unknown"


def test_status_with_a_monitoring_window(world):
    i = iid(world, "2b", "AD-NA-02")
    row = world.execute("SELECT * FROM incidents WHERE incident_id = %s", (i,)).fetchone()
    resolved = eod(2026, 9, 10)
    until = resolved + timedelta(days=30)
    world.execute(
        "UPDATE incidents SET resolved_at = %s, resolved_by = 'Maria', monitoring_until = %s WHERE incident_id = %s",
        (resolved, until, i),
    )
    assert row["resolved_at"] is None
    at = lambda t: read.incident_detail(world, i, t)  # noqa: E731
    assert at(resolved - timedelta(seconds=1)).status == "open"
    assert at(resolved).status == "monitoring"
    d = at(until - timedelta(seconds=1))
    assert d.status == "monitoring" and d.monitoring_until == until and d.resolved_by == "Maria"
    assert at(until).status == "archived"
    world.execute("UPDATE incidents SET monitoring_until = NULL WHERE incident_id = %s", (i,))
    assert at(until).status == "resolved"  # no prevention check live
