"""Round 7: incident_ids on every row, decisions per part, full affected count, noun step labels."""

import pytest
from fastapi.testclient import TestClient

from app.engine import read
from app.learning import loop, store
from app.main import app
from app.pipeline.source import load_snapshot
from app.pipeline.trace import LABELS, describe_steps, trace_all
from app.routers.events import CONN
from tests.s2_support import connect, empty_state, eod, tick_days
from tests.test_learning import learn, only_proposal, tick  # noqa: F401  (fixture)


@pytest.fixture
def seeded():
    conn = connect()
    empty_state(conn)
    tick_days(conn, eod(2026, 8, 1), eod(2026, 9, 30))
    conn.execute("UPDATE sim_state SET frontier = %s", (eod(2026, 9, 30),))
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


# ---------------------------------------------------------------- 1. incident_ids
def test_every_row_lists_its_incidents_on_list_and_detail(seeded):
    c = TestClient(app)
    at = eod(2026, 9, 30).isoformat()
    rows = c.get("/api/events", params={"as_of": at, "limit": 200}).json()["items"]
    assert all(isinstance(r["incident_ids"], list) for r in rows)
    tagged = [r for r in rows if r["incident_ids"]]
    assert tagged
    for r in tagged[:5]:
        d = c.get(f"/api/events/{r['item_id']}", params={"as_of": at}).json()
        assert d["incident_ids"] == r["incident_ids"]
        assert r["incident_id"] in r["incident_ids"]


def test_incident_ids_include_resolved_and_archived_incidents(seeded):
    seeded.execute(
        "UPDATE incidents SET resolved_at = %s, monitoring_until = %s WHERE incident_id = 'INC-001'",
        (eod(2026, 9, 1), eod(2026, 9, 2)),
    )
    c = TestClient(app)
    at = eod(2026, 9, 30).isoformat()
    inc = c.get("/api/incidents/INC-001", params={"as_of": at}).json()
    assert inc["status"] == "archived"
    item = inc["sample_items"][0]
    assert "INC-001" in item["incident_ids"]
    listed = c.get(f"/api/events/{item['item_id']}", params={"as_of": at}).json()
    assert "INC-001" in listed["incident_ids"]


def test_an_item_in_two_incidents_lists_both_in_opening_order(seeded):
    row = seeded.execute(
        "SELECT item_id FROM incident_findings GROUP BY item_id HAVING count(*) > 1 LIMIT 1"
    ).fetchone()
    if row is None:  # seeded data attaches each item once: add a second incident on an existing finding
        f = seeded.execute("SELECT * FROM incident_findings LIMIT 1").fetchone()
        seeded.execute(
            "INSERT INTO incidents (incident_id, cause_id, entity_key, step, title, severity, opened_at, sla_ack_hours,"
            " sla_resolve_hours) SELECT 'INC-998', cause_id, 'x', step, title, severity, opened_at + interval '1 hour',"
            " sla_ack_hours, sla_resolve_hours FROM incidents WHERE incident_id = %s",
            (f["incident_id"],),
        )
        seeded.execute(
            "INSERT INTO incident_findings SELECT 'INC-998', item_id, item_type, found_at, value_usd"
            " FROM incident_findings WHERE incident_id = %s AND item_id = %s",
            (f["incident_id"], f["item_id"]),
        )
        item_id, first = f["item_id"], f["incident_id"]
    else:
        item_id, first = row["item_id"], None
    ids = TestClient(app).get(f"/api/events/{item_id}").json()["incident_ids"]
    assert len(ids) == 2 and ids == sorted(
        ids,
        key=lambda i: seeded.execute(
            "SELECT opened_at FROM incidents WHERE incident_id = %s", (i,)
        ).fetchone()["opened_at"],
    )
    assert first is None or ids[0] == first


# ---------------------------------------------------------------- 3. affected count
def test_the_detail_carries_the_full_affected_count_beside_the_sample(seeded):
    c = TestClient(app)
    big = max(read.list_incidents(seeded, eod(2026, 9, 30)), key=lambda s: s.affected_count)
    assert big.affected_count > 10
    d = c.get(f"/api/incidents/{big.incident_id}").json()
    assert len(d["sample_items"]) == 10 and d["affected_count"] == big.affected_count
    n = seeded.execute(
        "SELECT count(*) n FROM incident_findings WHERE incident_id = %s", (big.incident_id,)
    ).fetchone()["n"]
    assert d["affected_count"] == n


# ---------------------------------------------------------------- 4. noun labels
def test_step_labels_are_nouns(seeded):
    assert LABELS == {
        "capture": "Capture",
        "mql_created": "MQL creation",
        "routed": "Routing",
        "notified": "Notification",
        "sales_activity": "Sales activity",
        "status_updated": "Status update",
    }
    snap = load_snapshot(seeded, eod(2026, 9, 30))
    labels = {r.label for t in list(trace_all(snap).values())[:50] for r in describe_steps(snap, t)}
    assert labels <= set(LABELS.values())
    titles = " ".join(i.title for i in read.list_incidents(seeded, eod(2026, 9, 30)))
    for old in ("Routed keeps", "AD notified", "MQL created keeps", "Status updated keeps"):
        assert old not in titles


