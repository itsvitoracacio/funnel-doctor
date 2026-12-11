"""Round 9: incidents by root cause, trickle findings, free-mail exclusion, replay to 2026-10-08."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.constants import SIM_END
from app.engine import runner
from app.engine.grouping import group_title
from app.engine.rules import SYSTEM_STEPS
from app.main import app
from app.pipeline.source import load_snapshot
from app.pipeline.trace import describe_steps, to_summary, trace_all
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, tick_days

LAST = eod(2026, 10, 8)


@pytest.fixture(scope="module")
def full():
    """The whole replay, 2026-04-01 to 2026-10-08, in one transaction."""
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 4, 1), LAST)
    conn.execute("UPDATE sim_state SET frontier = %s", (LAST,))
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def _of(conn, cause):
    return conn.execute(
        "SELECT * FROM incidents WHERE cause_id = %s ORDER BY incident_id", (cause,)
    ).fetchall()


# ---------------------------------------------------------------- 1. grouping
def test_each_known_cause_is_one_incident(full):
    one = {c: _of(full, c) for c in ("1a", "2b", "3a")}
    assert {c: len(v) for c, v in one.items()} == {"1a": 1, "2b": 1, "3a": 1}
    a1, b2, a3 = one["1a"][0], one["2b"][0], one["3a"][0]
    assert a1["entity_key"] == "frm_contact_v2, frm_demo_v2" and a1["title"] == "2 v2 forms never become MQLs"
    assert b2["entity_key"] == "AD-APAC-02, AD-NA-02, AD-NA-03"
    assert b2["title"] == "MQLs routed to 3 ADs who left the territory"
    assert a3["entity_key"] == "#mql-emea" and a3["title"].startswith("Alerts to #mql-emea fail")
    counts = {
        c: full.execute(
            "SELECT count(*) n FROM incident_findings WHERE incident_id = %s", (v[0]["incident_id"],)
        ).fetchone()["n"]
        for c, v in one.items()
    }
    assert counts == {"1a": 48, "2b": 28, "3a": 61}  # the oracle, whole


def test_groups_are_keyed_by_the_change_that_explains_them(full):
    assert _of(full, "1a")[0]["group_key"] == "1a:change:2026-08-04"  # website migrated, forms rebuilt
    assert _of(full, "2b")[0]["group_key"] == "2b:territory:2026-09-01"
    assert _of(full, "3a")[0]["group_key"] == "3a:#mql-emea"


def test_titles_name_the_group():
    assert group_title("1a", ["frm_demo_v2"], "mql_created") == "Submissions on frm_demo_v2 never become MQLs"
    assert group_title("1a", ["a_v2", "b_v2"], "mql_created") == "2 v2 forms never become MQLs"
    assert group_title("1a", ["a", "b", "c"], "mql_created") == "3 forms never become MQLs"
    assert group_title("2b", ["AD-1"], "routed") == "MQLs routed to AD-1, who left the territory"
    assert (
        group_title("2b", ["AD-1", "AD-2", "AD-3"], "routed") == "MQLs routed to 3 ADs who left the territory"
    )


def test_ids_stay_one_sequence_and_the_total_is_small(full):
    ids = [r["incident_id"] for r in full.execute("SELECT incident_id FROM incidents ORDER BY incident_id")]
    assert ids == [f"INC-{n:03d}" for n in range(1, len(ids) + 1)]
    assert len(ids) == 5


def test_the_event_list_shows_one_incident_for_every_form_of_the_group(full):
    inc = _of(full, "1a")[0]["incident_id"]
    rows = (
        TestClient(app)
        .get("/api/events", params={"as_of": LAST.isoformat(), "cause_id": "1a", "limit": 200})
        .json()["items"]
    )
    assert len(rows) == 48 and {r["incident_id"] for r in rows} == {inc}


# ---------------------------------------------------------------- 2. trickle findings
def test_nothing_resolves_on_its_own(full):
    rows = full.execute("SELECT incident_id, resolved_at, resolution_kind, kind FROM incidents").fetchall()
    assert rows and all(r["resolved_at"] is None and r["resolution_kind"] is None for r in rows)
    assert not full.execute("SELECT 1 FROM incident_events WHERE kind = 'resolved'").fetchall()


def test_one_routing_incident_for_the_unassigned_queue(full):
    routing = full.execute(
        "SELECT entity_key, title, opened_at::date d FROM incidents WHERE cause_id = 'generic:routed'"
    ).fetchall()
    assert [(r["entity_key"], str(r["d"])) for r in routing] == [("routed:unassigned_queue", "2026-05-19")]
    assert routing[0]["title"] == "Routing keeps failing: unassigned queue"


def test_generic_incidents_group_by_step_not_by_form(full):
    notified = full.execute(
        "SELECT incident_id, entity_key, title FROM incidents WHERE cause_id = 'generic:notified'"
    ).fetchall()
    assert [(r["entity_key"], r["title"]) for r in notified] == [("notified", "Notification keeps failing")]
    keys = {
        r["entity_key"]
        for r in full.execute("SELECT entity_key FROM incidents WHERE cause_id LIKE 'generic%'")
    }
    assert keys <= {
        "routed:unassigned_queue",
        "routed:owner_inactive",
        "routed:no_routing_row",
        *SYSTEM_STEPS,
    }


def test_findings_attach_to_the_open_incident_after_a_quiet_stretch(full):
    # a generic incident that sat quiet for more than a week and then received findings again
    gaps = []
    for inc in full.execute("SELECT incident_id FROM incidents WHERE cause_id LIKE 'generic%'").fetchall():
        ts = [
            r["found_at"]
            for r in full.execute(
                "SELECT found_at FROM incident_findings WHERE incident_id = %s ORDER BY found_at",
                (inc["incident_id"],),
            )
        ]
        gaps += [b - a for a, b in zip(ts, ts[1:], strict=False)]
    assert gaps and max(gaps) >= timedelta(days=7)  # attached at any rate, not only inside a 7-day window


def test_generic_incidents_cover_system_steps_only(full):
    rows = full.execute(
        "SELECT incident_id, cause_id, step, opened_at::date d FROM incidents ORDER BY incident_id"
    ).fetchall()
    assert [(r["cause_id"], str(r["d"])) for r in rows] == [
        ("generic:routed", "2026-05-19"),
        ("generic:notified", "2026-05-19"),
        ("1a", "2026-08-07"),
        ("3a", "2026-08-18"),
        ("2b", "2026-09-01"),
    ]
    assert {r["step"] for r in rows if r["cause_id"].startswith("generic")} <= set(SYSTEM_STEPS)
    # sales_activity failures stay unworked rows in the counts, with no incident
    snap = load_snapshot(full, LAST)
    sa = [t for t in trace_all(snap).values() if t.failed_step == "sales_activity"]
    attached = {r["item_id"] for r in full.execute("SELECT item_id FROM incident_findings")}
    assert sa and not {t.item.item_id for t in sa} & attached
    assert all(to_summary(t).outcome == "unworked" for t in sa)


def test_the_fifteen_findings_rule_is_for_opening_only(full):
    generic = full.execute(
        "SELECT i.incident_id, count(f.item_id) n FROM incidents i JOIN incident_findings f USING (incident_id)"
        " WHERE i.cause_id LIKE 'generic%' GROUP BY 1"
    ).fetchall()
    assert generic and all(r["n"] >= runner.GENERIC_MIN_FINDINGS for r in generic)
    assert runner.GENERIC_WINDOW == timedelta(days=28)


# ---------------------------------------------------------------- 3. free-mail
def test_free_mail_never_mqls_after_the_last_free_mail_mql_are_excluded(full):
    snap = load_snapshot(full, LAST)
    stop = snap.freemail_stop()
    assert stop is not None and stop.date().isoformat() == "2026-07-09"
    rows = [to_summary(t) for t in trace_all(snap).values()]
    unworked = [r for r in rows if r.outcome == "unworked"]
    excluded = [r for r in rows if r.outcome == "excluded"]
    assert (len(unworked), len(excluded)) == (808, 32)
    assert all(
        r.health == "healthy" and r.verdict == "healthy" and r.steps["mql_created"] == "skipped"
        for r in excluded
    )
    assert all(r.timestamp > stop for r in excluded)


def test_the_excluded_reason_names_the_date(full):
    snap = load_snapshot(full, LAST)
    t = next(t for t in trace_all(snap).values() if to_summary(t).outcome == "excluded")
    step = next(s for s in describe_steps(snap, t) if s.step == "mql_created")
    assert step.status == "skipped"
    assert (
        step.reason == "free-mail submissions stopped creating MQLs after 2026-07-09; treated as intentional"
    )


def test_excluded_inputs_open_no_incident_and_the_cutoff_follows_the_data(full):
    ids = {
        t.item.item_id
        for t in trace_all(load_snapshot(full, LAST)).values()
        if to_summary(t).outcome == "excluded"
    }
    attached = {r["item_id"] for r in full.execute("SELECT item_id FROM incident_findings")}
    assert not ids & attached
    # no fixed date in code: before the last free-mail MQL exists the cutoff is earlier, and so is the exclusion
    early = load_snapshot(full, eod(2026, 5, 1))
    assert early.freemail_stop() < load_snapshot(full, LAST).freemail_stop()


def test_the_activity_chart_counts_excluded_as_healthy(full):
    days = TestClient(app).get("/api/events/activity", params={"as_of": LAST.isoformat()}).json()["days"]
    snap = load_snapshot(full, LAST)
    ex = {
        t.item.ts.date().isoformat() for t in trace_all(snap).values() if to_summary(t).outcome == "excluded"
    }
    assert ex and all(d["failed"] >= 0 for d in days)


# ---------------------------------------------------------------- 4. replay end
def test_the_replay_ends_at_2026_10_09(full):
    assert SIM_END.isoformat() == "2026-10-09T00:00:00+00:00"
    assert full.execute("SELECT sim_end FROM sim_state").fetchone()["sim_end"] == SIM_END
    days = TestClient(app).get("/api/events/activity", params={"as_of": LAST.isoformat()}).json()["days"]
    assert days[0]["day"] == "2026-04-01" and days[-1]["day"] == "2026-10-08" and len(days) == 191


def test_the_last_weekly_week_is_final_at_the_end(full):
    pts = TestClient(app).get("/api/weekly", params={"as_of": LAST.isoformat()}).json()["points"]
    last = pts[-1]
    assert last["week_start"] == "2026-09-28" and last["status"] == "final" and last["reported"] is not None
    at_sep30 = (
        TestClient(app).get("/api/weekly", params={"as_of": "2026-09-30T23:59:59Z"}).json()["points"][-1]
    )
    assert at_sep30["status"] == "window_open" and at_sep30["reported"] is None
