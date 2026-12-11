"""POST /api/sim/rewind: the frontier goes back and everything derived after it goes with it.

Uses the real detection engine over the local database (wipes derived tables). The standard of proof is a fresh
pass: rewinding from day B to day A must leave exactly what advancing from the start to A leaves."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from s1_db import clock_conn, conn, utc  # noqa: F401

from app import sim
from app.config import get_settings
from app.main import app

client = TestClient(app)

SOURCE_TABLES = set(
    re.findall(r"CREATE TABLE (\w+)", (Path(__file__).parents[2] / "db/schema.sql").read_text())
)
KNOWN_APP_TABLES = {
    "sim_state",
    "heartbeats",
    "incidents",
    "incident_findings",
    "incident_events",
    "incident_revisions",
    "diagnoses",
    "alert_deliveries",
    "proposals",
    "checks",
    "llm_cache",
}


def _rows(db, sql: str) -> list[dict]:
    return json.loads(json.dumps([dict(r) for r in db.execute(sql).fetchall()], default=str))


def dump(db) -> dict:
    """Everything the engine wrote, in a form two passes can be compared on (wall-clock columns left out)."""
    return {
        "incidents": _rows(
            db,
            "SELECT incident_id, cause_id, entity_key, group_key, step, title, severity, opened_at, acknowledged_at, "
            "acknowledged_by, resolved_at, resolved_by, resolution_kind, monitoring_until, sla_ack_hours, "
            "sla_resolve_hours, kind, check_id FROM incidents ORDER BY incident_id",
        ),
        "findings": _rows(
            db,
            "SELECT incident_id, item_id, item_type, found_at, value_usd FROM incident_findings ORDER BY 1, 2",
        ),
        "events": _rows(
            db,
            "SELECT incident_id, at, kind, detail FROM incident_events ORDER BY incident_id, at, kind, detail::text",
        ),
        "diagnoses": _rows(db, "SELECT incident_id, context_hash, source FROM diagnoses ORDER BY 1, 2"),
        "deliveries": _rows(
            db,
            "SELECT incident_id, kind, channel, virtual_at, status FROM alert_deliveries ORDER BY 1, 2, 3, 4",
        ),
        "proposals": _rows(
            db,
            "SELECT proposal_id, incident_id, created_at, status, decided_by, decided_at, reject_reason, body "
            "FROM proposals ORDER BY 1",
        ),
        "checks": _rows(
            db,
            "SELECT check_id, name, template, params, status, active_from, proposal_id, created_at FROM checks ORDER BY 1",
        ),
    }


def fresh_pass(db, day: str, **kw) -> dict:
    sim.reset(db)
    sim.advance(db, utc(f"{day}T23:59:59Z"), deliver=False, **kw)
    return dump(db)


def test_advance_rewind_advance_gives_the_same_run(clock_conn):  # noqa: F811
    """The brief's test: to a day, back three days, forward again: same incident ids, counts and diagnosis keys."""
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    first = dump(clock_conn)
    assert first["incidents"], "the run opens incidents by 08-20"
    st = sim.rewind(clock_conn, utc("2026-08-17T00:00:00Z"))
    assert st.frontier == utc("2026-08-17T23:59:59Z")
    assert all(i["opened_at"] <= "2026-08-17 23:59:59+00:00" for i in dump(clock_conn)["incidents"])
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    again = dump(clock_conn)
    assert [i["incident_id"] for i in again["incidents"]] == [i["incident_id"] for i in first["incidents"]]
    assert again["findings"] == first["findings"]
    assert again["diagnoses"] == first["diagnoses"]
    assert again["deliveries"] == first["deliveries"]
    assert again == first


def test_rewind_leaves_what_a_fresh_pass_leaves(clock_conn):  # noqa: F811
    """Group members, titles and findings attached late are put back, not just rows opened late: 1a opens on 08-07
    with one form and gains the second form on 08-11."""
    sim.advance(clock_conn, utc("2026-09-03T23:59:59Z"), deliver=False)
    sim.rewind(clock_conn, utc("2026-08-20T00:00:00Z"))
    sim.rewind(clock_conn, utc("2026-08-07T00:00:00Z"))  # a rewind of a rewind
    rewound = dump(clock_conn)
    assert any(i["cause_id"] == "1a" for i in rewound["incidents"])
    assert rewound == fresh_pass(clock_conn, "2026-08-07")