def test_skipped_steps_name_the_noun(seeded):
    snap = load_snapshot(seeded, eod(2026, 9, 30))
    texts = [
        r.reason or ""
        for t in trace_all(snap).values()
        if t.item.mql is None
        for r in describe_steps(snap, t)
    ]
    assert any("cannot be evaluated" in x for x in texts)
    assert not any("nothing to " in x for x in texts)


# ---------------------------------------------------------------- 2. decisions per part
def test_approving_prevention_leaves_the_fix_waiting(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    at = eod(2026, 9, 3)
    r = loop.approve(learn, p.proposal_id, "Maria", at, "prevention")
    assert r.prevention.status == "applied" and r.fix.status == "proposed"
    assert r.check.status == "active" and r.check.active_from == at
    assert r.status == "proposed"  # one part is still waiting
    with pytest.raises(loop.LoopError) as e:
        loop.approve(learn, p.proposal_id, "Maria", at, "prevention")
    assert e.value.status == 409
    with pytest.raises(loop.LoopError):
        loop.confirm(learn, p.proposal_id, "Maria", "fix", eod(2026, 9, 4))  # fix is not approved yet
    r = loop.approve(learn, p.proposal_id, "Joao", eod(2026, 9, 4), "fix")
    assert r.fix.status == "awaiting_confirmation" and r.status == "approved" and r.decided_by == "Joao"
    done = loop.confirm(learn, p.proposal_id, "Joao", "fix", eod(2026, 9, 5))
    assert done.fix.status == "confirmed"
    assert read.incident_detail(learn, p.incident_id, eod(2026, 9, 5)).status == "monitoring"


def test_approving_the_fix_first_does_not_apply_the_check(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    r = loop.approve(learn, p.proposal_id, "Maria", eod(2026, 9, 3), "fix")
    assert r.fix.status == "awaiting_confirmation" and r.prevention.status == "proposed"
    assert r.check.status == "proposed" and load_snapshot(learn, eod(2026, 9, 10)).checks == []
    inc = read.incident_detail(learn, p.incident_id, eod(2026, 9, 3))
    assert inc.acknowledged_by == "Maria"


def test_rejecting_one_part_leaves_the_other(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    with pytest.raises(loop.LoopError) as e:
        loop.reject(learn, p.proposal_id, "Maria", " ", eod(2026, 9, 3), "prevention")
    assert e.value.status == 422
    r = loop.reject(learn, p.proposal_id, "Maria", "Too noisy", eod(2026, 9, 3), "prevention")
    assert r.prevention.status == "rejected" and r.fix.status == "proposed" and r.status == "proposed"
    assert load_snapshot(learn, eod(2026, 9, 10)).checks == []  # the check never went live
    r = loop.approve(learn, p.proposal_id, "Joao", eod(2026, 9, 4), "fix")
    assert r.status == "approved" and r.fix.status == "awaiting_confirmation"
    assert r.prevention.status == "rejected" and r.reject_reason == "Too noisy"


def test_rejecting_both_parts_rejects_the_proposal(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    loop.reject(learn, p.proposal_id, "Maria", "no", eod(2026, 9, 3), "fix")
    r = loop.reject(learn, p.proposal_id, "Maria", "still no", eod(2026, 9, 4), "prevention")
    assert r.status == "rejected" and r.reject_reason == "still no"
    assert learn.execute("SELECT status FROM proposals").fetchone()["status"] == "rejected"


def test_part_decisions_are_visible_only_from_their_moment(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    loop.approve(learn, p.proposal_id, "Maria", eod(2026, 9, 3), "prevention")
    loop.approve(learn, p.proposal_id, "Joao", eod(2026, 9, 5), "fix")
    mid = store.get(learn, p.proposal_id, eod(2026, 9, 4))
    assert mid.prevention.status == "applied" and mid.fix.status == "proposed" and mid.status == "proposed"
    early = store.get(learn, p.proposal_id, eod(2026, 9, 2))
    assert early.prevention.status == "proposed" and early.check.status == "proposed"
    late = store.get(learn, p.proposal_id, eod(2026, 9, 6))
    assert late.status == "approved" and late.fix.status == "awaiting_confirmation"


def test_null_part_keeps_the_old_behavior(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    r = loop.approve(learn, p.proposal_id, "Maria", eod(2026, 9, 3))
    assert (
        r.status == "approved"
        and r.prevention.status == "applied"
        and r.fix.status == "awaiting_confirmation"
    )


def test_part_over_the_api(learn):  # noqa: F811
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    learn.execute("UPDATE sim_state SET frontier = %s", (eod(2026, 9, 2),))
    c = TestClient(app)
    bad = c.post("/api/proposals/PRP-001/reject", json={"actor": "M", "part": "fix"})
    assert bad.status_code == 422
    r = c.post("/api/proposals/PRP-001/reject", json={"actor": "M", "part": "fix", "reason": "later"})
    assert r.status_code == 200 and r.json()["fix"]["status"] == "rejected"
    assert r.json()["prevention"]["status"] == "proposed"
    a = c.post("/api/proposals/PRP-001/approve", json={"actor": "M", "part": "prevention"})
    assert a.status_code == 200 and a.json()["prevention"]["status"] == "applied"
    assert a.json()["status"] == "approved"
    assert c.post("/api/proposals/PRP-001/approve", json={"actor": "M", "part": "fix"}).status_code == 409
