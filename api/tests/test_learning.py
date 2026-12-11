"""Round 6, Tier 2: the learning loop (SPEC 12). S3's cuts and investigator are replaced by a fake that proposes
the delivery check for one channel, so these tests cover what S2 owns: modes, the registry, approve, reject,
confirm, monitoring, check results on rows, the proposals API and the tick wiring."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.engine import read, runner
from app.learning import catalog, loop, store
from app.learning.catalog import list_templates, run_check
from app.main import app
from app.pipeline.source import load_snapshot
from app.pipeline.trace import health_outcome, trace_all
from app.routers.events import CONN
from app.schemas import (
    Backtest,
    Check,
    Cut,
    CutCondition,
    Hypothesis,
    Proposal,
    ProposalPart,
)
from tests.s2_support import connect, empty_state, eod

CHANNEL = "#mql-emea"


def draft(as_of) -> Proposal:
    return Proposal(
        proposal_id="",
        created_at=as_of,
        scoped=True,
        scope=Cut(
            conditions=[CutCondition(dimension="channel", value=CHANNEL)],
            support=20, total=20, purity=1.0, starts_at=as_of, chance_matches=0,
        ),
        hypotheses=[Hypothesis(statement="Alerts to the channel fail.", verdict="supported")],
        check=Check(
            check_id="", name="Alert delivery failed on #mql-emea", template="delivery_failed",
            params={"channel": CHANNEL}, status="proposed",
        ),
        backtest=Backtest(as_of=as_of, caught=20, false_positives=0),
        prevention=ProposalPart(description="Flag failed deliveries.", owner="internal", status="proposed"),
        fix=ProposalPart(
            description="Restore the channel.", owner="external", status="proposed",
            request_text="Please unarchive #mql-emea.", affected_rows=20,
        ),
        status="proposed",
    )  # fmt: skip


def _result(d: Proposal | None):
    """What S3's search returns, reduced to the two attributes the loop reads."""
    cuts = [SimpleNamespace(cut=d.scope, item_ids=[])] if d is not None else []
    return SimpleNamespace(cuts=cuts, best_partial=None)


@pytest.fixture
def learn(settings, monkeypatch):
    settings(detection_mode="learning")
    conn = connect()
    empty_state(conn)
    monkeypatch.setattr(
        loop,
        "_investigate",
        lambda conn, snap, as_of, explained: (_result(draft(as_of)), lambda: [draft(as_of)]),
    )
    app.dependency_overrides[CONN.dependency] = lambda: conn
    yield conn
    app.dependency_overrides.clear()
    conn.rollback()
    conn.close()


def tick(conn, start, end, **kw):
    from datetime import timedelta

    d = start
    while d <= end:
        runner.run_tick(conn, d, deliver=False, commit=False, **kw)
        d += timedelta(days=1)


def only_proposal(conn, as_of=None) -> Proposal:
    ps = store.list_(conn, as_of or eod(2026, 9, 30))
    assert len(ps) == 1, [p.proposal_id for p in ps]
    return ps[0]


# ---------------------------------------------------------------- catalog
def test_the_catalog_is_broad_and_some_templates_match_nothing(learn):
    snap = load_snapshot(learn, eod(2026, 9, 30))
    t = list_templates()
    assert 14 <= len(t) <= 16 and all({"id", "name", "step", "description", "params"} <= set(x) for x in t)
    counts = {x["id"]: len(run_check(snap, x["id"], {})) for x in t}
    assert sum(1 for n in counts.values() if n == 0) >= 4
    assert counts["delivery_failed"] > 0 and counts["owner_is_old_ad"] > 0 and counts["form_without_mql"] > 0


def test_a_check_is_a_pure_function_of_the_snapshot(learn):
    snap = load_snapshot(learn, eod(2026, 9, 30))
    a = run_check(snap, "delivery_failed", {"channel": CHANNEL})
    assert a == run_check(snap, "delivery_failed", {"channel": CHANNEL})
    early = run_check(load_snapshot(learn, eod(2026, 8, 20)), "delivery_failed", {"channel": CHANNEL})
    assert set(early) < set(a)  # same check, earlier data, fewer inputs
    with pytest.raises(ValueError):
        run_check(snap, "delivery_failed", {"nope": 1})
    with pytest.raises(KeyError):
        run_check(snap, "no_such_template", {})


# ---------------------------------------------------------------- learning-mode baseline
def test_learning_mode_hides_routed_and_notified_until_a_check_is_live(learn):
    snap = load_snapshot(learn, eod(2026, 9, 30))
    assert snap.mode == "learning" and not snap.checks
    for t in trace_all(snap).values():
        by = {s.step: s for s in t.steps}
        assert by["routed"].status == "skipped" and by["notified"].status == "skipped"
        assert not (t.cause_id or "").replace("generic:", "").replace("_", "").isdigit()
        assert t.cause_id in (
            None,
            *(f"generic:{s}" for s in ("mql_created", "sales_activity", "status_updated")),
        )
    assert any(
        health_outcome({s.step: s.status for s in t.steps})[1] == "unworked" for t in trace_all(snap).values()
    )