def test_rewind_to_the_day_before_any_incident_empties_the_derived_tables(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    st = sim.rewind(clock_conn, utc("2026-04-03T00:00:00Z"))
    assert st.frontier == utc("2026-04-03T23:59:59Z")
    d = dump(clock_conn)
    assert d == fresh_pass(clock_conn, "2026-04-03")


def test_rewound_days_send_their_alerts_again(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    q = "SELECT count(*) n FROM alert_deliveries WHERE virtual_at <= %s"
    kept = clock_conn.execute(q, (utc("2026-08-01T23:59:59Z"),)).fetchone()["n"]
    total = clock_conn.execute("SELECT count(*) n FROM alert_deliveries").fetchone()["n"]
    assert 0 < kept < total, "alerts go out before and after 08-01"
    sim.rewind(clock_conn, utc("2026-08-01T00:00:00Z"))
    assert clock_conn.execute("SELECT count(*) n FROM alert_deliveries").fetchone()["n"] == kept
    _, c = sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    assert c.ticks_run == 11
    assert clock_conn.execute("SELECT count(*) n FROM alert_deliveries").fetchone()["n"] == total


def test_refuses_a_day_at_or_after_the_frontier(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-04-05T23:59:59Z"), deliver=False)
    for day in ("2026-04-05", "2026-04-06", "2026-09-01"):
        with pytest.raises(sim.RewindError) as e:
            sim.rewind(clock_conn, utc(f"{day}T00:00:00Z"))
        assert e.value.status == 409
    assert sim.get_state(clock_conn).frontier == utc("2026-04-05T23:59:59Z"), "a refusal changes nothing"


def test_refuses_a_day_before_the_replay_starts(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-04-05T23:59:59Z"), deliver=False)
    with pytest.raises(sim.RewindError) as e:
        sim.rewind(clock_conn, utc("2026-03-31T00:00:00Z"))
    assert e.value.status == 422


def test_a_person_s_acknowledge_and_resolve_after_the_day_are_undone(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    iid = clock_conn.execute("SELECT incident_id FROM incidents ORDER BY opened_at LIMIT 1").fetchone()[
        "incident_id"
    ]
    opened = clock_conn.execute("SELECT opened_at FROM incidents WHERE incident_id = %s", (iid,)).fetchone()[
        "opened_at"
    ]
    clock_conn.execute(
        "UPDATE incidents SET acknowledged_at = '2026-08-19T10:00Z', acknowledged_by = 'Vitor', "
        "resolved_at = '2026-08-19T12:00Z', resolved_by = 'Vitor', resolution_kind = 'manual', "
        "monitoring_until = '2026-09-18T12:00Z' WHERE incident_id = %s",
        (iid,),
    )
    clock_conn.commit()
    sim.rewind(clock_conn, utc("2026-08-18T00:00:00Z"))
    r = clock_conn.execute("SELECT * FROM incidents WHERE incident_id = %s", (iid,)).fetchone()
    assert r["opened_at"] == opened
    assert (r["acknowledged_at"], r["acknowledged_by"]) == (None, None)
    assert (r["resolved_at"], r["resolved_by"], r["resolution_kind"], r["monitoring_until"]) == (None,) * 4


def test_an_acknowledge_before_the_day_stays(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    iid = clock_conn.execute("SELECT incident_id FROM incidents ORDER BY opened_at LIMIT 1").fetchone()[
        "incident_id"
    ]
    clock_conn.execute(
        "UPDATE incidents SET acknowledged_at = '2026-08-17T09:00Z', acknowledged_by = 'Vitor' WHERE incident_id = %s",
        (iid,),
    )
    clock_conn.commit()
    sim.rewind(clock_conn, utc("2026-08-18T00:00:00Z"))
    r = clock_conn.execute(
        "SELECT acknowledged_at, acknowledged_by FROM incidents WHERE incident_id = %s", (iid,)
    ).fetchone()
    assert r["acknowledged_by"] == "Vitor" and r["acknowledged_at"] == utc("2026-08-17T09:00:00Z")


@pytest.fixture
def learning(monkeypatch):
    monkeypatch.setenv("DETECTION_MODE", "learning")
    monkeypatch.setenv("AGENT_MODE", "stub")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_proposals_and_checks_follow_the_rewind(clock_conn, learning):  # noqa: F811
    """Learning mode: proposals made after the day are erased with their checks; a proposal made before it but decided
    after it is undecided again and its check is back to `proposed`."""
    from app.learning import loop

    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    before = dump(clock_conn)
    assert before["proposals"], "learning mode proposes by 08-12"
    pid = before["proposals"][0]["proposal_id"]
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    assert len(dump(clock_conn)["proposals"]) >= len(before["proposals"])
    loop.approve(clock_conn, pid, "Vitor", utc("2026-08-15T10:00:00Z"))
    clock_conn.commit()
    approved = [p for p in dump(clock_conn)["proposals"] if p["proposal_id"] == pid][0]
    assert approved["status"] == "approved"

    sim.rewind(clock_conn, utc("2026-08-12T00:00:00Z"))
    assert dump(clock_conn) == fresh_pass(clock_conn, "2026-08-12")


def test_a_rejection_after_the_day_is_undone_and_its_check_is_back(clock_conn, learning):  # noqa: F811
    from app.learning import loop

    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    pid = next(p["proposal_id"] for p in dump(clock_conn)["proposals"] if p["body"].get("check"))
    sim.advance(clock_conn, utc("2026-08-16T23:59:59Z"), deliver=False)
    loop.reject(clock_conn, pid, "Vitor", "not the cause", utc("2026-08-14T10:00:00Z"))
    clock_conn.commit()
    assert [c["status"] for c in dump(clock_conn)["checks"] if c["proposal_id"] == pid] == ["retired"]
    sim.rewind(clock_conn, utc("2026-08-12T00:00:00Z"))
    assert dump(clock_conn) == fresh_pass(clock_conn, "2026-08-12")


def test_a_decision_before_the_day_survives_the_rewind(clock_conn, learning):  # noqa: F811
    from app.learning import loop

    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    pid = dump(clock_conn)["proposals"][0]["proposal_id"]
    loop.approve(clock_conn, pid, "Vitor", utc("2026-08-13T10:00:00Z"))
    clock_conn.commit()
    sim.advance(clock_conn, utc("2026-08-20T23:59:59Z"), deliver=False)
    sim.rewind(clock_conn, utc("2026-08-14T00:00:00Z"))
    p = [p for p in dump(clock_conn)["proposals"] if p["proposal_id"] == pid][0]
    assert p["status"] == "approved"
    c = [c for c in dump(clock_conn)["checks"] if c["proposal_id"] == pid]
    assert all(x["status"] == "active" and x["active_from"] for x in c if x["status"] != "proposed") or not c


def test_the_endpoint(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-04-10T23:59:59Z"), deliver=False)
    r = client.post("/api/sim/rewind", json={"to": "2026-04-06"})
    assert r.status_code == 200, r.text
    assert r.json()["frontier"].startswith("2026-04-06T23:59:59")
    assert client.get("/api/sim").json()["frontier"].startswith("2026-04-06T23:59:59")
    r = client.post("/api/sim/rewind", json={"to": "2026-04-06"})
    assert r.status_code == 409 and "frontier" in r.json()["detail"]
    assert client.post("/api/sim/rewind", json={"to": "2026-03-01"}).status_code == 422
    assert client.post("/api/sim/rewind", json={}).status_code == 422


def _scenario(db, upto: str, rewind_to: str | None = None) -> dict:
    """A person resolves the 1a incident on 08-10; the form keeps failing, so a prevention breach opens inside the 30
    monitoring days. Advance to `upto`, then optionally rewind to `rewind_to`."""
    sim.reset(db)
    sim.advance(db, utc("2026-08-10T23:59:59Z"), deliver=False)
    iid = db.execute("SELECT incident_id FROM incidents WHERE cause_id = '1a' ORDER BY opened_at").fetchone()[
        "incident_id"
    ]
    assert client.post(f"/api/incidents/{iid}/resolve", json={"actor": "Vitor"}).status_code == 200
    sim.advance(db, utc(f"{upto}T23:59:59Z"), deliver=False)
    if rewind_to:
        sim.rewind(db, utc(f"{rewind_to}T00:00:00Z"))
    return dump(db)


def test_rewind_over_a_manual_resolve_a_breach_and_monitoring(clock_conn):  # noqa: F811
    """S2's round 13 rules: a person's resolve starts 30 monitoring days and the next finding of the group opens a
    prevention breach. Rewinding before the breach, between the resolve and the breach, and before the resolve must each
    equal a fresh pass with the same person's action."""
    full = _scenario(clock_conn, "2026-09-20")
    assert any(i["kind"] == "prevention_breach" for i in full["incidents"]), "the scenario produces a breach"
    resolved = [i for i in full["incidents"] if i["resolution_kind"] == "manual"]
    assert resolved and resolved[0]["monitoring_until"]
    breach_day = min(i["opened_at"] for i in full["incidents"] if i["kind"] == "prevention_breach")[:10]
    for cut in (breach_day, "2026-08-12", "2026-08-10", "2026-08-09"):
        sim.reset(clock_conn)
        got = _scenario(clock_conn, "2026-09-20", cut)
        want = _scenario(clock_conn, cut) if cut >= "2026-08-10" else fresh_pass(clock_conn, cut)
        assert got == want, f"rewind to {cut} differs from a fresh pass"


def test_to_accepts_a_date_or_a_timestamp_and_uses_the_utc_date(clock_conn):  # noqa: F811
    sim.advance(clock_conn, utc("2026-04-20T23:59:59Z"), deliver=False)
    for body, day in (
        ({"to": "2026-04-15"}, "04-15"),
        ({"to": "2026-04-12T23:59:59Z"}, "04-12"),
        ({"to": "2026-04-10T22:30:00-03:00"}, "04-11"),  # 01:30 UTC on the 11th
        ({"to": "2026-04-09T08:00:00"}, "04-09"),  # no zone: UTC
    ):
        r = client.post("/api/sim/rewind", json=body)
        assert r.status_code == 200, (body, r.text)
        assert r.json()["frontier"].startswith(f"2026-{day}T23:59:59"), (body, r.json())


def test_sim_state_says_which_detection_mode_is_on(clock_conn, monkeypatch):  # noqa: F811
    assert client.get("/api/sim").json()["detection_mode"] == "seeded"
    monkeypatch.setenv("DETECTION_MODE", "learning")
    get_settings.cache_clear()
    try:
        assert client.get("/api/sim").json()["detection_mode"] == "learning"
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
    assert sim.get_state(clock_conn).detection_mode == "seeded"


def test_rewind_knows_every_derived_table(conn):  # noqa: F811
    """A table S3 or S2 adds for derived state must be taught to rewind, or the clock would keep rows from a future
    that never happened. Add it to `RESET_AND_REWIND_EXTRA` (and to KNOWN_APP_TABLES) when this fails."""
    tables = {
        r["table_name"]
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        ).fetchall()
    }
    extra = {t for t, _ in sim.clock.RESET_AND_REWIND_EXTRA}
    unknown = tables - SOURCE_TABLES - KNOWN_APP_TABLES - extra
    assert not unknown, f"tables the rewind does not know about: {sorted(unknown)}"


def _watch(db, wid, first, status, decided=None, **kw):
    """A watch item first seen at `first`; `decided` stamps the dismissal or promotion."""
    db.execute(
        """INSERT INTO watch_items (id, target, segment_key, segment, where_clause, start_date, n_after, unworked_after,
               confidence, rationale, status, first_seen_at, last_checked_at, dismissed_at, dismissed_reason,
               disproved_by_item_id, promoted_at, promoted_incident_id)
           VALUES (%s, 'sales', %s, '{"conditions": [], "where_text": "x"}', 'x', '2026-06-01', 8, 8, 0.7, 'r', %s,
               %s, %s, %s, %s, %s, %s, %s)""",
        (
            wid,
            wid,
            status,
            first,
            decided or first,
            decided if status == "dismissed" else None,
            kw.get("reason"),
            kw.get("by"),
            decided if status == "promoted" else None,
            kw.get("inc"),
        ),
    )


def test_a_watch_item_decided_after_the_day_is_suspected_again(clock_conn):  # noqa: F811
    """A suspected item that was dismissed or promoted after the rewind day goes back to suspected, with the decision
    fields cleared and the check time pulled back; one decided before the day stays; one first seen later is erased."""
    sim.advance(clock_conn, utc("2026-08-12T23:59:59Z"), deliver=False)
    early, late = utc("2026-08-05T10:00:00Z"), utc("2026-08-11T10:00:00Z")
    _watch(clock_conn, "WCH-901", early, "dismissed", late, reason="worked", by="I1")
    _watch(clock_conn, "WCH-902", early, "promoted", late, inc="INC-X")
    _watch(clock_conn, "WCH-903", early, "dismissed", early, reason="worked", by="I2")
    _watch(clock_conn, "WCH-904", late, "suspected")
    clock_conn.commit()
    sim.rewind(clock_conn, utc("2026-08-08T00:00:00Z"))
    rows = {r["id"]: r for r in clock_conn.execute("SELECT * FROM watch_items").fetchall()}
    assert "WCH-904" not in rows
    for wid in ("WCH-901", "WCH-902"):
        r = rows[wid]
        assert r["status"] == "suspected"
        assert (
            r["dismissed_at"] is None and r["dismissed_reason"] is None and r["disproved_by_item_id"] is None
        )
        assert r["promoted_at"] is None and r["promoted_incident_id"] is None
        assert r["last_checked_at"] <= utc("2026-08-08T23:59:59Z")
    assert rows["WCH-903"]["status"] == "dismissed" and rows["WCH-903"]["disproved_by_item_id"] == "I2"


def test_revert_after_counts_what_it_reverts(clock_conn):  # noqa: F811
    from app.learning import watch

    first, later = utc("2026-08-05T10:00:00Z"), utc("2026-08-11T10:00:00Z")
    _watch(clock_conn, "WCH-911", first, "dismissed", later, reason="worked", by="I1")
    _watch(clock_conn, "WCH-912", first, "suspected")
    assert watch.revert_after(clock_conn, utc("2026-08-08T00:00:00Z")) == 1
    assert watch.revert_after(clock_conn, utc("2026-08-08T00:00:00Z")) == 0
    clock_conn.rollback()
