"""The tick's delivery wiring: P1 alerts go one by one, a tick's P2 incidents share one batch, and every
dispatch is committed before the next. The dispatchers are replaced by fakes that record what they saw."""

from datetime import UTC, datetime, timedelta

import pytest

from app.engine import runner
from app.schemas import AlertDelivery
from tests.s2_support import connect, empty_state, eod, iid

TABLES = "incident_events, alert_deliveries, diagnoses, incident_findings, incidents"


def _delivery(i: int, incident_id: str, kind: str, at: datetime) -> AlertDelivery:
    return AlertDelivery(
        delivery_id=i,
        incident_id=incident_id,
        kind=kind,
        channel="slack",
        target="#fake",
        virtual_at=at,
        sent_at_real=datetime.now(UTC),
        status="dry_run",
    )


@pytest.fixture
def wiring(monkeypatch):
    """A committed, empty database; fakes for dispatch and dispatch_batch; a second connection to look from."""
    conn, other = connect(), connect()
    conn.rollback()  # connect() leaves its probe transaction open; it would block the TRUNCATE
    other.rollback()
    empty_state(conn)
    conn.commit()
    calls: list[dict] = []

    def seen_from_outside() -> dict:
        row = other.execute(
            "SELECT (SELECT count(*) FROM incidents) incidents, "
            "(SELECT count(*) FROM incident_events WHERE kind = 'alert_sent') alert_events"
        ).fetchone()
        other.rollback()
        return dict(row)

    def fake_dispatch(c, detail, diag, kind, at, deliver=True):
        calls.append({"call": "dispatch", "ids": [detail.incident_id], "kind": kind, **seen_from_outside()})
        return [_delivery(len(calls), detail.incident_id, kind, at)]

    def fake_batch(c, items, at, deliver=True):
        ids = [d.incident_id for d, _ in items]
        calls.append({"call": "batch", "ids": ids, "kind": "opened", **seen_from_outside()})
        return [_delivery(len(calls) * 100 + n, i, "opened", at) for n, i in enumerate(ids)]

    # A lone tick has no history behind it: the 7-day window keeps it from seeing a month of old findings at once.
    monkeypatch.setattr(runner, "GENERIC_WINDOW", timedelta(days=7))
    monkeypatch.setattr(runner, "dispatch", fake_dispatch)
    monkeypatch.setattr(runner, "dispatch_batch", fake_batch)
    try:
        yield conn, calls
    finally:
        conn.rollback()
        conn.execute(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE")
        conn.commit()
        conn.close()
        other.close()


def test_a_p1_incident_is_alerted_alone(wiring):
    conn, calls = wiring
    runner.run_tick(conn, eod(2026, 8, 7), deliver=False)
    opened = [c for c in calls if c["kind"] == "opened"]
    assert [c["ids"] for c in opened] == [[iid(conn, "1a", "frm_demo_v2")]]  # a demo form is P1
    assert opened[0]["call"] == "dispatch"


def test_p2_incidents_opened_on_one_tick_go_in_one_batch(wiring):
    conn, calls = wiring
    runner.run_tick(conn, eod(2026, 5, 19), deliver=False)
    batches = [c for c in calls if c["call"] == "batch"]
    assert len(batches) == 1
    assert set(batches[0]["ids"]) == {
        iid(conn, "generic:routed", "routed:unassigned_queue"),
        iid(conn, "generic:notified", "notified:list_import"),
    }
    assert not [c for c in calls if c["call"] == "dispatch" and c["kind"] == "opened"]
    ev = conn.execute("SELECT incident_id FROM incident_events WHERE kind = 'alert_sent'").fetchall()
    assert {r["incident_id"] for r in ev} == set(
        batches[0]["ids"]
    )  # each incident has its own timeline entry


def test_followups_stay_per_incident(wiring):
    conn, calls = wiring
    runner.run_tick(conn, eod(2026, 8, 7), deliver=False)
    runner.run_tick(conn, eod(2026, 8, 9), deliver=False)  # the 1a ack SLA (4h) has run out
    breaches = [c for c in calls if c["kind"] == "sla_breach"]
    assert breaches and all(c["call"] == "dispatch" and len(c["ids"]) == 1 for c in breaches)


def test_every_dispatch_is_committed_before_the_next(wiring):
    conn, calls = wiring
    runner.run_tick(conn, eod(2026, 5, 19), deliver=False)
    runner.run_tick(conn, eod(2026, 8, 7), deliver=False)
    runner.run_tick(conn, eod(2026, 8, 9), deliver=False)
    assert len(calls) >= 3
    assert all(c["incidents"] > 0 for c in calls)  # detection state is durable before the first send
    # at call n, the alert events of calls 1..n-1 are already visible to another connection
    delivered = 0
    for c in calls:
        assert c["alert_events"] >= delivered
        delivered += len(c["ids"])
    assert calls[-1]["alert_events"] > calls[0]["alert_events"]


def test_a_failing_dispatch_does_not_stop_the_tick(wiring, monkeypatch):
    conn, calls = wiring

    def boom(*a, **k):
        raise RuntimeError("slack down")

    monkeypatch.setattr(runner, "dispatch_batch", boom)
    runner.run_tick(conn, eod(2026, 5, 19), deliver=False)
    assert conn.execute("SELECT count(*) n FROM incidents").fetchone()["n"] == 2
    assert (
        conn.execute("SELECT count(*) n FROM incident_events WHERE kind = 'alert_failed'").fetchone()["n"]
        == 2
    )