def test_seeded_rules_do_not_run_in_learning_mode(learn, monkeypatch):
    monkeypatch.setattr(loop, "_investigate", lambda *a: (_result(None), lambda: []))
    tick(learn, eod(2026, 8, 1), eod(2026, 8, 31))
    assert learn.execute("SELECT count(*) n FROM incidents").fetchone()["n"] == 0


# ---------------------------------------------------------------- the loop
def test_a_proposal_opens_an_incident_and_waits(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    assert (
        p.status == "proposed" and p.scoped and p.check.status == "proposed" and p.check.check_id == "CHK-001"
    )
    assert p.proposal_id == "PRP-001" and p.incident_id == "INC-001"
    assert p.prevention.status == "proposed" and p.fix.status == "proposed"
    inc = read.incident_detail(learn, p.incident_id, eod(2026, 9, 2))
    assert inc.proposal_id == p.proposal_id and inc.status == "open" and inc.affected_count > 0
    assert {"detected", "proposal", "diagnosed"} <= {e.kind for e in inc.timeline}
    assert store.get(learn, p.proposal_id, p.created_at - __import__("datetime").timedelta(seconds=1)) is None
    # the same check is never proposed twice, and later inputs join the same incident
    tick(learn, eod(2026, 9, 3), eod(2026, 9, 20))
    assert only_proposal(learn).proposal_id == "PRP-001"
    later = read.incident_detail(learn, p.incident_id, eod(2026, 9, 20))
    assert later.affected_count > inc.affected_count


def test_approve_puts_the_check_live_and_old_rows_show_it(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    at = eod(2026, 9, 3)
    ap = loop.approve(learn, p.proposal_id, "Maria", at)
    assert ap.status == "approved" and ap.decided_by == "Maria" and ap.decided_at == at
    assert ap.check.status == "active" and ap.check.active_from == at
    assert ap.prevention.status == "applied" and ap.prevention.done_by == "Maria"
    assert ap.fix.status == "awaiting_confirmation"
    inc = read.incident_detail(learn, p.incident_id, at)
    assert inc.acknowledged_by == "Maria" and "prevention_applied" in [e.kind for e in inc.timeline]
    # before the approval the proposal still reads as proposed (time travel is a filter)
    before = store.get(learn, p.proposal_id, at.replace(day=2))
    assert (
        before.status == "proposed" and before.check.status == "proposed" and before.fix.status == "proposed"
    )
    # the check is evaluated on rows that predate it
    snap = load_snapshot(learn, eod(2026, 9, 5))
    assert [c.check_id for c in snap.checks] == ["CHK-001"]
    flagged = [t for t in trace_all(snap).values() if "CHK-001" in t.failed_checks]
    assert flagged and all(t.item.ts < at for t in flagged[:1])
    from app.pipeline.trace import check_results, to_summary

    t = flagged[0]
    assert to_summary(t).health == "failed" and to_summary(t).failed_checks == ["CHK-001"]
    cr = check_results(snap, t)[0]
    assert cr.status == "failed" and cr.active_from == at and "failed" in cr.reason
    assert load_snapshot(learn, eod(2026, 9, 2)).checks == []  # not live before its approval time
    with pytest.raises(loop.LoopError) as e:
        loop.approve(learn, p.proposal_id, "Maria", at)
    assert e.value.status == 409


def test_reject_needs_a_reason_and_keeps_the_check_off(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    with pytest.raises(loop.LoopError) as e:
        loop.reject(learn, p.proposal_id, "Maria", "  ", eod(2026, 9, 3))
    assert e.value.status == 422
    r = loop.reject(learn, p.proposal_id, "Maria", "Not now", eod(2026, 9, 3))
    assert r.status == "rejected" and r.reject_reason == "Not now" and r.fix.status == "rejected"
    assert load_snapshot(learn, eod(2026, 9, 10)).checks == []
    tick(learn, eod(2026, 9, 3), eod(2026, 9, 10))
    assert len(store.list_(learn, eod(2026, 9, 10))) == 1  # the same check is not proposed again


def test_confirming_the_fix_resolves_and_starts_monitoring(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    p = only_proposal(learn)
    loop.approve(learn, p.proposal_id, "Maria", eod(2026, 9, 3))
    with pytest.raises(loop.LoopError):
        loop.confirm(learn, p.proposal_id, "Maria", "prevention", eod(2026, 9, 4))
    done = loop.confirm(learn, p.proposal_id, "Joao", "fix", eod(2026, 9, 4))
    assert done.fix.status == "confirmed" and done.fix.done_by == "Joao"
    inc = read.incident_detail(learn, p.incident_id, eod(2026, 9, 4))
    assert inc.status == "monitoring" and inc.resolved_by == "Joao"
    assert (inc.monitoring_until - inc.resolved_at).days == 30
    assert read.incident_detail(learn, p.incident_id, inc.monitoring_until).status == "archived"
    # daily monitoring; 3a never recovers in this data, so the live check flags new inputs: a breach
    tick(learn, eod(2026, 9, 5), eod(2026, 9, 12))
    days = [
        e
        for e in read.incident_detail(learn, p.incident_id, eod(2026, 9, 12)).timeline
        if e.kind == "monitoring_day"
    ]
    assert [e.detail["day"] for e in days] == list(range(1, len(days) + 1)) and len(days) == 8
    m = store.get(learn, p.proposal_id, eod(2026, 9, 12)).monitoring
    assert m.days_total == 30 and m.days_checked == 8 and m.breaches >= 1
    breach = learn.execute("SELECT * FROM incidents WHERE kind = 'prevention_breach'").fetchall()
    assert len(breach) == 1 and breach[0]["check_id"] == "CHK-001" and breach[0]["incident_id"] == "INC-002"
    assert breach[0]["severity"] in ("critical", "high", "medium")
    b = read.incident_detail(learn, "INC-002", eod(2026, 9, 12))
    assert b.kind == "prevention_breach" and b.check_id == "CHK-001" and b.status == "open"
    assert "prevention_breach" in [e.kind for e in b.timeline]


def test_auto_approve_applies_the_check_and_waits_for_a_person(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2), auto_approve=True)
    p = only_proposal(learn)
    assert p.status == "approved" and p.decided_by == "auto" and p.check.status == "active"
    assert p.decided_at == p.created_at
    assert p.fix.status == "awaiting_confirmation"
    assert read.incident_detail(learn, p.incident_id, eod(2026, 9, 2)).status in ("open", "acknowledged")


def test_unscoped_proposals_have_nothing_to_approve(learn, monkeypatch):
    def fake(conn, snap, as_of, explained):
        d = draft(as_of).model_copy(
            update={"scoped": False, "check": None, "scope": None, "prevention": None}
        )
        return _result(draft(as_of)), lambda: [d]

    monkeypatch.setattr(loop, "_investigate", fake)
    tick(learn, eod(2026, 8, 20), eod(2026, 8, 31))
    p = store.list_(learn, eod(2026, 8, 31))[0]  # every ~15 new unexplained inputs make another one
    assert not p.scoped and p.check is None
    with pytest.raises(loop.LoopError) as e:
        loop.approve(learn, p.proposal_id, "Maria", eod(2026, 9, 1))
    assert e.value.status == 409
    assert read.incident_detail(learn, p.incident_id, eod(2026, 8, 31)).title.endswith(
        "no common cause found"
    )


# ---------------------------------------------------------------- API
def test_proposals_api(learn):
    tick(learn, eod(2026, 8, 20), eod(2026, 9, 2))
    learn.execute("UPDATE sim_state SET frontier = %s", (eod(2026, 9, 2),))
    c = TestClient(app)
    listing = c.get("/api/proposals").json()
    assert [p["proposal_id"] for p in listing] == ["PRP-001"]
    assert c.get("/api/proposals", params={"status": "approved"}).json() == []
    assert c.get("/api/proposals/PRP-999").status_code == 404
    assert c.get("/api/checks").json()[0]["status"] == "proposed"
    assert c.post("/api/proposals/PRP-001/reject", json={"actor": "Maria"}).status_code == 422
    a = c.post("/api/proposals/PRP-001/approve", json={"actor": "Maria"})
    assert a.status_code == 200 and a.json()["status"] == "approved"
    assert c.post("/api/proposals/PRP-001/approve", json={"actor": "Maria"}).status_code == 409
    checks = c.get("/api/checks").json()
    assert checks[0]["status"] == "active" and checks[0]["fired_count"] > 0
    ok = c.post("/api/proposals/PRP-001/confirm", json={"actor": "Joao", "part": "fix"})
    assert ok.status_code == 200 and ok.json()["fix"]["status"] == "confirmed"
    assert c.post("/api/proposals/PRP-001/confirm", json={"actor": "Joao", "part": "fix"}).status_code == 409
    inc = c.get(f"/api/incidents/{ok.json()['incident_id']}").json()
    assert inc["status"] == "monitoring" and inc["proposal_id"] == "PRP-001"


def test_reset_clears_the_learning_tables():
    from app.sim.clock import DERIVED_TABLES

    assert {"checks", "proposals"} <= set(DERIVED_TABLES)
    assert catalog.TEMPLATES
