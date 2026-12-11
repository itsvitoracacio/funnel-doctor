"""Pipeline trace: windows, the six steps, and the reconciliation with the EDA oracle (rc.flags)."""

from datetime import UTC, datetime

import pytest

from app.constants import ORACLE_CAUSE_COUNTS
from app.pipeline.source import load_snapshot
from app.pipeline.trace import describe_steps, trace_all
from app.pipeline.windows import add_bdays, window_end
from tests.s2_support import connect, eod, rc_items_by_cause

DATA_PULL = datetime(2026, 10, 8, tzinfo=UTC)  # the CSVs were pulled then: every window has closed
AS_OF = eod(2026, 9, 30)


def dt(*a):
    return datetime(*a, tzinfo=UTC)


def test_add_bdays_cases():
    assert add_bdays(dt(2026, 8, 7, 10), 5) == dt(2026, 8, 14, 10)  # Friday -> next Friday, same time
    assert add_bdays(dt(2026, 8, 3, 9, 30), 5) == dt(2026, 8, 10, 9, 30)  # Monday -> next Monday
    assert add_bdays(dt(2026, 8, 8, 15), 5) == dt(
        2026, 8, 17, 0
    )  # Saturday counts as Monday 00:00, then 5 weekdays
    assert add_bdays(dt(2026, 8, 9, 23), 5) == dt(2026, 8, 17, 0)  # Sunday too
    assert window_end(dt(2026, 8, 7, 10), "P1") == dt(2026, 8, 8, 10)


@pytest.fixture(scope="module")
def conn():
    c = connect()
    yield c
    c.rollback()
    c.close()


def test_window_matches_the_sql_function(conn):
    rows = conn.execute(
        """SELECT mql_id, mql_timestamp ts, priority,
                  CASE priority WHEN 'P1' THEN mql_timestamp + interval '24 hours' ELSE rc.add_bdays(mql_timestamp, 5) END AS sql_end
           FROM mql_events"""
    ).fetchall()
    assert len(rows) == 1107
    bad = [r["mql_id"] for r in rows if window_end(r["ts"].astimezone(UTC), r["priority"]) != r["sql_end"]]
    assert bad == []


def test_findings_by_cause_match_the_oracle(conn):
    traces = trace_all(load_snapshot(conn, AS_OF))
    oracle = rc_items_by_cause(conn, traces)
    for cause, n in ORACLE_CAUSE_COUNTS.items():
        mine = {i for i, t in traces.items() if cause in t.failed_causes}
        assert len(mine) == n == len(oracle[cause])
        assert mine == oracle[cause]  # the same inputs, not just the same count


def test_every_unworked_item_is_failed_once_its_window_closed(conn):
    snap = load_snapshot(conn, DATA_PULL)
    traces = trace_all(snap)
    oracle = rc_items_by_cause(
        conn, traces
    )  # rc.flag_long covers all 840 only through its causes; use rc.flags for the set
    by_mql = {t.item.mql.mql_id: i for i, t in traces.items() if t.item.mql}
    ids = [by_mql.get(r["item_id"], r["item_id"]) for r in conn.execute("SELECT item_id FROM rc.flags")]
    assert len(ids) == len(set(ids)) == 840
    # 32 of the 840 are free-mail submissions after free-mail MQLs stopped: healthy and excluded, not failed
    rest = [i for i in ids if traces[i].verdict != "failed"]
    assert len(rest) == 32 and all(traces[i].step("mql_created").status == "skipped" for i in rest)
    assert oracle  # sanity


def test_at_the_end_of_the_window_eight_of_the_840_are_still_in_progress(conn):
    """Eight oracle items have windows that close in October: at 2026-09-30 they are in progress, never failed."""
    traces = trace_all(load_snapshot(conn, AS_OF))
    by_mql = {t.item.mql.mql_id: i for i, t in traces.items() if t.item.mql}
    ids = [by_mql.get(r["item_id"], r["item_id"]) for r in conn.execute("SELECT item_id FROM rc.flags")]
    not_failed = [
        traces[i]
        for i in ids
        if traces[i].verdict != "failed" and traces[i].step("mql_created").status != "skipped"
    ]
    assert len(not_failed) == 8
    assert all(t.verdict == "in_progress" and t.window_end > AS_OF for t in not_failed)


@pytest.mark.parametrize("as_of", [eod(2026, 5, 20), eod(2026, 8, 15), eod(2026, 9, 30)])
def test_an_open_window_never_fails_a_window_step(conn, as_of):
    for t in trace_all(load_snapshot(conn, as_of)).values():
        for s in t.steps:
            if s.step in ("sales_activity", "status_updated") and t.window_end and t.window_end > as_of:
                assert s.status != "failed"
        if t.verdict == "failed" and t.window_end and t.window_end > as_of:
            assert {s.step for s in t.failed} <= {
                "mql_created",
                "routed",
                "notified",
            }  # hard, observable failures only


def test_nothing_after_as_of_is_visible(conn):
    as_of = eod(2026, 8, 10)
    snap = load_snapshot(conn, as_of)
    assert max(i.ts for i in snap.items) <= as_of
    for t in trace_all(snap).values():
        for s in t.steps:
            assert s.at is None or s.at <= as_of
            assert s.found_at is None or s.found_at <= as_of


def test_every_step_is_explained(conn):
    snap = load_snapshot(conn, AS_OF)
    for t in list(trace_all(snap).values())[::7]:
        steps = describe_steps(snap, t)
        assert [s.step for s in steps] == [s.step for s in t.steps]
        for s in steps:
            assert s.expected and s.observed
            if s.status in ("failed", "pending", "skipped"):
                assert s.reason
            if s.status == "failed":
                assert s.cause_id
                if s.step != "capture":
                    assert s.lookups


def test_item_summary_shape(conn):
    snap = load_snapshot(conn, AS_OF)
    t = next(t for t in trace_all(snap).values() if t.cause_id == "2b")
    s = t.step("routed")
    assert (s.status, s.entity) == ("failed", t.assigned_to)
    assert t.failed_step == "routed" and t.verdict == "failed"
