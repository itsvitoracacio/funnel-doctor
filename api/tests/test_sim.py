"""Simulation clock: ticks, idempotence, clamping, failure, reset. Uses a local database (wipes derived tables)."""

from datetime import timedelta

import pytest
from s1_db import clock_conn, utc  # noqa: F401

from app import sim
from app.engine import runner
from app.engine.runner import TickResult


@pytest.fixture
def ticks(monkeypatch):
    seen = []

    def fake(conn, as_of, *, deliver=True):
        seen.append((as_of, deliver))
        return TickResult(incidents_opened=1, incidents_resolved=0, alerts_sent=2 if deliver else 0)

    monkeypatch.setattr(runner, "run_tick", fake)
    return seen


def test_starts_at_sim_start(clock_conn):  # noqa: F811
    st = sim.get_state(clock_conn)
    assert st.frontier == st.sim_start == utc("2026-04-01T00:00:00Z")
    assert st.tick_seconds == 86400


def test_one_tick_per_day_and_counts(clock_conn, ticks):  # noqa: F811
    st, c = sim.advance(clock_conn, utc("2026-04-04T00:00:00Z"), deliver=True)
    assert [t for t, _ in ticks] == [utc(f"2026-04-0{d}T23:59:59Z") for d in (1, 2, 3)]
    assert st.frontier == utc("2026-04-03T23:59:59Z")
    assert (c.ticks_run, c.incidents_opened, c.alerts_sent) == (3, 3, 6)
    assert sim.get_state(clock_conn).frontier == st.frontier, "persisted"


def test_idempotent_and_never_goes_back(clock_conn, ticks):  # noqa: F811
    sim.advance(clock_conn, utc("2026-04-04T00:00:00Z"))
    n = len(ticks)
    _, c = sim.advance(clock_conn, utc("2026-04-04T00:00:00Z"))
    assert c.ticks_run == 0 and len(ticks) == n
    st, c = sim.advance(clock_conn, utc("2026-04-02T00:00:00Z"))
    assert c.ticks_run == 0 and st.frontier == utc("2026-04-03T23:59:59Z")


def test_every_tick_is_stamped_at_the_end_of_its_day(clock_conn, ticks):  # noqa: F811
    st, c = sim.advance(clock_conn, utc("2026-04-02T12:00:00Z"), deliver=False)
    assert [t for t, _ in ticks] == [utc("2026-04-01T23:59:59Z")], "the partial day 04-02 does not run yet"
    assert all(d is False for _, d in ticks)
    assert st.frontier == utc("2026-04-01T23:59:59Z") and c.alerts_sent == 0
    sim.advance(clock_conn, utc("2026-04-02T23:59:59Z"))
    assert ticks[-1][0] == utc("2026-04-02T23:59:59Z"), "a `to` on the tick moment includes that day"


def test_clamped_to_sim_end(clock_conn, ticks):  # noqa: F811
    st, c = sim.advance(clock_conn, utc("2027-01-01T00:00:00Z"), deliver=False)
    assert st.sim_end == utc("2026-10-01T00:00:00Z")
    assert st.frontier == utc("2026-09-30T23:59:59Z")
    assert c.ticks_run == 183  # 2026-04-01 .. 2026-09-30
    assert ticks[0][0] == utc("2026-04-01T23:59:59Z") and ticks[-1][0] == st.frontier


def test_naive_datetime_is_utc(clock_conn, ticks):  # noqa: F811
    from datetime import datetime

    st, _ = sim.advance(clock_conn, datetime(2026, 4, 3))
    assert st.frontier == utc("2026-04-02T23:59:59Z")


def test_failed_tick_keeps_the_last_good_frontier(clock_conn, monkeypatch):  # noqa: F811
    calls = []

    def flaky(conn, as_of, *, deliver=True):
        calls.append(as_of)
        if len(calls) == 3:
            raise RuntimeError("boom")
        return TickResult()

    monkeypatch.setattr(runner, "run_tick", flaky)
    with pytest.raises(RuntimeError):
        sim.advance(clock_conn, utc("2026-04-10T00:00:00Z"))
    assert sim.get_state(clock_conn).frontier == utc("2026-04-02T23:59:59Z")
    monkeypatch.setattr(runner, "run_tick", lambda c, t, *, deliver=True: TickResult())
    st, c = sim.advance(clock_conn, utc("2026-04-10T00:00:00Z"))
    assert st.frontier == utc("2026-04-09T23:59:59Z") and c.ticks_run == 7


def test_works_with_the_scaffold_stub(clock_conn):  # noqa: F811
    st, c = sim.advance(clock_conn, utc("2026-04-08T00:00:00Z"))  # real run_tick, still the stub
    assert (c.ticks_run, c.incidents_opened, c.incidents_resolved, c.alerts_sent) == (7, 0, 0, 0)
    assert st.frontier == utc("2026-04-07T23:59:59Z")


def test_reset_empties_derived_tables_and_keeps_the_rest(clock_conn):  # noqa: F811
    c = clock_conn
    sim.advance(c, utc("2026-04-05T00:00:00Z"))
    c.execute(
        """INSERT INTO incidents (incident_id, cause_id, entity_key, step, title, severity, opened_at,
                                  sla_ack_hours, sla_resolve_hours)
           VALUES ('T-1', '3a', '#x', 'notified', 't', 'high', '2026-04-02', 24, 72)"""
    )
    c.execute("INSERT INTO incident_findings VALUES ('T-1', 'M00001', 'list_import', '2026-04-02', 0)")
    c.execute("INSERT INTO incident_events (incident_id, at, kind) VALUES ('T-1', '2026-04-02', 'detected')")
    c.execute(
        "INSERT INTO alert_deliveries (incident_id, kind, channel, target, status) VALUES ('T-1','opened','email','a@b','dry_run')"
    )
    c.execute("INSERT INTO heartbeats (source, ok) VALUES ('manual', true)")
    c.commit()
    mqls_before = c.execute("SELECT count(*) n FROM mql_events").fetchone()["n"]

    st = sim.reset(c)

    assert st.frontier == st.sim_start
    for t in ("incidents", "incident_findings", "incident_events", "alert_deliveries", "diagnoses"):
        assert c.execute(f"SELECT count(*) n FROM {t}").fetchone()["n"] == 0, t  # noqa: S608
    assert c.execute("SELECT count(*) n FROM heartbeats").fetchone()["n"] >= 1
    assert c.execute("SELECT count(*) n FROM mql_events").fetchone()["n"] == mqls_before
    c.execute("DELETE FROM heartbeats WHERE source = 'manual'")
    c.commit()


def test_resolve_as_of_defaults_to_the_frontier(clock_conn, ticks):  # noqa: F811
    sim.advance(clock_conn, utc("2026-05-01T00:00:00Z"))
    assert sim.resolve_as_of(clock_conn, None) == utc("2026-04-30T23:59:59Z")
    assert sim.resolve_as_of(clock_conn, utc("2026-04-01T00:00:00Z") + timedelta(days=2)) == utc(
        "2026-04-03T00:00:00Z"
    )
