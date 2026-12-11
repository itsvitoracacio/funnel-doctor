"""Round 11b: the lookups carry the values the row panel shows (names, owners, source, status, assigned_by)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.pipeline.source import load_snapshot
from app.pipeline.trace import describe_steps, trace_all
from tests.s2_support import connect

AS_OF = datetime(2026, 10, 8, 23, 59, 59, tzinfo=UTC)


@pytest.fixture(scope="module")
def world():
    conn = connect()
    snap = load_snapshot(conn, AS_OF)
    traces = trace_all(snap)
    yield conn, snap, traces
    conn.rollback()
    conn.close()


def rows(snap, t, step, table):
    s = next(s for s in describe_steps(snap, t) if s.step == step)
    lk = next((x for x in s.lookups if x.source_table == table), None)
    return lk, (lk.result[0] if lk and lk.result else None)


def with_mql(traces):
    return [t for t in traces.values() if t.item.mql is not None]


def test_contact_first_and_last_name_come_from_contacts(world):
    conn, snap, traces = world
    sample = list(traces.values())[::37]
    assert sample
    for t in sample:
        want = conn.execute(
            "SELECT first_name, last_name FROM contacts WHERE contact_id = %s", (t.item.contact_id,)
        ).fetchone()
        _, row = rows(snap, t, "mql_created", "contacts")
        assert row["first_name"] == want["first_name"] and row["first_name"]
        assert row["last_name"] == want["last_name"] and row["last_name"]


def test_contact_names_are_present_for_list_imports_and_for_inputs_without_an_mql(world):
    _, snap, traces = world
    imports = [t for t in traces.values() if t.item.item_type == "list_import"]
    no_mql = [t for t in traces.values() if t.item.mql is None]
    assert imports and no_mql
    for t in imports[:5] + no_mql[:5]:
        _, row = rows(snap, t, "mql_created", "contacts")
        assert row["first_name"] and row["last_name"]


def test_current_owner_is_the_account_owner_as_of_the_snapshot(world):
    conn, snap, traces = world
    changed = {
        r["account_id"]: r["new_ad"] for r in conn.execute("SELECT account_id, new_ad FROM territory_changes")
    }
    hits = [t for t in with_mql(traces) if t.item.account_id in changed]
    assert len(hits) >= 20
    for t in hits:
        _, row = rows(snap, t, "mql_created", "mql_events")
        assert row["current_owner"] == changed[t.item.account_id]
    t = next(t for t in with_mql(traces) if t.item.account_id and t.item.account_id not in changed)
    ad = conn.execute("SELECT ad_owner FROM accounts WHERE account_id = %s", (t.item.account_id,)).fetchone()
    _, row = rows(snap, t, "mql_created", "mql_events")
    assert row["current_owner"] == ad["ad_owner"]


def test_current_owner_does_not_see_a_change_after_as_of(world):
    conn, _, _ = world
    c = conn.execute(
        "SELECT account_id, old_ad, new_ad, effective_date FROM territory_changes ORDER BY effective_date LIMIT 1"
    ).fetchone()
    before = datetime.combine(c["effective_date"], datetime.min.time(), UTC) - timedelta(seconds=1)
    snap = load_snapshot(conn, before)
    assert snap.owner_on(c["account_id"], before.date()) == c["old_ad"]
    assert load_snapshot(conn, AS_OF).owner_on(c["account_id"], AS_OF.date()) == c["new_ad"]


def test_owner_at_mql_is_the_owner_on_the_mql_date(world):
    conn, snap, traces = world
    c = conn.execute("SELECT account_id, old_ad, new_ad, effective_date FROM territory_changes").fetchall()
    assert c
    checked = 0
    for ch in c:
        for t in with_mql(traces):
            if t.item.account_id != ch["account_id"]:
                continue
            _, row = rows(snap, t, "mql_created", "mql_events")
            want = ch["new_ad"] if t.item.mql.ts.date() >= ch["effective_date"] else ch["old_ad"]
            assert row["owner_at_mql"] == want
            checked += 1
    assert checked >= 20


def test_source_is_form_submissions_source(world):
    conn, snap, traces = world
    forms = [t for t in with_mql(traces) if t.item.item_type == "form_submission"][::29]
    assert forms
    for t in forms:
        want = conn.execute(
            "SELECT source FROM form_submissions WHERE submission_id = %s", (t.item.item_id,)
        ).fetchone()["source"]
        _, row = rows(snap, t, "mql_created", "mql_events")
        assert row["source"] == want and want
        _, cap = rows(snap, t, "capture", "form_submissions")
        assert cap["source"] == want
        assert row["mql_source"] == "form"


def test_source_of_a_list_import_is_empty_not_the_mql_source(world):
    _, snap, traces = world
    t = next(t for t in with_mql(traces) if t.item.item_type == "list_import")
    _, row = rows(snap, t, "mql_created", "mql_events")
    assert row["source"] is None and row["mql_source"] == "list_import"


def test_status_today_is_mql_events_status_today(world):
    conn, snap, traces = world
    for t in with_mql(traces)[::41]:
        want = conn.execute(
            "SELECT status_today FROM mql_events WHERE mql_id = %s", (t.item.mql.mql_id,)
        ).fetchone()["status_today"]
        lk, row = rows(snap, t, "mql_created", "mql_events")
        assert row["status_today"] == want and want
        assert "today's value" in lk.note


def test_assigned_by_comes_from_routing_log(world):
    conn, snap, traces = world
    for t in with_mql(traces)[::41]:
        want = conn.execute(
            "SELECT assigned_by FROM routing_log WHERE mql_id = %s", (t.item.mql.mql_id,)
        ).fetchone()
        if want is None:
            continue
        _, row = rows(snap, t, "routed", "routing_log")
        assert row["assigned_by"] == want["assigned_by"] and want["assigned_by"]


def test_an_empty_routing_lookup_says_so(world):
    conn, _, traces = world
    t = with_mql(traces)[100]
    snap = load_snapshot(conn, t.item.mql.ts)  # the MQL exists; routing has not happened yet
    assert t.item.mql.mql_id not in snap.routing
    t0 = trace_all(snap)[t.item.item_id]
    lk, row = rows(snap, t0, "routed", "routing_log")
    assert lk is not None and lk.result == [] and row is None
    assert "No routing_log row" in lk.note and "assigned_by" in lk.note
